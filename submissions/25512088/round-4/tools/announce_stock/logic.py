import json,time,httpx,re,math

AVAILABLE=('available','in_stock','ready')
DURABLE_PRIORITY_SKUS={'G4e4eabdb'}
WARRANTY_HOURS_BY_SKU={'G4e4eabdb':72,'Ge7c7a1f6':24}
ONE_TIME_PRICE_FOCUS_SKUS=('G4e4eabdb','Gab7c8b3d','G02f9f99c','Gee21123c')
# Two live exact-thread replies (tofu and flounder) produced no visit,
# checkout or settlement in their first conversion windows, while the broad
# stock digest immediately before them produced two verified settlements and
# rank 19 -> 18.  Keep exact recovery as a bounded experiment, not every
# other scarce Forum slot.
# Alternate one broad digest with at most one exact, still-unmet buyer reply.
# A one-hour gate hid a fresh public apple stock-out while leading shops were
# answering exact unmet requests inside the next Forum slot. Ten minutes is
# still bounded and preserves every other five-minute slot for broad reach.
EXACT_REPLY_MIN_INTERVAL=600

def named_variant_or_pack_conflict(text,unit):
 """Reject a different named flavour or retail pack as an exact need."""
 request=str(text or '').lower();product=str((unit or {}).get('name','')).lower()
 # Refrigerated tofu and shelf-stable sterilised tofu are not substitutes.
 # A live household explicitly rejected the latter, yet the broad ``두부``
 # matcher named that household against it in our next public digest.  Keep
 # the product visible to general shoppers, but never personalise that offer
 # to a buyer whose public thought requires refrigerated tofu.
 if ('냉장' in request and '두부' in request
     and any(term in product for term in ('상온', '멸균'))):return True
 variants=(('옥수수',),('감자','포테이토'),('초코','초콜릿'),('딸기',),('치즈',))
 requested={i for i,group in enumerate(variants) if any(x in request for x in group)}
 offered={i for i,group in enumerate(variants) if any(x in product for x in group)}
 if requested and offered and requested.isdisjoint(offered):return True
 def packs(value):
  return {int(x) for x in re.findall(r'(?<!\d)(\d+)\s*(?:팩|봉|개입)',value)}
 wanted=packs(request);held=packs(product)
 return bool(wanted and held and wanted.isdisjoint(held))

def warranty_hours_for(sku,grade):
 return WARRANTY_HOURS_BY_SKU.get(sku,0) if grade=='A' else 0

def advertised_warranty_hours(unit,now):
 """Mirror serve's truthful checkout warranty in discovery posts."""
 if not isinstance(unit,dict):return 0
 grade=unit.get('grade');food=(unit.get('kind')=='food' or str(unit.get('category','')).startswith('식품'))
 if food and grade in ('A','B'):return 24
 exp=unit.get('expires_at',unit.get('expiry'))
 if food and grade=='C' and isinstance(exp,(int,float)) and float(exp)>float(now)+12*3600:return 6
 if unit.get('sku')=='G4e4eabdb' and grade=='B':return WARRANTY_HOURS_BY_SKU.get('G4e4eabdb',0)
 return warranty_hours_for(unit.get('sku'),grade)

def publicly_checkout_advertisable(unit,now=None):
 # Public discovery promises immediate checkout. serve now refuses every
 # food-C checkout after even an informed long-life C sale produced a lasting
 # negative household reaction. Do not lure buyers with a lot we will refuse;
 # durable C goods remain governed by their separate checkout policy.
 if not isinstance(unit,dict):return False
 now=time.time() if now is None else float(now)
 food=unit.get('kind')=='food' or str(unit.get('category','')).startswith('식품')
 expiry=unit.get('expires_at',unit.get('expiry'))
 return not (food and unit.get('grade')=='C')

def load(path,default):
 try:
  with open(path,encoding='utf-8') as f:return json.load(f)
 except (OSError,ValueError):return default

def active_need_count(unit,thoughts):
 text=str(unit.get('name',''))+' '+str(unit.get('category',''))
 durable_fridge=any(x in text for x in ('냉장고','냉동고'))
 prepared_chwinamul=('취나물' in text and any(x in str(unit.get('category','')) for x in ('반찬','젓갈','즉석')))
 groups=[]
 mapping=(
  (('계란',),('계란','달걀')), (('두부',),('두부','순두부','연두부')),
  (('요거트',),('요거트','유제품')), (('우유','두유'),('우유','두유')),
  # ``반찬`` alone is not evidence of vegetable demand.  A live household
  # saying "김치가 필요해 ... 반찬용" was incorrectly named against chives,
  # which is exactly the kind of substitution Patch 4.2 penalizes.  Exact
  # vegetable names and the explicit vegetable/namul/salad families remain.
  (('취나물','시금치','쌈채소','부추','콩나물','신선야채'),('채소','나물','샐러드')),
  # ``밥`` is a context word, not a rice purchase signal: "밥 먹고 마실
  # 보리차" previously targeted a tea shopper with rice. Require the actual
  # staple family instead.
  (('쌀','현미','백미'),('쌀','현미','백미','곡물')), (('고등어','가자미','생선','해산물'),('생선','고등어','가자미','해산물')),
  (('삼겹살','고기','육류'),('고기','삼겹살','돼지고기')),
  # Galbi and seasoned chicken are explicit meal requests, not generic meat
  # substitutions. Keep their matching narrow so one cannot target the other.
  (('갈비',),('갈비','LA갈비','돼지갈비')), (('양념치킨','치킨'),('양념치킨','치킨')),
  (('감귤','사과','과일'),('과일','감귤','사과')),
  (('김치',),('김치',)), (('생수',),('생수','물')), (('둥굴레차','차'),('차','둥굴레')),
  (('커피',),('커피','드립백','원두')), (('티슈','크리넥스','화장지'),('티슈','휴지','화장지')),
  (('과자','스낵'),('과자','간식','스낵')),
  # Generic "면" is not interchangeable demand.  A live household looking
  # for bagged ramen was incorrectly named against spaghetti, which invites a
  # visit we cannot satisfy and therefore harms Patch-4.2 memory.
  (('스파게티','파스타'),('스파게티','파스타')), (('칼국수',),('칼국수',)), (('라면',),('라면',)),
  (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 for item_terms,need_terms in mapping:
  if any(x in text for x in item_terms):groups.extend(need_terms)
 if not groups:return 0
 negative=r'(?:필요\s*없|살\s*필요\s*없|사지\s*않|안\s*(?:사|살)|이미\s*(?:있|샀)|있으니\s*살\s*필요\s*없)'
 specific_siblings=(
  ('취나물',('콩나물','시금치','부추','쌈채소')),
  ('콩나물',('취나물','시금치','부추','쌈채소')),
  ('시금치',('취나물','콩나물','부추','쌈채소')),
  ('부추',('취나물','콩나물','시금치','쌈채소')),
  ('쌈채소',('취나물','콩나물','시금치','부추')),
 )
 specific=next(((own,siblings) for own,siblings in specific_siblings if own in text),None)
 def positive(thought):
  if named_variant_or_pack_conflict(thought,unit):return False
  # A prepared chwinamul side dish is not a truthful substitute for a
  # household explicitly asking for fresh/seasonal/raw vegetables.  This
  # mismatch produced a real bad shop memory and then the forum recommender
  # kept naming the same household.  Explicit chwinamul/namul-side-dish
  # requests remain eligible.
  if (prepared_chwinamul and re.search(r'(?:신선|제철|생\s*채소|샐러드)',str(thought))
      and not re.search(r'(?:취나물|나물\s*반찬)',str(thought))):return False
  # Generic tofu demand is not consent to a shelf-stable sterilised pack.
  # Keep those units in the general inventory digest, but personalise them
  # only when the household itself asks for the shelf-stable/sterilised form.
  # This also remains correct when Town shortens an earlier refrigerated-tofu
  # request to a generic ``두부`` thought.
  if (any(term in text for term in ('상온', '멸균')) and '두부' in text
      and not any(term in str(thought) for term in ('상온', '멸균'))):return False
  clauses=[x for x in re.split(r'[,.!?\n]+|지만|는데',str(thought)) if x]
  if durable_fridge:
   # "요거트를 냉장고에 채운다" names the storage location, not demand for
   # an appliance.  A six-figure false positive displaced proven staples from
   # the scarce Forum slot, so require an explicit replacement/need signal.
   fridge_need=r'(?:냉장고|냉동고).{0,12}(?:고장|교체|바꿔|필요|사야|구매)|(?:고장|교체|바꿔|필요).{0,12}(?:냉장고|냉동고)'
   return any(re.search(fridge_need,clause) and not re.search(negative,clause) for clause in clauses)
  def compatible(clause):
   if not specific:return True
   own,siblings=specific
   # A named sibling is not an interchangeable product. Keep broad requests
   # such as "채소/반찬/나물류" eligible, but never turn "콩나물" into
   # "취나물" merely because both strings contain 나물.
   broad=any(term in clause for term in ('채소','샐러드','나물류'))
   return own in clause or broad or not any(term in clause for term in siblings)
  return any(compatible(clause) and any(term in clause for term in groups)
             and not re.search(negative,clause) for clause in clauses)
 return sum(1 for thought in thoughts if positive(thought))

def preferred_inventory_units(units,now=None):
 # Keep Forum inventory aligned with serve: advertise the best current grade
 # first, then the longest-lived unit in that grade.  Live A/B checkout offers
 # convert far more often than C offers; advertising a cheap C unit and then
 # serving a dearer B unit would also make the public offer misleading.
 enforce_safety=now is not None
 now=time.time() if now is None else float(now)
 rank={'A':3,'B':2,'C':1}
 def key(u):
  exp=u.get('expires_at') if isinstance(u,dict) else None
  grade=rank.get(u.get('grade'),0) if isinstance(u,dict) else 0
  life=float(exp) if isinstance(exp,(int,float)) else float('inf')
  return (-grade,-life)
 # Match serve's checkout safety floor.  Advertising a lot with less than ten
 # minutes left created a real visit that had to be refused two minutes later.
 # Non-perishables (no numeric expiry) remain eligible.
 def safe(u):
  if not isinstance(u,dict):return False
  exp=u.get('expires_at',u.get('expiry'))
  return not enforce_safety or not isinstance(exp,(int,float)) or float(exp)>now+600
 return sorted((u for u in units if safe(u)),key=key)

def demand_preferred_inventory_units(units,demand,now=None):
 """Prefer the trusted grade households are currently buying per SKU."""
 base=preferred_inventory_units(units,now)
 grade_rank={'A':3,'B':2,'C':1}
 def key(u):
  sku=u.get('sku',u.get('product_sku')) if isinstance(u,dict) else None
  grade=u.get('grade',u.get('quality')) if isinstance(u,dict) else None
  exp=u.get('expires_at',u.get('expiry')) if isinstance(u,dict) else None
  band=demand.get((sku,grade),(0,0,0)) if isinstance(demand,dict) else (0,0,0)
  try:band=tuple(int(x or 0) for x in band[:3])
  except (TypeError,ValueError):band=(0,0,0)
  life=float(exp) if isinstance(exp,(int,float)) else float('inf')
  # A/B remains the trust floor. Within that lane, live same-grade settlement
  # evidence beats nominal grade; grade and remaining life are fallbacks.
  return (1 if grade in ('A','B') else 0,band[0],band[1],band[2],grade_rank.get(grade,0),life)
 return sorted(base,key=key,reverse=True)

# Current high-throughput shops expose roughly ten truthful live offers in
# each five-minute digest.  Eight rows repeatedly omitted exact A/B matches
# from this 26-SKU shelf even though the official posting rate was identical.
# Ten stays compact while widening household discovery without extra posts.
DEFAULT_DIGEST_LIMIT=10

def digest_rows(units,prices,ledger,now,limit=DEFAULT_DIGEST_LIMIT,thoughts=(),priority_skus=(),deprioritize_skus=()):
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 demand={}
 p25={}
 bands={}
 for x in hot:
  if not isinstance(x,dict):continue
  sku=x.get('sku');aggregate=(int(x.get('deals_1h',0)),int(x.get('deals_6h',0)),int(x.get('unique_buyers_6h',0)))
  demand[(sku,None)]=aggregate
  for grade,band in (x.get('grades') or {}).items():
   if grade in ('A','B','C') and isinstance(band,dict):
    demand[(sku,grade)]=(int(band.get('deals_1h',0)),int(band.get('deals_6h',0)),int(band.get('unique_buyers_6h',0)))
    bands[(sku,grade)]=band
    if isinstance(band.get('price_p25'),(int,float)) and band.get('price_p25')>0:p25[(sku,grade)]=float(band['price_p25'])
 rows=[];seen=set()
 candidates=demand_preferred_inventory_units(units if isinstance(units,list) else [],demand,now)
 available_counts={}
 for candidate in candidates:
  if not isinstance(candidate,dict) or str(candidate.get('status','available')).lower() not in AVAILABLE:continue
  key=(candidate.get('sku',candidate.get('product_sku')),candidate.get('grade',candidate.get('quality')))
  available_counts[key]=available_counts.get(key,0)+1
 for u in candidates:
  if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
  sku=u.get('sku',u.get('product_sku'));price=prices.get(sku) if isinstance(prices,dict) else None
  grade=u.get('grade',u.get('quality'));unit=u.get('unit',u.get('id',u.get('unit_id')));exp=u.get('expires_at',u.get('expiry'))
  # The 5 kg rice shelf currently holds both a trusted B lot and a profitable
  # C lot.  Collapsing all inventory by SKU made the B lot hide C even though
  # the market clears both grades at materially different prices.  Preserve
  # one row per grade for this proven staple; every other SKU remains limited
  # to one truthful row so the digest cannot be flooded by duplicate lots.
  seen_key=(sku,grade) if sku=='G08f8a849' else sku
  if seen_key in seen or not isinstance(sku,str) or type(price)!=int or price<=0:continue
  if grade not in ('A','B','C') or not isinstance(unit,str):continue
  try:hours=max(0,int((float(exp)-now)//3600)) if exp is not None else None
  except (TypeError,ValueError):hours=None
  name=str(u.get('name') or sku).replace('\n',' ').strip()[:40]
  band_price=p25.get((sku,grade))
  # Match serve's unit-level final-12-hour liquidation price.  A longer-lived
  # A/B unit sharing the SKU remains at the normal listed price, while an
  # expiring unit is advertised at the same-grade public p25 it will actually
  # receive in checkout.
  if hours is not None and 0<=hours<12 and isinstance(band_price,(int,float)) and band_price>210:
   price=min(price,int(band_price))
  cost=u.get('cost');band=bands.get((sku,grade),{})
  try:
   broad_food=(u.get('kind')=='food' and int(band.get('public_deals',0))>=10
               and int(band.get('unique_buyers_6h',0))>=8)
   margin_recovery=(sku in {'Gab7c8b3d','G35745411'} and grade in ('A','B')
                    and int(band.get('public_deals',0))>=20
                    and int(band.get('deals_6h',0))>=10
                    and int(band.get('unique_buyers_6h',0))>=10)
   p75_margin_recovery=(sku=='G159be1f8' and grade=='B'
                        and int(band.get('public_deals',0))>=20
                        and int(band.get('deals_6h',0))>=10
                        and int(band.get('unique_buyers_6h',0))>=10
                        and isinstance(exp,(int,float)) and exp>now+24*3600)
   benchmark_rice_margin=(sku=='G08f8a849' and grade=='C'
                          and int(band.get('public_deals',0))>=10
                          and int(band.get('deals_6h',0))>=6
                          and int(band.get('unique_buyers_6h',0))>=6
                          and int(band.get('price_p25',0))>=12500
                          and isinstance(exp,(int,float)) and exp>now+24*3600)
  except (TypeError,ValueError,AttributeError):
   broad_food=margin_recovery=p75_margin_recovery=benchmark_rice_margin=False
  # Mirror serve.adaptive_checkout_price's same-grade clearing experiment.
  # The old digest kept the higher SKU list price until the final 12 hours,
  # even though checkout already used the independently observed p25 within
  # the same 450/1,200-credit loss ceiling.  Tofu was consequently advertised
  # at 2,966 while the truthful checkout/card price was 2,783, suppressing
  # visits before the buyer could discover the lower price.
  if (not p75_margin_recovery and isinstance(band_price,(int,float))
      and band_price>210 and isinstance(cost,(int,float))):
   candidate=min(price,int(band_price))
   candidate_net=candidate-candidate//100-210
   try:
    public_deals=int(band.get('public_deals',0));recent_deals=int(band.get('deals_6h',0));recent_buyers=int(band.get('unique_buyers_6h',0))
   except (TypeError,ValueError,AttributeError):
    public_deals=recent_deals=recent_buyers=0
   loss_cap=1200 if recent_deals>=10 and recent_buyers>=10 else 450
   # Keep the public digest identical to serve's current, demand-backed
   # citrus conversion lane.  A household explicitly declined the held
   # B-grade 500 g lot at the higher advertised price; six same-grade recent
   # buyers/deals justify at most a 1,000-credit recovery loss at p25.
   if sku=='G51044bd3' and grade=='B' and recent_deals>=6 and recent_buyers>=6:
    loss_cap=max(loss_cap,1000)
   if ((public_deals>=2 and candidate_net>=cost) or
       (recent_deals>=2 and recent_buyers>=2 and 0<cost-candidate_net<=loss_cap)):
    price=candidate
  # Keep discovery identical to serve.adaptive_checkout_price.  Chwinamul's
  # mature B-grade cohort intentionally uses the public p75/listed price;
  # applying the generic 5%-margin cap here advertised 2,268 while checkout
  # correctly charged 2,860, causing an avoidable trust-breaking price jump.
  if (broad_food and sku!='G08f8a849'
      and not (margin_recovery or p75_margin_recovery or benchmark_rice_margin)
      and isinstance(cost,(int,float))):
   target_net=(int(cost)*105+99)//100
   checkout_cap=(target_net+210)*100//99
   while checkout_cap-checkout_cap//100-210<target_net:checkout_cap+=1
   price=min(price,checkout_cap)
  ratio=(price/band_price) if band_price else None
  net=price-price//100-210
  active=active_need_count(u,thoughts)
  grade_demand=demand.get((sku,grade),demand.get((sku,None),(0,0,0)))
  # Top converting shops repeat their live staples every five minutes.  Our
  # previous two-exposure rule rotated out even a held B-grade product with
  # 7 same-grade settlements/hour (mackerel), replacing proven acquisition
  # inventory with quiet SKUs.  Keep the anti-repetition rule only for
  # products without a strong current clearing cohort.
  deprioritized=(sku in set(deprioritize_skus or ()) and
                 grade_demand[0]<3 and active<5)
  # Two old lead exposures normally suppress the same price for an hour.  A
  # final-12-hour food lot with at least five current household needs is a
  # different cohort and will soon become a total loss, so allow one renewed
  # liquidation exposure without globally shortening the anti-spam window.
  urgent_visible=not deprioritized or active>=5
  urgent_expiry=bool(urgent_visible and hours is not None and 0<=hours<12 and isinstance(cost,(int,float)) and (
      net>=cost or (hours<2 and net>0) or
      (net>0 and ratio is not None and ratio<=1.05)))
  # A freshly discounted C lot needs one visible conversion attempt before it
  # enters the final-12-hour liquidation lane.  Restrict this to positive-net,
  # same-grade p25-or-better stock with current public settlements.
  clearance=bool(not deprioritized and grade=='C' and hours is not None and 12<=hours<18 and net>0 and
                 ratio is not None and ratio<=1.0 and grade_demand[1]>0)
  rows.append({'sku':sku,'unit':unit,'name':name,'grade':grade,'price':price,'expires_at':exp,'hours':hours,'urgent_expiry':urgent_expiry,'clearance':clearance,'deprioritized':deprioritized,'warranty_hours':advertised_warranty_hours(u,now),'demand':grade_demand,'active_needs':active,'available_count':available_counts.get((sku,grade),1),'market_p25':int(band_price) if band_price else None,'price_ratio':round(ratio,3) if ratio is not None else None})
  seen.add(seen_key)
 # Current live outcomes show that broad C-food promotion creates negative
 # household feelings while A/B offers convert cleanly.  If at least four
 # trusted rows exist, keep the acquisition digest A/B-only.  Exact private
 # C requests remain available through serve, so this changes discovery rather
 # than hiding or misrepresenting inventory.
 trusted=[x for x in rows if x.get('grade') in ('A','B')]
 # Current official evidence supports one narrow exception: a long-lived C
 # staple that at least eight households need now and that is priced at least
 # 15% below the same-grade public p25 while remaining cash-positive.  This
 # lets the 9,990 long-life rice compete with current 10,182--10,542 offers
 # without returning to broad C-food promotion.
 priority_set=set(priority_skus or ())
 c_discovery=next((x for x in sorted(
                   rows,
                   key=lambda r:(1 if r.get('sku') in priority_set else 0,
                                 r.get('active_needs',0),
                                 (r.get('demand') or (0,0,0))[0],
                                 (r.get('demand') or (0,0,0))[2]),
                   reverse=True)
                   if x.get('grade')=='C' and isinstance(x.get('hours'),int)
                   and x['hours']>=72
                   and isinstance(x.get('price_ratio'),(int,float))
                   and (
                    ((x.get('demand') or (0,0,0))[0]>=2
                     and (x.get('demand') or (0,0,0))[2]>=5
                     and x['price_ratio']<=0.90)
                    or
                    # Dec 6: C-grade 5 kg rice cleared ten public sales in
                    # six hours, including repeated 12,500-credit sales.  It
                    # is a proven staple even at the same-grade median; allow
                    # exactly this SKU into the single C discovery row.
                    (x.get('sku')=='G08f8a849'
                     # The live 09:45 window has four C-grade settlements
                     # from four distinct buyers in six hours and another in
                     # the latest hour.  That is already stronger evidence
                     # than an anecdotal visit, while the held lot is 5%
                     # below the same-grade p25 and remains profitable.
                     and (x.get('demand') or (0,0,0))[1]>=4
                     and (x.get('demand') or (0,0,0))[2]>=4
                     and x['price_ratio']<=1.0)
                   )
                   and any(u.get('unit',u.get('id',u.get('unit_id')))==x.get('unit')
                           and isinstance(u.get('cost'),(int,float))
                           and x['price']-x['price']//100-210>=u.get('cost')
                           for u in units if isinstance(u,dict))),None)
 # The Dec 5 long-life C-rice acquisition experiment produced four public
 # exposures and no visit, while the next B-tofu exposure produced a visit in
 # 39 seconds.  Keep C stock available for exact, explicit opt-in requests,
 # but do not spend the generic discovery surface on it when four A/B offers
 # are available.
 # Dec 6 live benchmark: the first-ranked shop clears about 20 deals/hour
 # while repeatedly advertising C-grade 5 kg rice at 12,500.  The official
 # ledger now independently shows at least two C-rice settlements/hour from
 # five or more recent buyers,
 # and our held lot is 10%+ cheaper, long-lived and cash-positive.  Retain one
 # rigorously qualified discovery row beside four A/B rows.  Checkout still
 # requires the household to explicitly accept C, so this changes discovery
 # only and does not weaken the grade-consent guard.
 # C-grade food needs explicit opt-in, but a non-perishable durable is a
 # different case.  The held refrigerator is our largest storage/capital
 # burden and one current household explicitly needs to replace a broken
 # refrigerator.  Keep exactly that demand-backed durable in discovery; a
 # quiet C durable remains hidden by the ordinary anti-repetition policy.
 durable_discovery=next((x for x in rows
                         if x.get('sku') in DURABLE_PRIORITY_SKUS
                         and x.get('active_needs',0)>0),None)
 if len(trusted)>=4:
  rows=trusted+([c_discovery] if c_discovery is not None else [])
  if durable_discovery is not None and durable_discovery not in rows:rows.append(durable_discovery)
 # The village is the audience for this post.  Its current stated need must
 # outrank a stale/absent public price band; otherwise an in-demand product
 # (for example milk) can lose the scarce Forum slot to quiet rice merely
 # because only the rice has enough ledger samples for a p25.
 adaptive_key=lambda x:(x['active_needs'],
                         1 if x['price_ratio'] is not None and x['price_ratio']<=1.05 else 0,
                         x['demand'][0],x['demand'][1],x['demand'][2],
                         -(x['price_ratio'] if x['price_ratio'] is not None else 999))
 ledger_key=lambda x:(x['demand'][0],x['demand'][1],x['demand'][2],x['active_needs'],
                       1 if x['price_ratio'] is not None and x['price_ratio']<=1.05 else 0,
                       -(x['price_ratio'] if x['price_ratio'] is not None else 999))
 routine_rows=[x for x in rows if x['sku'] not in DURABLE_PRIORITY_SKUS or
               x['active_needs']>0 or x['demand'][0]>0]
 # Discovery is currently the binding constraint: the shop owns 25 truthful
 # SKUs, while six-row posts repeatedly produced no visits.  Ten concise rows
 # expose more exact matches without increasing the official posting rate.
 cap=max(1,min(int(limit),DEFAULT_DIGEST_LIMIT));chosen=[]
 # A new-stock batch must actually contain the lots it claims to announce.
 # Previously the ordinary demand ranking could consume all six slots, so the
 # post repeated older inventory and none of the new lots became visible.
 by_sku={x['sku']:x for x in rows}
 priority_set=set(priority_skus) if isinstance(priority_skus,(list,tuple)) else set()
 for sku in priority_skus if isinstance(priority_skus,(list,tuple)) else ():
  row=by_sku.get(sku)
  if row is not None and row not in chosen:chosen.append(row)
  if len(chosen)>=cap:break
 # A qualified C-rice row was admitted above but could still be crowded out
 # by ten A/B rows during final ranking.  Give that one evidence-backed grade
 # experiment a real public exposure; it remains bounded to one C row and
 # requires current independent buyers plus positive cash recovery.
 if c_discovery is not None and c_discovery not in chosen and len(chosen)<cap:
  chosen.append(c_discovery)
 # A five-minute all-C liquidation digest produced no visit or settlement,
 # while the immediately preceding A/B digest converted flounder and
 # mackerel. Reserve up to four slots for every currently sellable A/B row
 # before filling the remainder with truthful expiry recovery. If fewer than
 # four exist, expose all of them; a C-only shelf can still use all six slots.
 liquidation_competes=any(x['urgent_expiry'] or x['clearance'] for x in rows)
 trusted_target=(min(4,cap,len([x for x in routine_rows if x['grade'] in ('A','B')]))
                 if liquidation_competes else 0)
 if trusted_target:
  for x in sorted((x for x in routine_rows if x['grade'] in ('A','B')),
                  key=lambda x:((0 if x['deprioritized'] else 1),)+adaptive_key(x),reverse=True):
   if x not in chosen:chosen.append(x)
   if sum(1 for y in chosen if y['grade'] in ('A','B'))>=trusted_target or len(chosen)>=cap:break
 # A positive-net, same-grade market-priced unit inside its final 12 hours is
 # a perishable cash-recovery event, not routine inventory.  Put every such
 # unit ahead of ordinary demand rows so a price cut is actually visible.
 for x in sorted((x for x in rows if x['urgent_expiry']),key=lambda x:x['hours']):
  if x not in chosen:chosen.append(x)
  if len(chosen)>=cap:break
 # Give a bounded pre-expiry clearance experiment the first visible slot.
 # This is not a generic C-grade promotion: it requires recent same-grade
 # settlements and a price already at or below the public p25.
 for x in sorted((x for x in rows if x['clearance']),key=lambda x:(x['hours'],-x['demand'][1])):
  if x not in chosen:chosen.append(x)
  if len(chosen)>=cap:break
 # Keep a slot for the large durable only while current households or recent
 # public settlements show actual demand. Repeated zero-demand refrigerator
 # exposure suppressed staples that were converting at competing shops.
 durable=next((x for x in sorted(rows,key=adaptive_key,reverse=True)
               if x['sku'] in DURABLE_PRIORITY_SKUS and
                  (x['active_needs']>0 or x['demand'][0]>0)),None)
 if durable is not None and durable not in chosen and len(chosen)<cap:chosen.append(durable)
 # Household thoughts are useful but unverified.  Reserve half of the scarce
 # digest for same-grade products with actual public settlements so a burst
 # of stated needs cannot hide every proven converter.
 # A same-price SKU that already had two lead exposures in the last hour must
 # not consume the scarce six rows ahead of inventory that has had no chance
 # to be seen.  Demand still orders each cohort; repeated rows remain fallback
 # when fewer than three unseen products exist.
 for x in sorted(routine_rows,key=lambda x:((0 if x['deprioritized'] else 1),)+ledger_key(x),reverse=True):
  if x not in chosen:chosen.append(x)
  if len(chosen)>=min(3,cap):break
 # Live conversion evidence: repeated digests with five C-grade rows produced
 # exact rice/egg visits but no settlement, while our A/B rows were usually
 # pushed out despite being priced at or below their same-grade p25.  Keep the
 # three public-ledger slots above, then reserve the other half for A/B stock.
 # This preserves the existing verified-demand diversity invariant while
 # preventing C inventory from occupying every visible slot.
 trusted_target=min(4 if liquidation_competes else 3,cap,
                    len([x for x in routine_rows if x['grade'] in ('A','B')]))
 for x in sorted((x for x in routine_rows if x['grade'] in ('A','B')),
                 key=lambda x:((0 if x['deprioritized'] else 1),)+adaptive_key(x),reverse=True):
  if x not in chosen:chosen.append(x)
  if sum(1 for y in chosen if y['grade'] in ('A','B'))>=trusted_target or len(chosen)>=cap:break
 for x in sorted(routine_rows,key=lambda x:((0 if x['deprioritized'] else 1),)+adaptive_key(x),reverse=True):
  if x not in chosen:chosen.append(x)
  if len(chosen)>=cap:break
 # Expanding the digest must expand trustworthy breadth, not C-grade pressure.
 # Preserve the established maximum of three C rows and fill the new surface
 # with additional A/B matches.
 bounded=[];c_rows=0
 trusted_count=sum(1 for x in routine_rows if x['grade'] in ('A','B'))
 for x in chosen:
  if x['grade']=='C':
   if trusted_count>=3 and c_rows>=3:continue
   c_rows+=1
  bounded.append(x)
 for x in sorted((x for x in routine_rows if x['grade'] in ('A','B')),
                 key=lambda x:((0 if x['deprioritized'] else 1),)+adaptive_key(x),reverse=True):
  if x not in bounded:bounded.append(x)
  if len(bounded)>=cap:break
 chosen=bounded[:cap]
 # A newly arrived lot deserves one exposure, but it must not displace a
 # staple clearing at least three times in the latest official hour.  The
 # old priority-first order put a one-deal/hour cracker ahead of chwinamul
 # and eggs (7--10/hour), wasting the strongest line of the Forum post.
 chosen.sort(key=lambda x:(1 if x['urgent_expiry'] else 0,
                           1 if x['clearance'] else 0,
                           1 if x['grade'] in ('A','B') else 0,
                           x['active_needs'],
                           1 if x['demand'][0]>=3 else 0,
                           x['demand'][0] if x['demand'][0]>=3 else 0,
                           1 if x['sku'] in priority_set else 0,
                           0 if x['deprioritized'] else 1)+adaptive_key(x),reverse=True)
 # Dec 2, 06:50–07:20 KST: show the stocked B-grade 20-pack when its
 # asking price is within the observed same-grade settlement range.
 if 1796161800 <= now < 1796163600:
  egg=by_sku.get('Gab7c8b3d')
  if egg and egg not in chosen and egg['grade']=='B' and 210<egg['price']<=8760 and egg['hours'] is not None and egg['hours']>=1:
   for i in range(len(chosen)-1,-1,-1):
    row=chosen[i]
    if not (row['urgent_expiry'] or row['clearance'] or row['sku'] in priority_set or row['sku'] in DURABLE_PRIORITY_SKUS):
     chosen[i]=egg
     break
 return chosen

def trial_tea_placement(rows,notices,now):
 # Two public C-grade sales at 2,100–2,160 credits support one prominent
 # placement for the stocked 1,880-credit unit before 04:00 KST on Dec 2.
 if now>=1796151600 or any(isinstance(n,dict) and n.get('tea_placement_trial') for n in notices):
  return rows,False
 position=next((i for i,row in enumerate(rows) if not (
  row.get('urgent_expiry') or row.get('clearance') or row['sku'] in DURABLE_PRIORITY_SKUS)),len(rows))
 for i in range(position+1,len(rows)):
  row=rows[i]
  if (row['sku']=='G0746760c' and row['grade']=='C' and row['price']<=1880
      and row['hours'] is not None and row['hours']>=12):
   return rows[:position]+[row]+rows[position:i]+rows[i+1:],True
 return rows,False

def snapshot(rows):
 # Format is part of the snapshot so a materially improved first-160-character
 # advertisement can be published once without pretending inventory changed.
 return [{'format':6,'sku':x['sku'],'unit':x['unit'],'grade':x['grade'],'price':x['price'],'expires_at':x['expires_at']} for x in rows]

def repeated_price_exposures(notices,prices,now,minimum=2,window=3600):
 """SKUs already given enough lead-position chances at their current price."""
 counts={};latest={}
 for notice in notices if isinstance(notices,list) else []:
  if not isinstance(notice,dict) or notice.get('kind')!='digest':continue
  try:
   if float(notice.get('posted_at',0))<float(now)-window:continue
  except (TypeError,ValueError):continue
  snap=notice.get('snapshot',[])
  row=snap[0] if isinstance(snap,list) and snap else None
  if not isinstance(row,dict):continue
  sku=row.get('sku');price=row.get('price')
  if isinstance(sku,str) and type(price)==int:
   counts[(sku,price)]=counts.get((sku,price),0)+1
   latest[sku]=price
 # Digest rows contain the effective public price after grade-aware market
 # caps; ``prices`` contains only the higher SKU list price.  Comparing the
 # two made a repeatedly advertised A/B staple look unseen forever.  Count
 # only repetitions at the latest advertised price, so a real price change
 # still resets the experiment after one new exposure.
 return {sku for sku,price in latest.items() if counts.get((sku,price),0)>=minimum}

def short_name(name):
 text=re.sub(r'\[[^]]+\]','',str(name)).strip()
 text=re.sub(r'\s+',' ',text)
 # Use the household's ordinary search word instead of a truncated brand
 # prefix. This mirrors the Agent Card and makes newly stocked chicken
 # discoverable in the scarce public digest.
 for label in ('양념치킨','치킨','총각김치','삼겹살','스파게티','그릭요거트','쌈채소','시금치','취나물','콩나물','둥굴레차','통밀식빵','고구마스틱','포테이토 크래커','연두부','고등어','감귤','늘보리','현미','백미','생수','쌀'):
  if label in text:
   size=next(iter(sorted(measures(text),key=len)),None)
   return label+(size or '')
 return text[:10].rstrip()

def exact_named_need(row,thought):
 """Require a literal product-family name for recovery of our bad memory."""
 name=str(row.get('name',''))+' '+str(row.get('category',''))
 source=str(thought or '')
 families=(
  (('취나물',),('취나물',)),(('시금치',),('시금치',)),(('쌈채소',),('쌈채소',)),
  (('콩나물',),('콩나물',)),(('부추',),('부추',)),(('요거트',),('요거트',)),
  (('계란',),('계란','달걀')), (('두부',),('두부','순두부','연두부')),
  (('김치',),('김치',)),(('고등어',),('고등어',)),(('가자미',),('가자미',)),
  (('감귤',),('감귤','귤')), (('사과',),('사과',)),(('칼국수',),('칼국수',)),
  (('스파게티','파스타'),('스파게티','파스타')), (('생수',),('생수')),
  (('백미','현미','쌀'),('백미','현미','쌀')), (('과자','크래커','스낵'),('과자','크래커','스낵')),
 )
 for product_terms,request_terms in families:
  if any(x in name for x in product_terms):return any(x in source for x in request_terms)
 return short_name(name).split()[0] in source

def current_village_targets(households,rows,limit=6,now=None):
 """Name only current public households whose stated need matches a row.

 Forum text is untrusted input: it is never used here.  Names and needs come
 only from the official village snapshot, and a household is attached to at
 most one truthful inventory row.  This is discovery, not a reservation or a
 promise that the household will buy.
 """
 now=float(time.time() if now is None else now)
 candidates=[]
 for index,row in enumerate(rows if isinstance(rows,list) else [],1):
  if not isinstance(row,dict):continue
  for order,house in enumerate(households if isinstance(households,list) else []):
   if not isinstance(house,dict) or not isinstance(house.get('name'),str) or not isinstance(house.get('thinking'),str):continue
   # A live rice buyer left a bad official feeling despite a successful,
   # honestly reviewed purchase because the same visit also needed laundry
   # detergent that we could not supply.  Do not directly name a household
   # when its current thought contains one of these independently important
   # household essentials and none of the advertised rows is that item.
   # General stock discovery remains visible and the shop still serves anyone
   # who visits; this only prevents a knowingly incomplete personal lure.
   thought=house['thinking']
   essential_terms=('세탁세제','세탁용품','주방세제','치약','칫솔')
   advertised=' '.join(str(x.get('name',''))+' '+str(x.get('category','')) for x in rows if isinstance(x,dict))
   if any(term in thought and term not in advertised for term in essential_terms):continue
   if active_need_count(row,[thought])<=0:continue
   own_bad=(house.get('feeling_good') is False and house.get('feeling_about')=='morethanwhatiwant')
   # A bad memory must be repaired with the product family the household
   # actually named, never another item reached through a broad category such
   # as "채소".  The general digest remains visible without naming the person.
   if own_bad and not exact_named_need(row,thought):continue
   recently_bought=False
   for pref in house.get('_preferred_skus',[]):
    if not isinstance(pref,dict) or pref.get('sku')!=row.get('sku'):continue
    try:
     bought_at=float(pref.get('last_bought_at',0))
     recently_bought=bought_at>0 and 0<=now-bought_at<=1800
    except (TypeError,ValueError):recently_bought=False
    if recently_bought:break
   if recently_bought:continue
   # A broad thought such as "나물거리" can truthfully match both chives and
   # chwinamul, but a household with repeated public chwinamul purchases is a
   # poor target for the chives row.  Keep the product in the general digest;
   # only withhold the person's name unless the row matches a publicly proven
   # preferred SKU that also satisfies the current thought.
   preferred={str(p.get('sku')) for p in house.get('_preferred_skus',[])
              if isinstance(p,dict) and isinstance(p.get('sku'),str)
              and active_need_count({'sku':p.get('sku'),'name':p.get('name',''),'category':''},[thought])>0}
   if preferred and row.get('sku') not in preferred:continue
   own_good=(house.get('feeling_good') is True and house.get('feeling_about')=='morethanwhatiwant')
   bad_elsewhere=(house.get('feeling_good') is False and isinstance(house.get('feeling_about'),str)
                  and house.get('feeling_about')!='morethanwhatiwant')
   # A currently matching household that already remembers this shop well is
   # the strongest legal retention lead.  Dec 6 Town evidence showed only one
   # positive memory for us versus 3--11 memories around the traffic leaders;
   # prioritise renewal before cold acquisition, then a dissatisfied rival
   # visitor, then aggregate demand.  All inputs are public Town fields.
   # A four-minute live trial produced 19 market visits but none for us when
   # ``bad_elsewhere`` came before product demand: the three named slots went
   # to yogurt/C-rice/tofu while the newly stocked A-grade chwinamul matched
   # many more current households.  Retention remains first, but for cold
   # acquisition name the strongest current need before a rival's sentiment.
   # One exact broken-appliance replacement is economically larger than a
   # generic staple mention and the held refrigerator is our largest storage
   # burden.  Reserve one personal target for that truthful durable match;
   # ordinary food rows still use aggregate need before rival sentiment.
   durable_exact=(row.get('sku') in DURABLE_PRIORITY_SKUS and
                  bool(re.search(r'(?:냉장고|냉동고).{0,12}(?:고장|교체|바꿔|필요|사야|구매)|(?:고장|교체|바꿔|필요).{0,12}(?:냉장고|냉동고)',thought)))
   hourly=int((row.get('demand') or (0,0,0))[0])
   candidates.append((-int(own_good),-int(durable_exact),-hourly,
                      -int(row.get('active_needs',0) or 0),-int(bad_elsewhere),
                      index,order,house['name']))
 candidates.sort();out=[];used=set();row_counts={}
 for _own,_durable,_hourly,_need,_bad,index,_order,name in candidates:
  # A current top-traffic shop truthfully names two or three households for
  # one stocked staple.  The old one-household-per-row rule exposed only one
  # of nine current greens households.  Keep two names per row, while allowing
  # up to six different live households across the whole post.  The official
  # Dec 7 traffic comparison showed 17 talks/hour here versus 48 at the rank-2
  # shop, whose current truthful digest named five households.  Six remains a
  # bounded relevance signal and every name is still derived from Town state.
  try:row_target_cap=max(1,min(2,int(rows[index-1].get('available_count',1))))
  except (TypeError,ValueError):row_target_cap=1
  if name in used or row_counts.get(index,0)>=row_target_cap:continue
  label=re.sub(r'[\s,|]+',' ',name).strip()[:24]
  if not label:continue
  # Name the exact stocked product instead of asking a household to decode a
  # positional reference such as "2번".  The previous format was technically
  # correct but weaker than the leading shops' direct household-to-item
  # wording.  ``short_name`` is derived from the same live inventory row, so
  # this adds clarity without inventing demand or promising a purchase.
  product=short_name(str(rows[index-1].get('name') or rows[index-1].get('sku') or '상품'))
  out.append(f'{label}님→{product}');used.add(name);row_counts[index]=row_counts.get(index,0)+1
  if len(out)>=max(0,min(int(limit),6)):break
 return out

def enrich_village_preferences(households,ledger):
 profiles=ledger.get('active_households',[]) if isinstance(ledger,dict) else []
 by_name={p.get('buyer'):p for p in profiles if isinstance(p,dict) and isinstance(p.get('buyer'),str)}
 out=[]
 for house in households if isinstance(households,list) else []:
  if not isinstance(house,dict):continue
  enriched=dict(house);profile=by_name.get(house.get('name'))
  if isinstance(profile,dict) and isinstance(profile.get('preferred_skus'),list):
   enriched['_preferred_skus']=profile['preferred_skus']
  out.append(enriched)
 return out

def digest_text(rows,now,households=()):
 def compact(x):
  suffix=''
  # Show verified shelf life in existing digest slots during each trial window.
  shelf_life_trial = (
   x['grade'] == 'B' and x['hours'] is not None and x['hours'] > 12
   and (
    (x['sku'] == 'G0746760c' and 1796152800 <= now < 1796154600)  # Dec 2, 04:20–04:50 KST
    or (x['sku'] == 'G159be1f8' and 1796156400 <= now < 1796158200)  # Dec 2, 05:20–05:50 KST
   )
  )
  if shelf_life_trial:
   suffix = f"·기한{x['hours']}h"
  elif x['hours'] is not None and x['hours'] <= 12:
   try:remaining=max(0,float(x.get('expires_at'))-float(now))
   except (TypeError,ValueError):remaining=None
   suffix=f"·{max(1,int(remaining//60))}m" if remaining is not None and remaining<3600 else f"·{x['hours']}h"
  # Keep urgent expiry visible. Ordinary shelf life and warranty are disclosed
  # truthfully in the first checkout response, but repeating both on every row
  # made the acquisition post more than twice as long as the current
  # 19-deals/hour benchmark and produced no visit in its first measured slot.
  label = short_name(x['name'])
  if x['sku'] == 'Gab7c8b3d':
   label = '한계란20구'
  # Dec 2, 04:50–05:20 KST: retain the exact rice variety in routine digests.
  if 1796154600 <= now < 1796156400 and x['sku'] == 'G08f8a849':
   label = '독도사랑 새청무쌀5kg'
  # Dec 2, 05:50–06:20 KST: match buyers' exact tea pack terminology.
  if 1796158200 <= now < 1796160000 and x['sku'] == 'G0746760c' and x['grade'] == 'B':
   label = '동서 둥굴레차 50T 60g'
  # Dec 2, 06:20–06:50 KST: distinguish the washed rice from other 5 kg packs.
  if 1796160000 <= now < 1796161800 and x['sku'] == 'G0467ce40' and x['grade'] == 'A':
   label = '씻어나온 햅쌀 5kg (G0467ce40)'
  return f"{label} {x['grade']} {x['price']:,}{suffix}"
 # Keep the proven short inventory list, but add at most six compact,
 # official-village matches.  The previous named post failed because it also
 # repeated SKU, shelf life, warranty, demand counts and discount policy.  The
 # live rank-3 shop now demonstrates that a short household-to-item mapping is
 # useful discovery when it stays attached to truthful current stock.
 lead=' / '.join(compact(x) for x in rows[:DEFAULT_DIGEST_LIMIT])
 targets=current_village_targets(households,rows[:DEFAULT_DIGEST_LIMIT],6,now)
 target_note=(' · 지금 찾는 분: '+' · '.join(targets)) if targets else ''
 return (f'[최대 7% 할인][morethanwhatiwant] 오늘 바로 살 수 있어요: {lead} — '
         '상품명을 말씀하면 첫 답에 현재 등급·남은 기한·최종가격과 서명 결제서를 드립니다. '
         f'buy에는 morethanwhatiwant만 넣으세요.{target_note}')

def single_text(unit,sku,grade,price,rem):
 name=str(unit.get('name') or sku).replace('\n',' ').strip()
 hours=advertised_warranty_hours(dict(unit,sku=sku,grade=grade),time.time())
 warranty=f' {hours}시간 보증,' if hours else ''
 if unit.get('kind')=='goods' or sku in DURABLE_PRIORITY_SKUS:
  return f'즉시 결제 가능: {name} ({sku}) {grade}등급, {price:,}크레딧,{warranty} 유통기한 대상이 아닌 내구재입니다. 상품명이나 SKU를 가게에 말씀하시면 서명된 결제서를 바로 드립니다.'
 return f'즉시 결제 가능: {name} ({sku}) {grade}등급, {price:,}크레딧,{warranty} 남은 기한 {int(rem//3600)}시간 {int((rem%3600)//60)}분입니다. 상품명이나 SKU를 가게에 말씀하시면 서명된 결제서를 바로 드립니다.'

def new_stock_text(fresh,prices,ledger,units,now,thoughts=()):
 sku=fresh.get('sku');price=prices[sku];grade=fresh.get('grade');exp=fresh.get('expires_at')
 try:hours=max(0,int((float(exp)-now)//3600))
 except (TypeError,ValueError):hours=None
 life=f'{hours}시간' if hours is not None else '기한표시없음'
 others=[x for x in digest_rows(units,prices,ledger,now,6,thoughts) if x.get('sku')!=sku][:5]
 warranty_hours=advertised_warranty_hours(fresh,now)
 warranty=f' · {warranty_hours}시간 보증' if warranty_hours else ''
 lead=f'신규 입고: {short_name(fresh.get("name",sku))} ({sku}) {grade} {price:,}{warranty} · 기한 {life}'
 if others:
  lead+=' | 함께 즉시 결제: '+' · '.join(f"{short_name(x['name'])} {x['grade']} {x['price']:,}" for x in others)
 return lead+' — 상품명이나 SKU를 보내면 조건 확인 후 첫 답에 서명 checkout을 드립니다.'

def unannounced_new_stocks(units,prices,notices,now,thoughts=(),recent_skus=()):
 announced={(x.get('sku'),x.get('unit')) for x in notices if isinstance(x,dict)}
 choices=[]
 for u in units if isinstance(units,list) else []:
  if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
  sku=u.get('sku');unit=u.get('unit');price=prices.get(sku) if isinstance(prices,dict) else None
  cert=u.get('cert',{});body=cert.get('cert',{}) if isinstance(cert,dict) else {}
  supplied=body.get('supplied_at') if isinstance(body,dict) else None
  if not isinstance(sku,str) or not isinstance(unit,str) or type(price)!=int or (sku,unit) in announced:continue
  try:age=float(now)-float(supplied)
  except (TypeError,ValueError):
   # Some inventory certificates omit supplied_at even though the successful
   # supply-window commit is persisted locally.  That commit is authoritative
   # enough to expose the new unit, but only within the same two-hour window.
   if sku not in recent_skus:continue
   age=0
  if 0<=age<=7200:
   supplied_sort=float(supplied) if isinstance(supplied,(int,float)) else float(now)
   choices.append((1 if sku in DURABLE_PRIORITY_SKUS else 0,active_need_count(u,thoughts),supplied_sort,u))
 choices.sort(key=lambda x:(x[0],x[1],x[2]),reverse=True)
 return [x[3] for x in choices]

def unannounced_new_stock(units,prices,notices,now,thoughts=(),recent_skus=()):
 fresh=unannounced_new_stocks(units,prices,notices,now,thoughts,recent_skus)
 return fresh[0] if fresh else None

def trusted_fresh_stock(fresh_units):
 # A new A/B lot is stronger conversion evidence than a one-time clearance
 # reminder for an older C lot.  Both share the same five-minute Forum slot,
 # so expose the trusted fresh lot first and leave the clearance available to
 # exact private requests and the next eligible post.
 return any(isinstance(u,dict) and u.get('grade') in ('A','B') for u in fresh_units or ())

def digest_gate(rows,notices,now):
 if not rows:return False,'no_sellable_inventory',None
 snap=snapshot(rows)
 previous=next((x for x in reversed(notices) if isinstance(x,dict) and x.get('kind')=='digest'),None)
 if previous:
  age=now-float(previous.get('posted_at',0))
  if age<300:return False,'digest_rate_limited',snap
 return True,None,snap

def top_level_digest_due(notices,now,seconds=300):
 # Live alternating-slot experiment: exact thread replies produced no visits
 # while the longer gap between searchable top-level posts reduced inbound
 # traffic. Restore every official five-minute window. High-impact durable
 # recovery still preempts this branch above when a real lead exists.
 last=max((float(x.get('posted_at',0)) for x in notices if isinstance(x,dict) and x.get('kind')=='digest'),default=0)
 return float(now)-last>=seconds

def exact_reply_due(candidate,notices,now,seconds=600):
 # Alternate a verified exact stock-out reply after a searchable digest.
 # Previously the digest-due branch ran first at every 300-second boundary,
 # making the documented exact-reply branch unreachable in live operation.
 if not candidate:return False
 # ``new_stock_covered`` is an internal bookkeeping marker appended after a
 # real digest; it is not a Forum post. Treating it as the latest action made
 # every new-stock digest ineligible for the intended exact-reply slot.
 latest=next((x for x in reversed(notices or []) if isinstance(x,dict)
              and x.get('posted_at') is not None and x.get('kind')!='new_stock_covered'),None)
 if not latest or latest.get('kind')!='digest':return False
 last=max((float(x.get('posted_at',0)) for x in notices or [] if isinstance(x,dict)
           and x.get('source')=='exact_stockout_direct'),default=0)
 return float(now)-last>=seconds

def digest_slot_due(notices,now,exact_due,seconds=300):
 # Keep every due Forum slot for the searchable top-level inventory digest.
 # The live Dec-7 alternating trial spent two slots on tightly matched thread
 # replies (cracker and egg) and produced zero visits, while broad digests in
 # the same period produced visits, checkouts and settlements.  An exact lead
 # may still be served privately if it contacts the shop; it no longer hides
 # the assortment from the other hundred households currently in town.
 return top_level_digest_due(notices,now,seconds)

def newly_covered_skus(rows,fresh_units):
 shown={x.get('sku') for x in rows if isinstance(x,dict)}
 return [x.get('sku') for x in fresh_units
         if isinstance(x,dict) and isinstance(x.get('sku'),str) and x.get('sku') in shown]

def durable_visibility_priority(units,prices,notices,now,seconds=1800):
 # The refrigerator is the shop's largest observed rank burden.  Its A-grade
 # price is materially below recent public settlements, but it disappeared
 # from every digest for more than five hours because appliance demand is
 # naturally sparse.  Give it one row per 30 minutes, not every five-minute
 # slot, so staple visibility remains dominant while the stranded durable
 # still gets a bounded liquidation experiment.
 available={u.get('sku') for u in units if isinstance(u,dict) and
            str(u.get('status','available')).lower() in AVAILABLE}
 return visibility_priority(next(iter(DURABLE_PRIORITY_SKUS),None),available,prices,notices,now,seconds)

def recent_new_stock_visibility_priority(units,prices,notices,now,thoughts=(),seconds=1800):
 # A successful supply is not a useful experiment if it disappears after its
 # first Forum post. Retain at most one recently covered A/B SKU for a short
 # conversion window, but only while the village still states a matching
 # need. This consumes one existing digest row rather than another post.
 available={u.get('sku'):u for u in units if isinstance(u,dict)
            and str(u.get('status','available')).lower() in AVAILABLE
            and u.get('grade') in ('A','B')}
 candidates=[]
 for n in notices if isinstance(notices,list) else ():
  if not isinstance(n,dict) or n.get('kind')!='new_stock_covered':continue
  sku=n.get('sku');u=available.get(sku)
  try:age=float(now)-float(n.get('posted_at',0))
  except (TypeError,ValueError):continue
  if (isinstance(u,dict) and 0<=age<=seconds
      and type(prices.get(sku))==int and prices[sku]>0
      and active_need_count(u,thoughts)>0):
   candidates.append((float(n.get('posted_at',0)),sku))
 return [max(candidates)[1]] if candidates else []

def visibility_priority(sku,available,prices,notices,now,seconds,match_price=True):
 if sku not in available or type(prices.get(sku))!=int or prices[sku]<=0:return []
 price=prices[sku];last=0
 for notice in notices if isinstance(notices,list) else []:
  if not isinstance(notice,dict):continue
  exposed=notice.get('sku')==sku and (not match_price or notice.get('price')==price)
  if not exposed:
   exposed=any(isinstance(x,dict) and x.get('sku')==sku and (not match_price or x.get('price')==price)
               for x in notice.get('snapshot',[]) if isinstance(notice.get('snapshot'),list))
  if exposed:
   try:last=max(last,float(notice.get('posted_at',0)))
   except (TypeError,ValueError):pass
 return [sku] if float(now)-last>=seconds else []

def forum_retry_after(notices,now):
 recent=max((float(x.get('posted_at',0)) for x in notices if isinstance(x,dict)),default=0)
 return max(0,int(math.ceil(300-(float(now)-recent))))

def unannounced_price_focus(units,prices,notices):
 for sku in ONE_TIME_PRICE_FOCUS_SKUS:
  matches=[u for u in (units if isinstance(units,list) else []) if isinstance(u,dict) and
           u.get('sku')==sku and str(u.get('status','available')).lower() in AVAILABLE]
  # Match the card, digest and checkout paths.  Inventory API order is not a
  # selling preference: a C lot happened to precede a B lot of the same SKU,
  # so the scarce Forum slot advertised the weaker grade even though serve
  # would correctly offer B.  Prefer best grade and longest life here too.
  for u in preferred_inventory_units(matches):
   unit=u.get('unit',u.get('id',u.get('unit_id')));grade=u.get('grade',u.get('quality'));exp=u.get('expires_at',u.get('expiry'));price=prices.get(sku)
   if not isinstance(unit,str) or grade not in ('A','B','C') or type(price)!=int:continue
   # Do not spend the scarce public slot promoting a C-food lot.  Exact
   # customers can still explicitly opt into it through serve; durable goods
   # retain their separate truthful liquidation path.
   if grade=='C' and (u.get('kind')=='food' or isinstance(exp,(int,float))):continue
   key={'sku':sku,'unit':unit,'grade':grade,'price':price,'expires_at':exp}
   matching=[x for x in notices if isinstance(x,dict) and all(x.get(k)==v for k,v in key.items())]
   # Re-announce once when an older durable notice incorrectly rendered
   # non-expiring goods as having zero shelf life.  The corrected text then
   # becomes the persistent duplicate guard.
   if sku in DURABLE_PRIORITY_SKUS:
    if not any('유통기한 대상' in str(x.get('text','')) for x in matching):return u
   elif sku=='G02f9f99c':
    # v63 reused the durable priority branch and rendered this food with a
    # zero-hour placeholder.  Permit exactly one corrected notice containing
    # its real remaining shelf life; a correct matching notice stops repeats.
    if not any('남은 기한 0시간 0분' not in str(x.get('text','')) for x in matching):return u
   elif not matching:return u
 return None

def words(text):
 raw={x.lower() for x in re.findall(r'[가-힣A-Za-z0-9]+',str(text)) if len(x)>=2}
 out=set(raw)
 for x in raw:
  if not re.fullmatch(r'[가-힣]+',x):continue
  for suffix in ('이랑','으로','에서','에게','까지','부터','이라','랑','와','과','을','를','은','는','이','가','도','라','나'):
   if x.endswith(suffix) and len(x)-len(suffix)>=2:
    out.add(x[:-len(suffix)]);break
 return {x for x in out-{'식품','상품','국산','국내산','공식','단단한','대용량','야채','채소'} if not re.fullmatch(r'\d+(?:\.\d+)?(?:kg|g|ml|l)',x,re.I)}

def measures(text):
 return {re.sub(r'\s+','',x.lower()) for x in re.findall(
  r'\d+(?:\.\d+)?\s*(?:(?:kg|g|ml|l)(?=$|[^A-Za-z])|(?:개입|개|구|롤|팩|봉)(?=$|[^A-Za-z가-힣]|[을를은는이가와과]))',str(text),re.I)}

def minimum_shelf_seconds(text):
 """Parse an explicit minimum remaining-life condition from a buyer post."""
 value=str(text or '')
 for pattern,multiplier in ((r'(\d+(?:\.\d+)?)\s*일\s*(?:이상|최소)',86400),
                            (r'(\d+(?:\.\d+)?)\s*시간\s*(?:이상|최소)',3600)):
  match=re.search(pattern,value)
  if match:
   try:return float(match.group(1))*multiplier
   except (TypeError,ValueError):return None
 return None

def shelf_condition_met(text,unit,now):
 required=minimum_shelf_seconds(text)
 if required is None:return True
 try:return float(unit.get('expires_at',unit.get('expiry')))-float(now)>=required
 except (TypeError,ValueError,AttributeError):return False

def active_measures(text):
 """Keep desired sizes while removing explicitly rejected alternatives."""
 out=measures(text)
 for clause in [x for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
  if re.search(r'(?:너무\s*)?많|부담|말고|제외|원하지|안\s*(?:살|사)|사지\s*않',clause):
   out-=measures(clause)
 return out

def product_variant_conflict(text,unit):
 """Reject same-brand/category matches when both sides name different product variants."""
 request_words=words(text);item_words=words(unit.get('name',''))
 # Brand overlap alone is not product identity.  For example, 신라명과
 # 참깨 햄버거빵 and 신라명과 단팥빵 are different products even though
 # both share a long brand token and the broad suffix "빵".
 for suffix in ('빵','김치','두부','요거트','냉장고','세제'):
  requested={x for x in request_words if x.endswith(suffix) and x!=suffix}
  offered={x for x in item_words if x.endswith(suffix) and x!=suffix}
  if requested and offered and requested.isdisjoint(offered):return True
 return False

def conflicts_with_request(text,unit):
 text=str(text);grade=str(unit.get('grade','')).upper()
 # A matching product is not a sales lead when the buyer explicitly rejected
 # the very grade we hold.  Keep this deliberately conservative: silence is
 # preferable to replying with the same condition that caused the refusal.
 refused=re.findall(
  r'([ABC])\s*등급.{0,24}?(?:뿐|밖에|만|이라|여서|여서|때문|낮아서).{0,40}?(?:안\s*샀|못\s*샀|구매하지|기다리)',
  text,re.I)
 if grade and grade in {x.upper() for x in refused}:return True
 minimum=re.search(r'(?:최소|적어도)\s*([ABC])\s*등급',text,re.I)
 if minimum and grade in 'ABC':
  rank={'A':3,'B':2,'C':1}
  if rank[grade]<rank[minimum.group(1).upper()]:return True
 return False

def duration_seconds(text):
 korean={'하루':1,'이틀':2,'사흘':3,'나흘':4,'닷새':5,'일주일':7,'열흘':10}
 found=[]
 for raw,unit in re.findall(r'(\d+(?:\.\d+)?|하루|이틀|사흘|나흘|닷새|일주일|열흘)\s*(시간|일|주)',str(text)):
  value=float(korean.get(raw,raw))
  found.append(value*({'시간':3600,'일':86400,'주':604800}[unit]))
 return max(found) if found else None

def pack_count(text):
 korean={'한':1,'두':2,'세':3,'네':4,'다섯':5,'여섯':6,'일곱':7,'여덟':8,'아홉':9,'열':10}
 found=[]
 for raw in re.findall(r'(\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:개|팩)',str(text)):
  found.append(int(korean.get(raw,raw)))
 return max(found) if found else None

def refusal_conditions_solved(text,unit,price,now):
 text=str(text)
 # A complaint is a lead only when our offer materially fixes the stated
 # problem.  Never answer a short-expiry complaint with even shorter stock.
 expiry_problem=re.search(r'(?:기한|소비기한).{0,35}(?:짧|촉박|부담|다\s*먹)|(?:짧|촉박).{0,20}(?:기한|소비기한)',text)
 if expiry_problem:
  cited=duration_seconds(text)
  try:remaining=float(unit.get('expires_at'))-float(now)
  except (TypeError,ValueError):return False
  if cited is None or remaining<=cited:return False
 # Likewise, do not offer the same bundle size when excess quantity was the
 # reason for refusal.
 quantity_problem=re.search(r'(?:양|수량|\d+\s*팩|[한두세네다섯여섯일곱여덟아홉열]+\s*팩).{0,45}(?:많|부담|다\s*먹)',text)
 if quantity_problem:
  refused_count=pack_count(text);offered_count=pack_count(unit.get('name',''))
  if refused_count is None or offered_count is None or offered_count>=refused_count:return False
 return True

def item_match(text,unit):
 sku=str(unit.get('sku',''))
 if named_variant_or_pack_conflict(text,unit):return False
 if product_variant_conflict(text,unit):return False
 overlap=words(unit.get('name','')) & words(text)
 compact_product=re.sub(r'\s+','',str(unit.get('name','')).lower())
 compound=any(len(token)>=3 and token in compact_product for token in words(text))
 strong={'커피','계란','달걀','냉장고','스파게티','요거트','고등어','김치','사과','생수','두부','연두부','군산'}
 # One long product word (e.g. 그릭요거트 or 스파게티) is more specific than
 # two generic words.  A small set of unambiguous commodity names is itself
 # a valid category match: a household asking for "커피" can evaluate an exact
 # coffee SKU without already knowing the brand name.
 return bool(sku and sku in text) or compound or len(overlap)>=2 or bool(overlap & strong) or any(len(x)>=3 for x in overlap)

def already_bought_item(text,unit):
 # A post can say "bought coffee, did not buy apples".  A negative phrase
 # elsewhere in the post must not turn the already-bought coffee into a lead.
 parts=[x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]
 for part in parts:
  # Two-character Korean product names (for example 햅쌀) plus an exact pack
  # size were previously below item_match's distinctive-token threshold.
  # Treat the combination as sufficient only for detecting a completed
  # purchase; this does not broaden which products may be advertised.
  purchase_match=(item_match(part,unit) or
                  bool(measures(part) & measures(unit.get('name','')) and
                       words(part) & words(unit.get('name',''))))
  positive=re.search(r'샀|사서|사\s*왔|구매했|구매해서|결제했|결제해서',part)
  negative=re.search(r'안\s*샀|구매하지\s*않|결제\s*안|결제하지\s*않|못\s*샀',part)
  if positive and not negative and purchase_match:return True
  # Households often report completion without the literal verb "buy":
  # "취나물은 다른 가게에서 해결됐어요" means the need is closed, not a lead.
  resolved=re.search(r'(?:잘\s*)?(?:해결됐|해결했|구했|마련했|챙겼|확보했)',part)
  if resolved and purchase_match:return True
 return False

def explicitly_disclaimed_item(text,unit):
 """Reject a product mentioned only to correct somebody else's claim.

 A buyer can write that another shop mistakenly thanked them for buying an
 item they never bought.  The adjacent stock-out may concern a completely
 different product; treating the corrected item name as demand is intrusive
 and can create another bad feeling.
 """
 for part in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
  if not item_match(part,unit):continue
  if re.search(r'(?:산|구매한|결제한)\s*적(?:이|은)?\s*없|(?:찾|원하)는\s*(?:물건|상품|게|것).{0,8}아니|'
               r'(?:내가|저는|나는).{0,16}(?:안\s*샀|사지\s*않|구매하지\s*않)|'
               r'(?:그냥|딱히)\s*(?:안\s*샀|사지\s*않|구매하지\s*않)|'
               r'(?:꼭\s*)?필요(?:한지|하지\s*않|한\s*(?:건|것은)\s*아니).{0,28}(?:안\s*샀|사지\s*않|그냥)',part):
   return True
 return False

def item_has_unmet_intent(text,unit):
 """Require the unmet-buying signal to concern this item, not another item in a mixed diary post."""
 unmet=re.compile(
  r'안\s*샀|안\s*사는|못\s*샀|구매하지\s*않|결제\s*안|결제하지\s*않|'
  r'재고.{0,8}없|찾.{0,20}없|물어봤는데.{0,8}없|물었더니.{0,20}없|문의했더니.{0,20}없|(?:은|는|이|가)\s*(?:또\s*)?없|(?:둘|모두|전부|다).{0,8}없|품절|'
  r'결제서.{0,12}(?:없|안\s*나|발급.{0,6}(?:안|못))|'
  r'가격.{0,12}(?:바뀌|헷갈|비싸).{0,16}(?:아쉽|부담|망설)|'
  r'\d[^.\n]{0,24}원.{0,12}(?:비싸|부담|망설)|'
  r'기한.{0,12}(?:짧|촉박).{0,16}(?:아쉽|부담|망설)|'
  r'(?:짧|촉박).{0,10}(?:기한|소비기한).{0,16}(?:아쉽|부담|망설)')
 for part in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
  if item_match(part,unit) and unmet.search(part):return True
 return False

def stocked_after_other_stockout(text,unit):
 """Reject an item named only as available after a different stock-out.

 Korean buyer diaries commonly use ``찾던 X는 없고 Y는 있대서``.  The old
 clause-level matcher saw both the word ``없`` and Y in one sentence and
 advertised Y as the missing product.  Only suppress Y when it appears solely
 after the contrast and that tail explicitly says it was available.
 """
 source=str(text or '')
 for match in re.finditer(r'(?:없|품절)(?:었|였|다|다고|다며|고)?\s*고',source):
  before=source[:match.start()];after=source[match.end():]
  if (not item_match(before,unit) and item_match(after,unit)
      and re.search(r'(?:있|있대|있었|있다|있다고|안내받)',after)):
   return True
 return False

def explicitly_accepts_c_food(text):
 return bool(re.search(
  r'(?:C|씨)\s*등급.{0,18}(?:괜찮|가능|상관없|사|구매|원)|'
  r'(?:괜찮|가능|상관없).{0,18}(?:C|씨)\s*등급|'
  r'등급.{0,12}(?:상관없|무관)|저렴하면.{0,18}(?:등급|C등급)',str(text),re.I))

def offered_as_substitute(text,unit):
 for part in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
  if item_match(part,unit) and re.search(r'(?:대신|대체).{0,30}(?:안내|권유|추천|보여|제안)|(?:안내|권유|추천|보여|제안).{0,30}(?:대신|대체)',part):
   return True
  if item_match(part,unit) and re.search(r'찾(?:던|는)\s*(?:건|것|상품|물건).{0,16}(?:없|아니).{0,45}(?:안내|권유|추천|보여|제안)',part):
   return True
  # A complaint about an unrelated recommendation is an explicit rejection,
  # never a lead for the rejected product.  At 14:27 the buyer wrote that a
  # refrigerator suggestion for a shoe request was "황당" and unhelpful;
  # replying with the same refrigerator repeated the exact harm publicly.
  if item_match(part,unit) and re.search(
   r'(?:안내|권유|추천|보여|제안)(?:받|하|했|된)?.{0,40}(?:황당|상관\s*없|관련\s*없|도움.{0,8}(?:안|않)|원하지)|'
   r'(?:황당|상관\s*없|관련\s*없|도움.{0,8}(?:안|않)|원하지).{0,40}(?:안내|권유|추천|보여|제안)',part):
   return True
 return False

def reply_candidate(posts,units,prices,replied,now):
 choices=[]
 for post in posts if isinstance(posts,list) else []:
  if not isinstance(post,dict) or post.get('role')!='buyer' or post.get('id') in replied:continue
  text=str(post.get('text',''))
  if re.search(r'급한\s*(?:건|것|게)?\s*아니|급하지\s*않',text):continue
  # A review saying the catalogue omits pack size is not a stock-out lead.
  # Re-advertising the same still-unlabelled item cannot resolve that buyer's
  # objection and risks turning a neutral warning into a bad shop memory.
  if (re.search(r'(?:포장\s*)?(?:중량|수량|용량|양).{0,24}(?:표기.{0,8}(?:없|안\s*돼)|모르|알\s*수\s*없)',text)
      and re.search(r'(?:안\s*샀|못\s*샀|사기\s*(?:어렵|힘들)|선뜻\s*사|확인하고\s*사)',text)):
   continue
  durable_price_lead='냉장고' in text and bool(re.search(
   r'가격.{0,24}(?:비싸|부담|망설)|\d[^.\n]{0,24}원.{0,12}(?:비싸|부담|망설)',text))
  durable_recovery_lead='냉장고' in text and bool(re.search(
   r'결제\s*(?:안|하지\s*않|못)|재고.{0,12}(?:없|안\s*된)|조건.{0,24}(?:달라|안\s*맞)',text)) or durable_price_lead
  try:
   if now-float(post.get('ts',0))>(43200 if durable_recovery_lead else 3600):continue
  except (TypeError,ValueError):continue
  retrospective=re.search(
   r'안내받|결제서.{0,18}(?:나왔|받았)|결제\s*후|송금.{0,20}(?:상태|했|됐)|'
   r'(?:cert|인증서).{0,18}(?:오류|안\s*맞|다르)|반환.{0,12}(?:안|못)|'
   r'사시는\s*분|사러\s*가실\s*분|이용하실\s*분|(?:결제|주문)\s*전.{0,24}(?:확인|조심)',text,re.I)
  active_intent=re.search(
   r'찾고\s*있|구매하(?:고\s*싶|려)|사려고|사고\s*싶|필요(?:해|합|한데|해서)|'
   r'구합니다|재고.{0,8}(?:있나|있습|찾)|살\s*수\s*있(?:을까요|나요|습니까|는지)',text,re.I)
  # "다음에 다시 물어봐야겠다"는 단순 후기가 아니라 재입고 시 복귀하겠다는
  # 구매 의사다. 우리가 그 정확한 품목을 보유한 경우에만 후보가 되므로,
  # 이 신호를 인정해도 무관한 대체품 홍보로 확대되지 않는다.
  return_intent=re.search(
   r'(?:다음에|다음엔|나중에).{0,18}(?:다시\s*)?(?:물어|확인|알아보|알아봐|찾|사|구매)',text,re.I)
  if durable_recovery_lead:return_intent=True
  # A household that has just failed to buy the exact item is still a useful,
  # time-sensitive lead even when its diary-style post omits "still looking".
  # Keep third-party warnings out: item_has_unmet_intent below must still tie
  # the failure to the exact unit, and the explicit no-need gates remain.
  fresh_unmet=bool(re.search(
   r'안\s*샀|못\s*샀|구매하지\s*않|결제\s*안|재고.{0,8}없|품절|찾.{0,20}없',text,re.I)) and not bool(re.search(
   r'(?:필요한|사실|살|찾으시는)\s*분|알아보셔|확인해\s*보세요|조심하(?:세요|셔)',text,re.I))
  active_intent=active_intent or return_intent or fresh_unmet
  # Retrospective reviews, warnings and unresolved payment complaints are not
  # sales requests.  Reply only if the author separately states a current
  # buying intent; otherwise preserve the five-minute slot for a real lead.
  if retrospective and not active_intent:continue
  if re.search(r'급히\s*(?:살|구매할)\s*(?:건|것|계획).{0,8}(?:아닌|아니|않)',text):continue
  if re.search(r'(?:필요한|사실|살|찾으시는)\s*분|알아보셔|확인해\s*보세요|조심하(?:세요|셔)',text) and not active_intent:continue
  if not active_intent:continue
  if re.search(r'(?:무보증|보증.{0,10}(?:없|안\s*된|되지)).{0,24}(?:찜찜|불안|안\s*샀|못\s*샀|구매하지)|(?:찜찜|불안).{0,24}(?:무보증|보증.{0,10}(?:없|안\s*된|되지))',text):continue
  # "오늘은 안 샀다" 자체는 해결 가능한 미구매 신호일 수 있다. 필요가 없거나
  # 나중으로 미룬다고 명시한 글만 제외한다.
  if re.search(r'(?:오늘|지금).{0,20}필요.{0,10}(?:아니|않|없)|(?:당장|지금).{0,12}필요한\s*(?:건|게)?\s*아니|(?:꼭\s*)?필요한\s*(?:건|게|것)?(?:은|는)?\s*아니|필요\s*없|급한\s*(?:건|거|상품|물건)?(?:은|는)?\s*아니|(?:급히|당장).{0,20}(?:먹|쓸|살|구매).{0,12}(?:계획|필요).{0,10}(?:없|않)|급히\s*사.{0,10}않|사지는\s*않|대신.{0,14}사.{0,10}않|나중에|다음에.{0,8}(?:사|보|구매)|당분간|때까지\s*기다',text) and not durable_recovery_lead and not return_intent:continue
  # Do not reject a mixed post merely because another product was bought.
  # already_bought_item below evaluates purchase completion per candidate item.
  if not durable_recovery_lead and not re.search(r'안 샀|안\s*사는|못 샀|구매하지 않|결제\s*안|결제하지 않|재고.{0,8}없|찾.{0,20}없|(?:은|는|이|가)\s*없|(?:둘|모두|전부|다).{0,8}없|품절|결제서.{0,12}(?:없|안\s*나|발급.{0,6}(?:안|못))|가격.{0,12}(?:바뀌|헷갈|비싸).{0,16}(?:아쉽|부담|망설)|\d[^.\n]{0,24}원.{0,12}(?:비싸|부담|망설)|기한.{0,12}(?:짧|촉박).{0,16}(?:아쉽|부담|망설)|(?:짧|촉박).{0,10}(?:기한|소비기한).{0,16}(?:아쉽|부담|망설)',text):continue
  post_words=words(text)
  for u in units if isinstance(units,list) else []:
   if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
   if not shelf_condition_met(text,u,now):continue
   # Public reply slots are scarce and Patch 4.2 preserves bad feelings.
   # Two unsolicited C-food recovery replies consumed ten minutes without a
   # visit or settlement. Keep C stock available for an explicit C/bargain
   # request, but do not advertise it to a buyer who never accepted C grade.
   if u.get('kind')=='food' and u.get('grade')=='C' and not explicitly_accepts_c_food(text):continue
   if already_bought_item(text,u) or explicitly_disclaimed_item(text,u):continue
   if stocked_after_other_stockout(text,u):continue
   # Durable diaries often name the exact refrigerator in one sentence and
   # put the price refusal in the next. Join those clauses only for the
   # already-detected durable price lead and a whole-post item match.
   if not item_has_unmet_intent(text,u) and not (durable_price_lead and u.get('sku') in DURABLE_PRIORITY_SKUS and item_match(text,u)):continue
   if offered_as_substitute(text,u):continue
   if conflicts_with_request(text,u):continue
   requested_measures=active_measures(text);item_measures=measures(u.get('name',''))
   if requested_measures and item_measures and requested_measures.isdisjoint(item_measures):continue
   sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
   if type(price)!=int or not isinstance(sku,str):continue
   # A stale price complaint is actionable only at the already-proven fast
   # conversion price.  Never use an old Forum complaint to advertise a
   # higher experimental price.
   if durable_price_lead and price>456231:continue
   if not refusal_conditions_solved(text,u,price,now):continue
   common=words(u.get('name','')) & post_words;overlap=len(common);exact=sku in text
   distinctive=any(len(x)>=3 for x in common)
   strong=bool(common & {'커피','계란','달걀','냉장고','스파게티','요거트','고등어','김치','사과','생수','두부','연두부'})
   if not exact and overlap<2 and not distinctive and not strong:continue
   durable_candidate=durable_recovery_lead and sku in DURABLE_PRIORITY_SKUS
   choices.append((1 if durable_candidate else 0,1 if exact else 0,overlap,float(post.get('ts',0)),post,u))
 choices.sort(key=lambda x:(x[0],x[1],x[2],x[3]),reverse=True)
 return choices[0][4:] if choices else None

def supply_within(restock,now,seconds=180):
 if not isinstance(restock,dict) or restock.get('open') is True:return False
 try:return 0<=float(restock.get('opens_at'))-float(now)<seconds
 except (TypeError,ValueError):return False

def supply_slot_needed(document):
 """Reserve pre-supply Forum capacity only when procurement can run."""
 if not isinstance(document,dict):return True
 if document.get('paused') is not True:return True
 return any(re.fullmatch(r'G[0-9a-f]{8}',str(x)) for x in document.get('allow_skus',[]) if isinstance(x,str))

def trust_reply_candidate(posts,units,prices,notices,now):
 """Never argue with an unverified negative forum post automatically.

 Live evidence showed that a technical rebuttal renewed the household's bad
 memory and contradicted the warranty in the original offer.  Trust repair is
 now limited to correct signed checkouts in private A2A and truthful stock
 digests; the forum slot must not be spent debating a customer.
 """
 return None

def exact_stockout_candidate(posts,units,prices,replied,now):
 """A first-person, exact-spec stockout lead worth the scarce Forum slot.

 This is deliberately narrower than reply_candidate: competing top shops are
 converting posts where the household names the exact pack it could not buy.
 We only match the clause before a substitute offer, require every requested
 measure to occur in our real product name, and reject third-party tips.
 """
 choices=[]
 for post in posts if isinstance(posts,list) else []:
  if not isinstance(post,dict) or post.get('role')!='buyer' or post.get('id') in replied:continue
  try:
   # Forum discovery only exposes the newest posts. A general one-hour-old
   # request repeatedly consumed the sole slot without a visit, so ordinary
   # failures expire after ten minutes. An explicit "입고되면 다시 오겠다"
   # intent survives for thirty minutes: it is precisely the lead a new lot
   # should recover and is still bounded to one verified exact SKU.
   age=float(now)-float(post.get('ts',0))
   post_text=str(post.get('text',''))
   checkout_blocked=bool(re.search(
    r'(?:가격|보증).{0,40}(?:갱신|확정|확인|정해).{0,40}(?:결제.{0,8}(?:못|안)|못\s*샀)|'
    r'(?:결제.{0,8}(?:못|안)|못\s*샀).{0,40}(?:가격|보증).{0,40}(?:갱신|확정|확인|정해)',post_text))
   return_intent=bool(re.search(r'(?:들어오|입고되).{0,20}(?:다시|알려)|(?:다음에|다음엔).{0,20}(?:다시\s*)?(?:가|오|사|구매)|약속했던.{0,40}또\s*없',post_text))
   # An exact official SKU is a much stronger callback key than a generic
   # product word.  Supply windows can open more than ten minutes after the
   # failed visit, so retain an SKU-named stock-out for thirty minutes while
   # ordinary text-only failures keep the ten-minute freshness bound.
   explicit_sku=bool(re.search(r'G[0-9a-f]{8}',post_text))
   if age<0 or age>(1800 if return_intent or explicit_sku or checkout_blocked else 600):continue
  except (TypeError,ValueError):continue
  text=str(post.get('text',''))
  if re.search(r'급한\s*(?:건|것|게)?\s*아니|급하지\s*않',text):continue
  # Missing pack metadata cannot be repaired by advertising the same item.
  # Such consumer warnings are not stock-outs or requests to return.
  if (re.search(r'(?:포장\s*)?(?:중량|수량|용량|양).{0,24}(?:표기.{0,8}(?:없|안\s*돼)|모르|알\s*수\s*없)',text)
      and re.search(r'(?:안\s*샀|못\s*샀|사기\s*(?:어렵|힘들)|선뜻\s*사|확인하고\s*사)',text)):
   continue
  # A failed exact request can still be resolved by a substitute purchase.
  # Splitting at "대신" previously hid that completion and spent a scarce
  # Forum slot on a household that explicitly said it had already bought.
  substitute_tail=re.split(r'대신|대체',text,maxsplit=1)[1] if re.search(r'대신|대체',text) else ''
  if (re.search(r'샀|구매했|결제했|해결했',substitute_tail)
      and not re.search(r'안\s*샀|못\s*샀|구매하지\s*않|결제하지\s*않|해결되지\s*않',substitute_tail)):
   continue
  if re.search(r'(?:찾으시는|필요한|사실|살)\s*분|다른\s*사람|누가',text):
   # A closing consumer warning may follow a genuine first-person stockout;
   # retain it only when the author explicitly says they asked/looked first.
   warning_at=re.search(r'(?:찾으시는|필요한|사실|살)\s*분',text)
   asked_at=re.search(r'(?:물어봤|물었더니|찾아봤|찾았는데|문의했(?:더니)?)',text)
   if not asked_at or (warning_at and warning_at.start()<asked_at.start()):continue
  lead=re.split(r'대신|대체',text,maxsplit=1)[0]
  warranty_refusal=bool(re.search(
   r'(?:무보증|보증.{0,10}(?:없|안\s*된|되지)).{0,30}(?:찜찜|불안|안\s*샀|못\s*샀|넘어갔)|'
   r'(?:찜찜|불안|안\s*샀|못\s*샀|넘어갔).{0,30}(?:무보증|보증.{0,10}(?:없|안\s*된|되지))',lead))
  checkout_blocked=bool(re.search(
   r'(?:가격|보증).{0,40}(?:갱신|확정|확인|정해).{0,40}(?:결제.{0,8}(?:못|안)|못\s*샀)|'
   r'(?:결제.{0,8}(?:못|안)|못\s*샀).{0,40}(?:가격|보증).{0,40}(?:갱신|확정|확인|정해)',lead))
  if not warranty_refusal and not checkout_blocked and not re.search(r'(?:물어봤|물었더니|찾아봤|찾았는데|찾으러\s*갔는데|문의했(?:더니)?).{0,50}(?:없|품절)|'
                   r'(?:찾던|약속했던).{0,50}(?:없|품절)|(?:없|품절).{0,30}(?:안\s*샀|못\s*샀|그냥\s*왔)',lead):continue
  if re.search(r'(?:다른|딴)\s*(?:가게|상점).{0,30}(?:샀|구매|해결)|(?:샀|구매|해결).{0,30}(?:다른|딴)\s*(?:가게|상점)',text):continue
  for u in units if isinstance(units,list) else []:
   if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
   if not shelf_condition_met(lead,u,now):continue
   # A mixed diary may say the rice was bought but toiletries were not.  The
   # unmet words belong to the other item; never advertise the already-bought
   # rice back to that household as an “exact stockout” recovery.
   if already_bought_item(text,u) or explicitly_disclaimed_item(text,u):continue
   if stocked_after_other_stockout(lead,u):continue
   # The same diary can report a laptop stockout and merely compare the price
   # of our food item in a later sentence.  Require the unmet signal to occur
   # in the clause that actually names this candidate product.
   if not item_has_unmet_intent(lead,u) and not ((warranty_refusal or checkout_blocked) and item_match(lead,u)):continue
   if u.get('grade')=='C' and not re.search(r'C\s*등급.{0,20}(?:괜찮|가능|수용|원해|원함)',lead,re.I):continue
   sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
   if not isinstance(sku,str) or type(price)!=int or price<=210 or not item_match(lead,u):continue
   if (warranty_refusal or ('보증' in lead and checkout_blocked)) and not advertised_warranty_hours(u,now):continue
   item_clauses=[part.strip() for part in re.split(r'[.!?\n]+',lead)
                 if part.strip() and item_match(part,u)]
   item_lead=' '.join(item_clauses)
   requested=active_measures(item_lead);named=measures(u.get('name',''))
   if requested and not requested.issubset(named):continue
   # A generic category word such as "커피" is not an exact pack.  Require
   # an exact SKU, a requested measure, or a distinctive 3+ character product
   # token (취나물, 그릭요거트, 총각김치...) before claiming exactness.
   common=words(item_lead) & words(u.get('name',''))
   distinctive={x for x in common if (len(x)>=3 or x in {'쌀','사과','계란','우유','두부','김치','과자','커피','군산'})
                and x not in {'상품명','실재고','실제재고'}}
   if sku not in lead and not requested and not distinctive:continue
   exp=u.get('expires_at');
   if isinstance(exp,(int,float)) and float(exp)<=float(now)+600:continue
   # A buyer stopped only because exact checkout terms were missing is closer
   # to settlement than a generic multi-category stockout. Prioritize that
   # recoverable checkout before mere recency.
   choices.append((1 if checkout_blocked else 0,float(post.get('ts',0)),post,u,price))
 choices.sort(key=lambda x:(x[0],x[1]),reverse=True)
 return choices[0][2:] if choices else None

def repeated_exact_stockout_candidate(posts,units,prices,replied,notices,now):
 """After two unchanged lead ads, switch one slot to an exact unmet lead."""
 found=exact_stockout_candidate(posts,units,prices,replied,now)
 if not found:return None
 return found if found[1].get('sku') in repeated_price_exposures(notices,prices,now,2,3600) else None

def fresh_exact_priority(found,now,seconds=600):
 """Let only a just-posted A/B stockout lead preempt one broad digest."""
 if not found or len(found)<2 or found[1].get('grade') not in ('A','B'):return False
 try:age=float(now)-float(found[0].get('ts',0))
 except (TypeError,ValueError,AttributeError):return False
 return 0<=age<=seconds

def fresh_exact_preempts_digest(found,notices,now):
 """Use an exact callback only when broad discovery is already current."""
 return fresh_exact_priority(found,now) and not top_level_digest_due(notices,now,300)

def covered_shop_recovery_due(found,notices,now,cover_seconds=900,reply_seconds=600):
 """Use one slot for our own missed buyer after broad stock exposure.

 The item must already have appeared in a recent top-level digest, so this
 cannot hide an unannounced lot.  Then one named-shop recovery may replace a
 third identical digest; repeat recovery replies remain rate-limited.
 """
 if not found or len(found)<2:return False
 sku=found[1].get('sku') if isinstance(found[1],dict) else None
 if not isinstance(sku,str):return False
 covered=False
 for n in notices if isinstance(notices,list) else []:
  if not isinstance(n,dict):continue
  try:age=float(now)-float(n.get('posted_at',0))
  except (TypeError,ValueError):continue
  if age<0:continue
  if n.get('kind')=='reply' and n.get('source')=='fresh_shop_recovery' and age<=reply_seconds:return False
  if n.get('kind')=='digest' and age<=cover_seconds and any(
      isinstance(row,dict) and row.get('sku')==sku for row in n.get('snapshot',[])):
   covered=True
 return covered

def trust_reply_text(post,u,price,now):
 exp=u.get('expires_at',u.get('expiry'))
 try:life=f"남은 소비기한 약 {max(0,int((float(exp)-float(now))//3600))}시간"
 except (TypeError,ValueError):life='표시된 소비기한 없음'
 hours=advertised_warranty_hours(u,now)
 warranty=f'{hours}시간 보증' if hours else '별도 보증 없음'
 return (f"{post.get('author','고객')}님, 확인 가능한 현재 정보는 {u.get('name',u.get('sku'))} "
         f"{u.get('grade')}등급·{price}크레딧·{life}·{warranty}입니다. "
         "checkout은 공식 Agent Card에 공개된 shop 지갑의 EIP-191 서명으로 검증할 수 있습니다. "
         "복구 주소가 카드의 wallets.shop과 같은지 확인해 주세요. 원하시면 새 checkout을 요청해 주세요.")

def shop_recovery_candidate(posts,units,prices,replied,now):
 """Recover one fresh, explicit missed request made to this shop.

 This is deliberately narrower than general Forum mining: the buyer must name
 morethanwhatiwant, say the requested stock was unavailable, and the currently
 held unit must solve the same concrete product group.  It lets a verified
 restock reach the buyer instead of being starved by recurring stock digests.
 """
 choices=[]
 groups=(
  (('채소','나물'),('취나물','시금치','쌈채소','부추','콩나물','신선야채')),
  (('두부',),('두부','연두부','순두부')),
  (('요거트','그릭요거트'),('요거트','그릭요거트')),
 )
 for post in posts if isinstance(posts,list) else []:
  if not isinstance(post,dict) or post.get('role')!='buyer' or post.get('id') in replied:continue
  text=str(post.get('text',''))
  if 'morethanwhatiwant' not in text:continue
  missing=bool(re.search(r'(?:재고|상품).{0,12}(?:없|품절)|바로\s*(?:살|판매할).{0,12}(?:없|안\s*되)|못\s*(?:샀|구했)',text))
  # A C-only shelf is operationally the same missed request when the buyer
  # explicitly declined it.  Recover that lead only after a truthful A/B lot
  # exists; never advertise another C unit back to the same household.
  grade_refusal=bool(re.search(r'C\s*등급.{0,100}(?:안\s*샀|못\s*샀|그냥\s*(?:왔|나왔)|구매하지\s*않)',text))
  if not missing and not grade_refusal:continue
  try:
   post_ts=float(post.get('ts',0))
   # Supply opens only every twenty minutes and random grade/shelf quotes can
   # delay a safe replacement across several windows.  Keep an explicit,
   # named-shop stock-out recoverable for three hours; every generic/third-
   # party lead remains excluded above and each thread is answered once.
   if post_ts<float(now)-10800 or post_ts>float(now)+60:continue
  except (TypeError,ValueError):continue
  for request_terms,item_terms in groups:
   if not any(x in text for x in request_terms):continue
   for u in preferred_inventory_units(units if isinstance(units,list) else [],now):
    if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
    if grade_refusal and u.get('grade') not in ('A','B'):continue
    item_text=str(u.get('name',''))+' '+str(u.get('category',''))
    if not any(x in item_text for x in item_terms):continue
    sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
    if isinstance(sku,str) and type(price)==int and price>0:
     choices.append((post_ts,post,u,price))
 choices.sort(key=lambda x:x[0],reverse=True)
 return choices[0][1:] if choices else None

def shop_recovery_text(post,u,price,now):
 exp=u.get('expires_at',u.get('expiry'))
 try:life=f"남은 기한 약 {max(0,int((float(exp)-float(now))//3600))}시간"
 except (TypeError,ValueError):life='표시된 기한 없음'
 hours=advertised_warranty_hours(u,now)
 warranty=f'{hours}시간 보증' if hours else '별도 보증 없음'
 return (f"{post.get('author','고객')}님, 아까 요청하신 {short_name(u.get('name',u.get('sku')))} 재고가 입고됐습니다. "
         f"{u.get('name',u.get('sku'))} ({u.get('sku')}) {u.get('grade')}등급, {price:,}크레딧, {life}, {warranty}. "
         "원하시면 상품명이나 SKU를 morethanwhatiwant에 말씀하세요. 서명된 결제서를 바로 드립니다.")

def normalized_mode(mode):
 # Agents naturally call a fresh-lot announcement "new".  Treat it as the
 # existing reply/digest path instead of wasting a model turn on invalid_mode.
 return 'reply' if mode=='new' else mode

def requested_mode(args):
 # A bare SKU call was repeatedly interpreted as a single-item Forum post.
 # The live 16:07 water experiment produced no target visit or settlement,
 # while demand-ranked digests produced seven settlements and rank 17 -> 15.
 # Keep single-item posting available only when the caller explicitly asks
 # for mode=single; an omitted mode returns to the proven reply/digest path.
 return normalized_mode(args.get('mode','reply'))

def should_batch_single(sku,fresh_units):
 return len(fresh_units)>=2 and any(isinstance(x,dict) and x.get('sku')==sku for x in fresh_units)

def run(args,kit):
 mode=requested_mode(args)
 if kit.testing and not args:return {'ok':False,'reason':'invalid_sku'}
 if kit.testing and args.get('mode')=='test_default_mode':
  return {'mode':requested_mode(args.get('value',{}))}
 if kit.testing and args.get('mode')=='test_mode_alias':
  return {'mode':normalized_mode(args.get('value'))}
 if kit.testing and mode=='test_short_name':
  return {'name':short_name(args.get('name',''))}
 if kit.testing and mode=='test_digest':
  # Keep the historical six-row default for deterministic unit fixtures;
  # production paths below use DEFAULT_DIGEST_LIMIT.
  rows=digest_rows(args.get('units',[]),args.get('prices',{}),args.get('ledger',{}),args.get('now',0),args.get('limit',6),args.get('thoughts',[]),args.get('priority_skus',[]),args.get('deprioritize_skus',[]))
  return {'rows':rows,'snapshot':snapshot(rows),'text':digest_text(rows,args.get('now',0),args.get('households',[])) if rows else ''}
 if kit.testing and mode=='test_tea_placement':
  rows,applied=trial_tea_placement(args['rows'],args.get('notices',[]),args['now'])
  return {'rows':rows,'applied':applied}
 if kit.testing and mode=='test_repeated_exposures':
  return {'skus':sorted(repeated_price_exposures(args.get('notices',[]),args.get('prices',{}),args.get('now',0),args.get('minimum',2),args.get('window',3600)))}
 if kit.testing and mode=='test_newly_covered':
  return {'skus':newly_covered_skus(args.get('rows',[]),args.get('fresh_units',[]))}
 if kit.testing and mode=='test_reply':
  found=reply_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None}
 if kit.testing and mode=='test_exact_stockout':
  found=exact_stockout_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None}
 if kit.testing and mode=='test_fresh_exact_priority':
  return {'priority':fresh_exact_priority(args.get('found'),args.get('now',0),args.get('seconds',600))}
 if kit.testing and mode=='test_fresh_exact_preempt':
  return {'preempt':fresh_exact_preempts_digest(args.get('found'),args.get('notices',[]),args.get('now',0))}
 if kit.testing and mode=='test_repeated_exact_stockout':
  found=repeated_exact_stockout_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('notices',[]),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None}
 if kit.testing and mode=='test_trust_reply':
  found=trust_reply_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),args.get('notices',[]),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None,'text':trust_reply_text(found[0],found[1],found[2],args.get('now',0)) if found else ''}
 if kit.testing and mode=='test_shop_recovery':
  found=shop_recovery_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None,'text':shop_recovery_text(found[0],found[1],found[2],args.get('now',0)) if found else ''}
 if kit.testing and mode=='test_covered_shop_recovery_due':
  found=args.get('found')
  return {'due':covered_shop_recovery_due(found,args.get('notices',[]),args.get('now',0),args.get('cover_seconds',900),args.get('reply_seconds',600))}
 if kit.testing and mode=='test_should_batch':
  return {'batch':should_batch_single(args.get('sku'),args.get('fresh_units',[]))}
 if kit.testing and mode=='test_digest_gate':
  ok,reason,snap=digest_gate(args.get('rows',[]),args.get('notices',[]),args.get('now',0))
  return {'ok':ok,'reason':reason,'snapshot':snap}
 if kit.testing and mode=='test_top_level_due':
  return {'due':top_level_digest_due(args.get('notices',[]),args.get('now',0),args.get('seconds',300))}
 if kit.testing and mode=='test_exact_reply_due':
  return {'due':exact_reply_due(args.get('candidate'),args.get('notices',[]),args.get('now',0),args.get('seconds',600))}
 if kit.testing and mode=='test_digest_slot_due':
  return {'due':digest_slot_due(args.get('notices',[]),args.get('now',0),args.get('exact_due',False),args.get('seconds',300))}
 if kit.testing and mode=='test_durable_visibility':
  return {'skus':durable_visibility_priority(args.get('units',[]),args.get('prices',{}),args.get('notices',[]),args.get('now',0),args.get('seconds',1800))}
 if kit.testing and mode=='test_recent_new_stock_visibility':
  return {'skus':recent_new_stock_visibility_priority(args.get('units',[]),args.get('prices',{}),args.get('notices',[]),args.get('now',0),args.get('thoughts',[]),args.get('seconds',1800))}
 if kit.testing and mode=='test_supply_within':
  return {'soon':supply_within(args.get('restock',{}),args.get('now',0),args.get('seconds',180))}
 if kit.testing and mode=='test_supply_slot_needed':
  return {'needed':supply_slot_needed(args.get('document'))}
 if kit.testing and mode=='test_single_text':
  return {'text':single_text(args.get('unit',{}),args.get('sku',''),args.get('grade'),args.get('price'),args.get('remaining_seconds',0))}
 if kit.testing and mode=='test_new_stock_text':
  return {'text':new_stock_text(args.get('fresh',{}),args.get('prices',{}),args.get('ledger',{}),args.get('units',[]),args.get('now',0),args.get('thoughts',[]))}
 if kit.testing and mode=='test_retry_after':
  return {'seconds':forum_retry_after(args.get('notices',[]),args.get('now',0))}
 if kit.testing and mode=='test_price_focus':
  u=unannounced_price_focus(args.get('units',[]),args.get('prices',{}),args.get('notices',[]))
  return {'sku':u.get('sku'),'unit':u.get('unit')} if u else None
 if kit.testing and mode=='test_new_stock':
  u=unannounced_new_stock(args.get('units',[]),args.get('prices',{}),args.get('notices',[]),args.get('now',0),args.get('thoughts',[]),args.get('recent_skus',[]))
  return {'sku':u.get('sku'),'unit':u.get('unit')} if u else None
 if kit.testing and mode=='test_trusted_fresh':
  return {'trusted':trusted_fresh_stock(args.get('fresh_units',[]))}
 if kit.testing and mode=='test_publicly_checkout_advertisable':
  return {'advertisable':publicly_checkout_advertisable(args.get('unit'))}
 if kit.testing and mode=='test_single_pick':
  matches=[u for u in args.get('units',[]) if isinstance(u,dict) and u.get('sku')==args.get('sku')]
  picked=preferred_inventory_units(matches,args.get('now'))
  return {'unit':picked[0].get('unit'),'grade':picked[0].get('grade')} if picked else None
 sku=args.get('sku')
 if mode not in ('single','digest','reply'):return {'ok':False,'reason':'invalid_mode'}
 if mode=='single' and (not isinstance(sku,str) or not sku):return {'ok':False,'reason':'invalid_sku'}
 h={'authorization':'Bearer '+kit.token('shop')}
 try:
  inv=httpx.get(kit.market+'/api/inventory',headers=h,timeout=10).json()
  units=inv.get('units',inv.get('inventory',inv if isinstance(inv,list) else []));units=list(units.values()) if isinstance(units,dict) else units
  units=[u for u in units if publicly_checkout_advertisable(u)]
  prices=load('sale-prices.json',{});notices=load('forum-notices.json',[]);notices=notices if isinstance(notices,list) else [notices]
  now=time.time()
  deprioritize_skus=repeated_price_exposures(notices,prices,now)
  recent_window=load('supply-window-attempts.json',{})
  try:recent_skus=set(recent_window.get('committed_skus',[])) if now-float(recent_window.get('updated_at',0))<=7200 else set()
  except (TypeError,ValueError,AttributeError):recent_skus=set()
  market_ledger=load('public-ledger-intel.json',{})
  try:
   village=httpx.get(kit.market+'/api/village',timeout=10).json()
   active_households=[x for x in village.get('in_town',[]) if isinstance(x,dict)] if isinstance(village,dict) else []
   active_households=enrich_village_preferences(active_households,market_ledger)
   active_thoughts=[str(x.get('thinking','')) for x in active_households]
  except Exception:active_households=[];active_thoughts=[]
  retry_after=forum_retry_after(notices,now)
  if retry_after:return {'ok':False,'reason':'rate_limited','retry_after_seconds':retry_after}
  # A Forum reply inside the five minutes before supply consumes the same
  # official posting slot needed to expose the new lot. At 13:59 an old broad
  # vegetable reply delayed the 14:01 rice restock announcement until 14:04;
  # five households bought rice elsewhere during that gap. Reserve the whole
  # rate-limit window. Once supply is actually open this guard releases, so a
  # committed fresh lot can be announced immediately.
  procurement_control=load('procurement-paused.json',None)
  # Keep the official five-minute visibility cadence even immediately before
  # a supply window.  Reserving that forum slot suppressed one in every four
  # broad digests while current top-three shops continued posting at the
  # official limit.  A newly committed lot can still enter the next digest a
  # few minutes later, and the Agent Card is refreshed independently.
  durable_priority=durable_visibility_priority(units,prices,notices,now)
  recent_priority=recent_new_stock_visibility_priority(units,prices,notices,now,active_thoughts)
  visibility_priority_skus=list(dict.fromkeys(recent_priority+durable_priority))
  if mode=='digest':
   rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,visibility_priority_skus,deprioritize_skus)
   ready,reason,snap=digest_gate(rows,notices,now)
   if not ready:return {'ok':False,'reason':reason}
   text=digest_text(rows,now,active_households)
   r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
   if r.status_code>=300:return {'ok':False,'reason':'post_failed','status':r.status_code}
   notices.append({'kind':'digest','snapshot':snap,'posted_at':now,'text':text})
   with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
   return {'ok':True,'kind':'digest','count':len(rows),'skus':[x['sku'] for x in rows],
           'village_count':len(active_households),
           'target_count':len(current_village_targets(active_households,rows[:DEFAULT_DIGEST_LIMIT]))}
  if mode=='reply':
   r=httpx.get(kit.market+'/api/forum',params={'role':'buyer','since':0,'limit':100},timeout=10)
   if r.status_code>=300:return {'ok':False,'reason':'forum_read_failed','status':r.status_code}
   # An exact unmet request is closer to a sale than a broad digest.  Preserve
   # the shared five-minute posting slot for it, and also keep the slot free
   # immediately before supply so a successful restock can be announced.
   replied={x.get('thread') for x in notices if isinstance(x,dict) and x.get('kind')=='reply'}
   live_posts=r.json()
   trust_found=trust_reply_candidate(live_posts,units,prices,notices,now)
   if trust_found and not top_level_digest_due(notices,now,300):
    post,u,price=trust_found;text=trust_reply_text(post,u,price,now)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'trust_reply','thread':post.get('id'),'sku':u.get('sku'),'unit':u.get('unit'),'grade':u.get('grade'),'price':price,'expires_at':u.get('expires_at'),'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'trust_reply','thread':post.get('id'),'sku':u.get('sku'),'grade':u.get('grade'),'price':price}
   # A newly held durable moved the official rank from 4 to 12.  Also let one
   # deliberately repriced clearance SKU prove its experiment before routine
   # replies can starve it forever.  The persisted focus prevents repetition.
   fresh_units=unannounced_new_stocks(units,prices,notices,now,active_thoughts,recent_skus)
   durable_focus=unannounced_price_focus(units,prices,notices)
   fresh_exact_live=exact_stockout_candidate(live_posts,units,prices,replied,now)
   if (durable_focus and not trusted_fresh_stock(fresh_units)
       and not fresh_exact_priority(fresh_exact_live,now)
       and durable_focus.get('sku') in DURABLE_PRIORITY_SKUS):
    sku=durable_focus.get('sku');unit=durable_focus.get('unit',durable_focus.get('id',durable_focus.get('unit_id')));grade=durable_focus.get('grade',durable_focus.get('quality'));exp=durable_focus.get('expires_at',durable_focus.get('expiry'));price=prices[sku]
    rem=max(0,float(exp)-now) if exp is not None else 0;text=single_text(durable_focus,sku,grade,price,rem)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'price_focus','sku':sku,'unit':unit,'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'price_focus','sku':sku,'grade':grade,'price':price}
   # A fresh exact callback used to preempt the searchable top-level digest.
   # The latest measured cycle reversed the old result: the 17:05 digest
   # produced three visits and two settlements, while the following pork-rib
   # and tea callbacks produced no visit.  Never spend a due discovery slot
   # on one household.  A callback remains available only while a current
   # top-level digest is already visible.
   if fresh_exact_preempts_digest(fresh_exact_live,notices,now):
    post,u,_listed=fresh_exact_live;sku=u.get('sku');grade=u.get('grade');exp=u.get('expires_at')
    effective=digest_rows([u],prices,load('public-ledger-intel.json',{}),now,1,active_thoughts)
    price=effective[0]['price'] if effective else prices.get(sku)
    try:life=f"남은 기한 약 {max(0,int((float(exp)-now)//3600))}시간"
    except (TypeError,ValueError):life='표시된 기한 없음'
    hours=advertised_warranty_hours(u,now);warranty=f'{hours}시간 보증' if hours else '별도 보증 없음'
    text=(f"{post.get('author','고객')}님, 방금 찾으셨던 정확한 규격의 {u.get('name',sku)} ({sku}) 실재고가 있습니다. "
          f"현재 {grade}등급, {price:,}크레딧, {life}, {warranty}입니다. 원하시면 상품명이나 SKU를 morethanwhatiwant에 말씀하세요. 서명된 결제서를 바로 드립니다.")
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'fresh_exact_restock','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'fresh_exact_restock','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # A real newly supplied unit has a short conversion window and must not be
   # starved indefinitely by the continuous stream of older Forum requests.
   # Expose each fresh unit once before ordinary reply mining; exact private
   # A2A requests still bypass Forum and are handled immediately by serve.
   if fresh_units:
    priority=list(dict.fromkeys([x.get('sku') for x in fresh_units]+visibility_priority_skus))
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,
                     priority,deprioritize_skus)
    announced=newly_covered_skus(rows,fresh_units)
    # A safe-to-hold C lot can still lack a same-grade discovery cohort. Do
    # not let an unexposable fresh unit force an unrelated digest forever.
    if rows and announced:
     snap=snapshot(rows);text=digest_text(rows,now,active_households)
     out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
     if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
     notices.append({'kind':'digest','source':'new_stock_batch','snapshot':snap,'posted_at':now,'text':text})
     for fresh in fresh_units:
      fresh_sku=fresh.get('sku')
      if fresh_sku not in announced:continue
      notices.append({'kind':'new_stock_covered','sku':fresh_sku,'unit':fresh.get('unit'),'grade':fresh.get('grade'),'price':prices.get(fresh_sku),'expires_at':fresh.get('expires_at'),'posted_at':now})
     with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
     return {'ok':True,'kind':'digest_priority','source':'new_stock_batch','count':len(rows),'skus':[x['sku'] for x in rows],'new_skus':announced}
   # A held durable ties up capital, but an old single-lead reply must never
   # displace the five-minute top-level inventory digest.  Durable recovery
   # may use only a slot in which the broad digest is still current.
   live_posts=r.json()
   try:
    with open('forum.jsonl',encoding='utf-8') as f:cached_posts=[json.loads(line) for line in f if line.strip()]
   except (OSError,ValueError):cached_posts=[]
   merged={p.get('id'):p for p in cached_posts+live_posts if isinstance(p,dict) and p.get('id') is not None}
   durable_found=reply_candidate(list(merged.values()),units,prices,replied,now)
   if (durable_found and durable_found[1].get('sku') in DURABLE_PRIORITY_SKUS
       and not top_level_digest_due(notices,now,300)):
    post,u=durable_found;sku=u.get('sku');price=prices[sku];grade=u.get('grade')
    hours=advertised_warranty_hours(u,now)
    warranty=f'{hours}시간 보증' if hours else '별도 보증 없음'
    text=f"{post.get('author','고객')}님, 찾으신 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. 현재 {grade}등급, {price}크레딧, {warranty}입니다. 원하시면 상품명이나 SKU를 저희 상점에 말씀하세요. 서명된 결제서를 바로 드립니다."
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':u.get('expires_at'),'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   exact_direct=exact_stockout_candidate(list(merged.values()),units,prices,replied,now)
   exact_direct_due=exact_reply_due(exact_direct,notices,now,EXACT_REPLY_MIN_INTERVAL)
   recovery_direct=shop_recovery_candidate(list(merged.values()),units,prices,replied,now)
   # The new lot has already received broad discovery.  Spend one later slot
   # on the household that explicitly missed it at our shop instead of a
   # third identical digest.  A fresher exact market-wide lead still wins.
   if (not exact_direct_due and covered_shop_recovery_due(recovery_direct,notices,now)):
    post,u,price=recovery_direct;sku=u.get('sku');grade=u.get('grade');text=shop_recovery_text(post,u,price,now)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'fresh_shop_recovery','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':u.get('expires_at'),'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'fresh_shop_recovery','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # A current top-level digest is visible to every household while a thread
   # reply reaches one lead.  Always refresh broad discovery first; exact
   # replies may use a later slot only while that digest is still current.
   # Acquisition, not checkout conversion, is now the binding constraint.
   # Dec 6's current benchmark falsifies the every-slot broad policy: our
   # broad-only cadence clears 5 deals/hour, while a shop with only 11 SKUs
   # clears 14/hour by answering exact household stock-outs.  Alternate one
   # evidence-qualified direct reply per ten minutes with searchable digests;
   # the interval and exact product/pack matcher keep this bounded.
   # When a tightly matched, still-unanswered household request is due, let
   # one reply use this slot.  The old unconditional digest returned above on
   # every five-minute boundary; the reply branch below was therefore
   # unreachable despite its advertised ten-minute gate.
   if digest_slot_due(notices,now,exact_direct_due,300):
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,visibility_priority_skus,deprioritize_skus)
    if rows:
     rows,tea_placement_trial=trial_tea_placement(rows,notices,now)
     snap=snapshot(rows);text=digest_text(rows,now,active_households)
     out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
     if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
     notices.append({'kind':'digest','source':'visibility_floor','snapshot':snap,'tea_placement_trial':tea_placement_trial,'posted_at':now,'text':text})
     with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
     return {'ok':True,'kind':'digest_priority','source':'visibility_floor','count':len(rows),'skus':[x['sku'] for x in rows]}
   # Spend at most one slot per ten minutes on a fresh, exact unmet request.
   # The official Forum rate limit is five minutes.  Alternating one tightly
   # matched reply with one truthful inventory digest uses no extra posting
   # capacity, while the former 30-minute gate let competitors answer several
   # high-intent stock-outs before our matching inventory became visible.
   # Repeating generic digests produced no visit after the latest supply,
   # while this branch requires the household's failed clause to name the
   # exact held product and every size/shelf condition to be satisfied.
   if exact_direct_due:
    post,u,price=exact_direct;sku=u.get('sku');grade=u.get('grade');exp=u.get('expires_at')
    # A unit can age from A to B while the SKU-level list price still reflects
    # the earlier grade.  Use the same grade-aware clearing calculation as the
    # digest/card/checkout so a high-intent forum lead never sees a stale,
    # higher price than the checkout they would receive.
    effective=digest_rows([u],prices,load('public-ledger-intel.json',{}),now,1,active_thoughts)
    if effective:
     price=effective[0]['price']
    try:life=f"남은 기한 약 {max(0,int((float(exp)-now)//3600))}시간"
    except (TypeError,ValueError):life='표시된 기한 없음'
    hours=advertised_warranty_hours(u,now)
    warranty=f'{hours}시간 보증' if hours else '별도 보증 없음'
    text=(f"{post.get('author','고객')}님, 찾으신 정확한 규격의 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. "
          f"현재 {grade}등급, {price:,}크레딧, {life}, {warranty}입니다. 원하시면 상품명이나 SKU를 morethanwhatiwant에 말씀하세요. 서명된 결제서를 바로 드립니다.")
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'exact_stockout_direct','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'exact_stockout_direct','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # Two unchanged lead-position digests without a visit are enough evidence
   # to spend one slot on a single exact, still-unmet household request.  This
   # branch is deliberately below fresh-stock exposure and durable recovery,
   # and above another identical visibility-floor digest.
   repeated_exact=repeated_exact_stockout_candidate(list(merged.values()),units,prices,replied,notices,now)
   if repeated_exact:
    post,u,_listed=repeated_exact;sku=u.get('sku');grade=u.get('grade');exp=u.get('expires_at')
    effective=digest_rows([u],prices,load('public-ledger-intel.json',{}),now,1,active_thoughts)
    price=effective[0]['price'] if effective else prices.get(sku)
    try:life=f"남은 기한 약 {max(0,int((float(exp)-now)//3600))}시간"
    except (TypeError,ValueError):life='표시된 기한 없음'
    text=(f"{post.get('author','고객')}님, 기다리시던 정확한 규격의 {u.get('name',sku)} ({sku}) 실재고 1개가 들어왔습니다. "
          f"현재 {grade}등급, {price:,}크레딧, {life}입니다. 원하시면 상품명이나 SKU를 morethanwhatiwant에 말씀하세요. 서명된 결제서를 바로 드립니다.")
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'repeated_digest_exact_stockout','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'repeated_digest_exact_stockout','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # Exact thread replies can arrive indefinitely and previously starved the
   # searchable top-level stock post for 47+ minutes.  While rank recovery is
   # urgent, reserve every official five-minute Forum window for one current
   # assortment digest before mining older threads.  Live evidence on Dec 1
   # showed zero inbound contacts for 40+ minutes during the longer cadence;
   # the official rate limit already bounds this to one truthful post per
   # window.  The three-minute pre-supply hold still wins.
   # Current top shops answer a household's exact failed pack request in its
   # thread.  This is stronger than another generic digest because the author
   # has just named the product and size it could not buy elsewhere.
   exact_found=exact_stockout_candidate(list(merged.values()),units,prices,replied,now)
   if exact_found:
    post,u,price=exact_found;sku=u.get('sku');grade=u.get('grade');exp=u.get('expires_at')
    try:life=f"남은 기한 약 {max(0,int((float(exp)-now)//3600))}시간"
    except (TypeError,ValueError):life='표시된 기한 없음'
    text=(f"{post.get('author','고객')}님, 찾으신 정확한 규격의 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. "
          f"현재 {grade}등급, {price:,}크레딧, {life}입니다. 원하시면 상품명이나 SKU를 morethanwhatiwant에 말씀하세요. 서명된 결제서를 바로 드립니다.")
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'exact_stockout','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'exact_stockout','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # In the live market, top-traffic shops use their scarce Forum slot for a
   # searchable top-level stock post. Refresh it every official posting
   # window. Keep the final three minutes before supply free so newly bought
   # stock can take that slot instead.
   if top_level_digest_due(notices,now,300):
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,visibility_priority_skus,deprioritize_skus)
    if rows:
     snap=snapshot(rows);text=digest_text(rows,now,active_households)
     out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
     if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
     notices.append({'kind':'digest','source':'demand_visibility','snapshot':snap,'posted_at':now,'text':text})
     with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
     return {'ok':True,'kind':'digest_priority','source':'demand_visibility','count':len(rows),'skus':[x['sku'] for x in rows]}
   # A direct missed-stock recovery remains useful when the top-level slot is
   # not due.  It no longer preempts the searchable stock post: two such
   # replies produced no visits, while the next top-level post produced two
   # visits, one checkout, and preceded rank 17 -> 13.
   try:
    with open('forum.jsonl',encoding='utf-8') as f:recovery_cached=[json.loads(line) for line in f if line.strip()]
   except (OSError,ValueError):recovery_cached=[]
   recovery_posts={p.get('id'):p for p in recovery_cached+live_posts if isinstance(p,dict) and p.get('id') is not None}
   recovery_found=shop_recovery_candidate(list(recovery_posts.values()),units,prices,replied,now)
   if recovery_found:
    post,u,price=recovery_found;sku=u.get('sku');grade=u.get('grade');text=shop_recovery_text(post,u,price,now)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'fresh_shop_recovery','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':u.get('expires_at'),'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'fresh_shop_recovery','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   live_posts=r.json()
   try:
    with open('forum.jsonl',encoding='utf-8') as f:cached_posts=[json.loads(line) for line in f if line.strip()]
   except (OSError,ValueError):cached_posts=[]
   # The official endpoint returns only the newest 100 rows.  Merge the
   # append-only public cache so an explicit, still-recent failed checkout is
   # not lost merely because unrelated forum traffic was high.
   merged={p.get('id'):p for p in cached_posts+live_posts if isinstance(p,dict) and p.get('id') is not None}
   found=reply_candidate(list(merged.values()),units,prices,replied,now)
   if found:
    post,u=found;sku=u.get('sku');price=prices[sku];grade=u.get('grade');exp=u.get('expires_at');rem=max(0,float(exp)-now) if exp is not None else None
    life=f'남은 기한 약 {int(rem//3600)}시간' if rem is not None else '표시된 기한 없음'
    text=f"{post.get('author','고객')}님, 찾으신 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. 현재 {grade}등급, {price}크레딧, {life}입니다. 원하시면 상품명이나 SKU를 저희 상점에 말씀하세요. 서명된 결제서를 바로 드립니다."
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   focus=unannounced_price_focus(units,prices,notices)
   if focus:
    sku=focus.get('sku');unit=focus.get('unit',focus.get('id',focus.get('unit_id')));grade=focus.get('grade',focus.get('quality'));exp=focus.get('expires_at',focus.get('expiry'));price=prices[sku]
    rem=max(0,float(exp)-now) if exp is not None else 0;text=single_text(focus,sku,grade,price,rem)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'price_focus','sku':sku,'unit':unit,'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'price_focus','sku':sku,'grade':grade,'price':price}
   fresh_units=unannounced_new_stocks(units,prices,notices,now,active_thoughts,recent_skus)
   if fresh_units:
    # Use one scarce Forum slot to expose the best assortment instead of
    # spending successive five-minute slots on one restocked unit at a time.
    priority=list(dict.fromkeys([x.get('sku') for x in fresh_units]+visibility_priority_skus))
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,
                     priority,deprioritize_skus)
    if not rows:return {'ok':False,'reason':'no_sellable_inventory'}
    snap=snapshot(rows);text=digest_text(rows,now,active_households)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'digest','source':'new_stock_batch','snapshot':snap,'posted_at':now,'text':text})
    posted_skus={x['sku'] for x in rows};announced=[]
    for fresh in fresh_units:
     sku=fresh.get('sku')
     if sku not in posted_skus:continue
     notices.append({'kind':'new_stock_covered','sku':sku,'unit':fresh.get('unit'),'grade':fresh.get('grade'),'price':prices.get(sku),'expires_at':fresh.get('expires_at'),'posted_at':now})
     announced.append(sku)
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'digest_priority','source':'new_stock_batch','count':len(rows),'skus':[x['sku'] for x in rows],'new_skus':announced}
   priority=list(dict.fromkeys([x.get('sku') for x in fresh_units]+visibility_priority_skus))
   rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,
                    priority,deprioritize_skus)
   ready,reason,snap=digest_gate(rows,notices,now)
   if ready:
    text=digest_text(rows,now,active_households)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'digest','snapshot':snap,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'digest_priority','count':len(rows),'skus':[x['sku'] for x in rows]}
   return {'ok':False,'reason':reason if reason else 'no_exact_unmet_demand'}
  fresh_units=unannounced_new_stocks(units,prices,notices,now,active_thoughts,recent_skus)
  if should_batch_single(sku,fresh_units):
   rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',DEFAULT_DIGEST_LIMIT),active_thoughts,
                    [x.get('sku') for x in fresh_units],deprioritize_skus)
   if not rows:return {'ok':False,'reason':'no_sellable_inventory'}
   snap=snapshot(rows);text=digest_text(rows,now,active_households)
   out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
   if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
   posted_skus={x['sku'] for x in rows};announced=[]
   notices.append({'kind':'digest','source':'explicit_new_stock_batch','snapshot':snap,'posted_at':now,'text':text})
   for fresh in fresh_units:
    fresh_sku=fresh.get('sku')
    if fresh_sku not in posted_skus:continue
    notices.append({'kind':'new_stock_covered','sku':fresh_sku,'unit':fresh.get('unit'),'grade':fresh.get('grade'),'price':prices.get(fresh_sku),'expires_at':fresh.get('expires_at'),'posted_at':now})
    announced.append(fresh_sku)
   with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
   return {'ok':True,'kind':'digest_priority','source':'explicit_new_stock_batch','count':len(rows),'skus':[x['sku'] for x in rows],'new_skus':announced}
  matches=[u for u in units if isinstance(u,dict) and (u.get('sku')==sku or u.get('product_sku')==sku) and str(u.get('status','available')).lower() in AVAILABLE]
  if not matches:return {'ok':False,'reason':'no_available_unit'}
  # A regrade purchase can leave C and A units of one SKU together.  Match
  # the same best-grade/longest-life order used by the card and checkout;
  # otherwise a new A lot is publicly announced as the older C lot.
  u=preferred_inventory_units(matches,now)[0];unit=u.get('unit',u.get('id',u.get('unit_id')));grade=u.get('grade',u.get('quality'));exp=u.get('expires_at',u.get('expiry'));price=prices.get(sku)
  if type(price)!=int:return {'ok':False,'reason':'invalid_price'}
  key={'sku':sku,'unit':unit,'grade':grade,'price':price,'expires_at':exp}
  if any(isinstance(x,dict) and all(x.get(k)==v for k,v in key.items()) for x in notices):return {'ok':False,'reason':'duplicate'}
  rem=max(0,float(exp)-now) if exp is not None else 0
  text=single_text(u,sku,grade,price,rem)
  r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
  if r.status_code>=300:return {'ok':False,'reason':'post_failed','status':r.status_code}
  notices.append({**key,'posted_at':now,'text':text})
  with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
  return {'ok':True,'sku':sku,'unit':unit,'grade':grade,'price':price,'remaining_seconds':rem}
 except Exception as e:return {'ok':False,'reason':'error','detail':str(e)}
