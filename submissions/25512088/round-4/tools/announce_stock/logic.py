import json,time,httpx,re,math

AVAILABLE=('available','in_stock','ready')
DURABLE_PRIORITY_SKUS={'G4e4eabdb'}
ONE_TIME_PRICE_FOCUS_SKUS=('G4e4eabdb','Gab7c8b3d','G02f9f99c','Gee21123c')

def load(path,default):
 try:
  with open(path,encoding='utf-8') as f:return json.load(f)
 except (OSError,ValueError):return default

def active_need_count(unit,thoughts):
 text=str(unit.get('name',''))+' '+str(unit.get('category',''))
 durable_fridge=any(x in text for x in ('냉장고','냉동고'))
 groups=[]
 mapping=(
  (('계란',),('계란','달걀')), (('두부',),('두부','순두부','연두부')),
  (('요거트',),('요거트','유제품')), (('우유','두유'),('우유','두유')),
  (('취나물','시금치','쌈채소','부추','콩나물','신선야채'),('채소','나물','반찬','샐러드')),
  (('쌀','현미','백미'),('쌀','밥','곡물')), (('고등어','가자미','생선','해산물'),('생선','고등어','가자미','해산물')),
  (('삼겹살','고기','육류'),('고기','삼겹살','돼지고기')), (('감귤','사과','과일'),('과일','감귤','사과')),
  (('김치',),('김치',)), (('생수',),('생수','물')), (('둥굴레차','차'),('차','둥굴레')),
  (('커피',),('커피','드립백','원두')), (('티슈','크리넥스','화장지'),('티슈','휴지','화장지')),
  (('과자','스낵'),('과자','간식','스낵')), (('스파게티','파스타'),('스파게티','파스타','면')),
  (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 for item_terms,need_terms in mapping:
  if any(x in text for x in item_terms):groups.extend(need_terms)
 if not groups:return 0
 negative=r'(?:필요\s*없|살\s*필요\s*없|사지\s*않|안\s*(?:사|살)|이미\s*(?:있|샀)|있으니\s*살\s*필요\s*없)'
 def positive(thought):
  clauses=[x for x in re.split(r'[,.!?\n]+|지만|는데',str(thought)) if x]
  if durable_fridge:
   # "요거트를 냉장고에 채운다" names the storage location, not demand for
   # an appliance.  A six-figure false positive displaced proven staples from
   # the scarce Forum slot, so require an explicit replacement/need signal.
   fridge_need=r'(?:냉장고|냉동고).{0,12}(?:고장|교체|바꿔|필요|사야|구매)|(?:고장|교체|바꿔|필요).{0,12}(?:냉장고|냉동고)'
   return any(re.search(fridge_need,clause) and not re.search(negative,clause) for clause in clauses)
  return any(any(term in clause for term in groups) and not re.search(negative,clause) for clause in clauses)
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

def digest_rows(units,prices,ledger,now,limit=6,thoughts=(),priority_skus=(),deprioritize_skus=()):
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 demand={}
 p25={}
 for x in hot:
  if not isinstance(x,dict):continue
  sku=x.get('sku');aggregate=(int(x.get('deals_1h',0)),int(x.get('deals_6h',0)),int(x.get('unique_buyers_6h',0)))
  demand[(sku,None)]=aggregate
  for grade,band in (x.get('grades') or {}).items():
   if grade in ('A','B','C') and isinstance(band,dict):
    demand[(sku,grade)]=(int(band.get('deals_1h',0)),int(band.get('deals_6h',0)),int(band.get('unique_buyers_6h',0)))
    if isinstance(band.get('price_p25'),(int,float)) and band.get('price_p25')>0:p25[(sku,grade)]=float(band['price_p25'])
 rows=[];seen=set()
 for u in preferred_inventory_units(units if isinstance(units,list) else [],now):
  if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
  sku=u.get('sku',u.get('product_sku'));price=prices.get(sku) if isinstance(prices,dict) else None
  if sku in seen or not isinstance(sku,str) or type(price)!=int or price<=0:continue
  grade=u.get('grade',u.get('quality'));unit=u.get('unit',u.get('id',u.get('unit_id')));exp=u.get('expires_at',u.get('expiry'))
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
  ratio=(price/band_price) if band_price else None
  cost=u.get('cost');net=price-price//100-210
  deprioritized=sku in set(deprioritize_skus or ())
  active=active_need_count(u,thoughts)
  # Two old lead exposures normally suppress the same price for an hour.  A
  # final-12-hour food lot with at least five current household needs is a
  # different cohort and will soon become a total loss, so allow one renewed
  # liquidation exposure without globally shortening the anti-spam window.
  urgent_visible=not deprioritized or active>=5
  urgent_expiry=bool(urgent_visible and hours is not None and 0<=hours<12 and isinstance(cost,(int,float)) and (
      net>=cost or (hours<2 and net>0) or
      (net>0 and ratio is not None and ratio<=1.05)))
  grade_demand=demand.get((sku,grade),demand.get((sku,None),(0,0,0)))
  # A freshly discounted C lot needs one visible conversion attempt before it
  # enters the final-12-hour liquidation lane.  Restrict this to positive-net,
  # same-grade p25-or-better stock with current public settlements.
  clearance=bool(not deprioritized and grade=='C' and hours is not None and 12<=hours<18 and net>0 and
                 ratio is not None and ratio<=1.0 and grade_demand[1]>0)
  rows.append({'sku':sku,'unit':unit,'name':name,'grade':grade,'price':price,'expires_at':exp,'hours':hours,'urgent_expiry':urgent_expiry,'clearance':clearance,'deprioritized':deprioritized,'warranty_hours':72 if sku in DURABLE_PRIORITY_SKUS and grade=='A' else 0,'demand':grade_demand,'active_needs':active,'market_p25':int(band_price) if band_price else None,'price_ratio':round(ratio,3) if ratio is not None else None})
  seen.add(sku)
 # The village is the audience for this post.  Its current stated need must
 # outrank a stale/absent public price band; otherwise an in-demand product
 # (for example milk) can lose the scarce Forum slot to quiet rice merely
 # because only the rice has enough ledger samples for a p25.
 adaptive_key=lambda x:(x['active_needs'],
                         1 if x['price_ratio'] is not None and x['price_ratio']<=1.05 else 0,
                         x['demand'][0],x['demand'][1],x['demand'][2],
                         -(x['price_ratio'] if x['price_ratio'] is not None else 999))
 ledger_key=lambda x:(x['demand'][0],x['demand'][1],x['demand'][2],
                       1 if x['price_ratio'] is not None and x['price_ratio']<=1.05 else 0,
                       -(x['price_ratio'] if x['price_ratio'] is not None else 999))
 routine_rows=[x for x in rows if x['sku'] not in DURABLE_PRIORITY_SKUS or
               x['active_needs']>0 or x['demand'][0]>0]
 cap=max(1,min(int(limit),6));chosen=[]
 # A new-stock batch must actually contain the lots it claims to announce.
 # Previously the ordinary demand ranking could consume all six slots, so the
 # post repeated older inventory and none of the new lots became visible.
 by_sku={x['sku']:x for x in rows}
 priority_set=set(priority_skus) if isinstance(priority_skus,(list,tuple)) else set()
 for sku in priority_skus if isinstance(priority_skus,(list,tuple)) else ():
  row=by_sku.get(sku)
  if row is not None and row not in chosen:chosen.append(row)
  if len(chosen)>=cap:break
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
 for x in sorted(routine_rows,key=ledger_key,reverse=True):
  if x not in chosen:chosen.append(x)
  if len(chosen)>=min(3,cap):break
 # Live conversion evidence: repeated digests with five C-grade rows produced
 # exact rice/egg visits but no settlement, while our A/B rows were usually
 # pushed out despite being priced at or below their same-grade p25.  Keep the
 # three public-ledger slots above, then reserve the other half for A/B stock.
 # This preserves the existing verified-demand diversity invariant while
 # preventing C inventory from occupying every visible slot.
 trusted_target=min(3,cap)
 for x in sorted((x for x in routine_rows if x['grade'] in ('A','B')),key=adaptive_key,reverse=True):
  if x not in chosen:chosen.append(x)
  if sum(1 for y in chosen if y['grade'] in ('A','B'))>=trusted_target or len(chosen)>=cap:break
 for x in sorted(routine_rows,key=adaptive_key,reverse=True):
  if x not in chosen:chosen.append(x)
  if len(chosen)>=cap:break
 chosen=chosen[:cap]
 chosen.sort(key=lambda x:(1 if x['urgent_expiry'] else 0,
                           1 if x['sku'] in priority_set else 0,
                           1 if x['clearance'] else 0,
                           0 if x['deprioritized'] else 1,
                           1 if x['grade'] in ('A','B') else 0)+adaptive_key(x),reverse=True)
 return chosen

def snapshot(rows):
 # Format is part of the snapshot so a materially improved first-160-character
 # advertisement can be published once without pretending inventory changed.
 return [{'format':5,'sku':x['sku'],'unit':x['unit'],'grade':x['grade'],'price':x['price'],'expires_at':x['expires_at']} for x in rows]

def repeated_price_exposures(notices,prices,now,minimum=2,window=3600):
 """SKUs already given enough lead-position chances at their current price."""
 counts={}
 for notice in notices if isinstance(notices,list) else []:
  if not isinstance(notice,dict) or notice.get('kind')!='digest':continue
  try:
   if float(notice.get('posted_at',0))<float(now)-window:continue
  except (TypeError,ValueError):continue
  snap=notice.get('snapshot',[])
  row=snap[0] if isinstance(snap,list) and snap else None
  if not isinstance(row,dict):continue
  sku=row.get('sku');price=row.get('price')
  if isinstance(sku,str) and isinstance(prices,dict) and prices.get(sku)==price:
   counts[sku]=counts.get(sku,0)+1
 return {sku for sku,count in counts.items() if count>=minimum}

def short_name(name):
 text=re.sub(r'\[[^]]+\]','',str(name)).strip()
 text=re.sub(r'\s+',' ',text)
 for label in ('총각김치','삼겹살','스파게티','그릭요거트','쌈채소','둥굴레차','통밀식빵','고구마스틱','연두부','감귤','현미','백미','생수','쌀'):
  if label in text:
   size=next(iter(sorted(measures(text),key=len)),None)
   return label+(size or '')
 return text[:10].rstrip()

def household_targets(rows,ledger,now,limit=4):
 # Use only public settled-sale evidence: recently active households that
 # repeatedly bought an exact SKU we have at no more than their public high.
 offered={x.get('sku'):x.get('price') for x in rows if isinstance(x,dict)}
 choices=[]
 for h in ledger.get('active_households',[]) if isinstance(ledger,dict) else []:
  if not isinstance(h,dict) or not isinstance(h.get('buyer'),str):continue
  try:recent=int(h.get('deals_6h',0))
  except (TypeError,ValueError):recent=0
  if recent<=0:continue
  matches=[]
  for p in h.get('preferred_skus',[]) if isinstance(h.get('preferred_skus'),list) else []:
   if not isinstance(p,dict) or p.get('sku') not in offered:continue
   price=offered[p['sku']];high=p.get('price_high')
   if not isinstance(price,(int,float)) or (isinstance(high,(int,float)) and price>high):continue
   try:purchases=int(p.get('purchases',0))
   except (TypeError,ValueError):purchases=0
   if purchases>0:matches.append((purchases,p['sku']))
  if matches:
   purchases,sku=max(matches);choices.append((recent,purchases,h['buyer'],sku))
 choices.sort(reverse=True)
 return [{'buyer':buyer,'sku':sku} for _,_,buyer,sku in choices[:max(0,int(limit))]]

def digest_text(rows,now,ledger=None):
 stamp=time.strftime('%H:%M',time.localtime(now))
 def compact(x):
  suffix=''
  if x['hours'] is not None and x['hours']<=12:
   try:remaining=max(0,float(x.get('expires_at'))-float(now))
   except (TypeError,ValueError):remaining=None
   suffix=f"·{max(1,int(remaining//60))}m" if remaining is not None and remaining<3600 else f"·{x['hours']}h"
  if x.get('warranty_hours'):suffix+=f"·{x['warranty_hours']}h보증"
  return f"{short_name(x['name'])} {x['grade']} {x['price']:,}{suffix}"
 # Six truthful, demand-ranked rows fit comfortably while keeping the post
 # machine-readable.  State the currency and exact buy target: public evidence
 # from the current 10--15 deals/hour shops shows those fields consistently,
 # while our bare numbers/name-less posts produced no visits.
 lead=' / '.join(compact(x) for x in rows[:6])
 targets=household_targets(rows,ledger or {},now)
 invitation=''
 if targets:
  invitation=' | '+'·'.join(x['buyer'] for x in targets)+'님: 최근 구매하신 동일 SKU 재고 있음'
 return (f'[morethanwhatiwant] 지금 재고·가격(크레딧) {stamp} | {lead}{invitation} | '
         '상품명/SKU로 요청하면 첫 답에 서명 checkout. '
         '결제는 buy에 가게 이름 morethanwhatiwant.')

def single_text(unit,sku,grade,price,rem):
 name=str(unit.get('name') or sku).replace('\n',' ').strip()
 if unit.get('kind')=='goods' or sku in DURABLE_PRIORITY_SKUS:
  warranty=' 72시간 보증,' if sku in DURABLE_PRIORITY_SKUS and grade=='A' else ''
  return f'즉시 결제 가능: {name} ({sku}) {grade}등급, {price:,}크레딧,{warranty} 유통기한 대상이 아닌 내구재입니다. 상품명이나 SKU로 private checkout을 요청해 주세요.'
 return f'즉시 결제 가능: {name} ({sku}) {grade}등급, {price:,}크레딧, 남은 기한 {int(rem//3600)}시간 {int((rem%3600)//60)}분입니다. 상품명이나 SKU로 private checkout을 요청해 주세요.'

def new_stock_text(fresh,prices,ledger,units,now,thoughts=()):
 sku=fresh.get('sku');price=prices[sku];grade=fresh.get('grade');exp=fresh.get('expires_at')
 try:hours=max(0,int((float(exp)-now)//3600))
 except (TypeError,ValueError):hours=None
 life=f'{hours}시간' if hours is not None else '기한표시없음'
 others=[x for x in digest_rows(units,prices,ledger,now,6,thoughts) if x.get('sku')!=sku][:5]
 warranty=' · 72시간 보증' if sku in DURABLE_PRIORITY_SKUS and grade=='A' else ''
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

def forum_retry_after(notices,now):
 recent=max((float(x.get('posted_at',0)) for x in notices if isinstance(x,dict)),default=0)
 return max(0,int(math.ceil(300-(float(now)-recent))))

def unannounced_price_focus(units,prices,notices):
 for sku in ONE_TIME_PRICE_FOCUS_SKUS:
  for u in units if isinstance(units,list) else []:
   if not isinstance(u,dict) or u.get('sku')!=sku or str(u.get('status','available')).lower() not in AVAILABLE:continue
   unit=u.get('unit',u.get('id',u.get('unit_id')));grade=u.get('grade',u.get('quality'));exp=u.get('expires_at',u.get('expiry'));price=prices.get(sku)
   if not isinstance(unit,str) or grade not in ('A','B','C') or type(price)!=int:continue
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
 return {re.sub(r'\s+','',x.lower()) for x in re.findall(r'\d+(?:\.\d+)?\s*(?:kg|g|ml|l)(?=$|[^A-Za-z])',str(text),re.I)}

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
 if product_variant_conflict(text,unit):return False
 overlap=words(unit.get('name','')) & words(text)
 strong={'커피','계란','달걀','냉장고','스파게티','요거트','고등어','김치','사과','생수','두부','연두부'}
 # One long product word (e.g. 그릭요거트 or 스파게티) is more specific than
 # two generic words.  A small set of unambiguous commodity names is itself
 # a valid category match: a household asking for "커피" can evaluate an exact
 # coffee SKU without already knowing the brand name.
 return bool(sku and sku in text) or len(overlap)>=2 or bool(overlap & strong) or any(len(x)>=3 for x in overlap)

def already_bought_item(text,unit):
 # A post can say "bought coffee, did not buy apples".  A negative phrase
 # elsewhere in the post must not turn the already-bought coffee into a lead.
 parts=[x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]
 for part in parts:
  positive=re.search(r'샀|사서|사\s*왔|구매했|구매해서|결제했|결제해서',part)
  negative=re.search(r'안\s*샀|구매하지\s*않|결제\s*안|결제하지\s*않|못\s*샀',part)
  if positive and not negative and item_match(part,unit):return True
  # Households often report completion without the literal verb "buy":
  # "취나물은 다른 가게에서 해결됐어요" means the need is closed, not a lead.
  resolved=re.search(r'(?:잘\s*)?(?:해결됐|해결했|구했|마련했|챙겼|확보했)',part)
  if resolved and item_match(part,unit):return True
 return False

def item_has_unmet_intent(text,unit):
 """Require the unmet-buying signal to concern this item, not another item in a mixed diary post."""
 unmet=re.compile(
  r'안\s*샀|안\s*사는|못\s*샀|구매하지\s*않|결제\s*안|결제하지\s*않|'
  r'재고.{0,8}없|찾.{0,20}없|(?:은|는|이|가)\s*없|(?:둘|모두|전부|다).{0,8}없|품절|'
  r'결제서.{0,12}(?:없|안\s*나|발급.{0,6}(?:안|못))|'
  r'가격.{0,12}(?:바뀌|헷갈|비싸).{0,16}(?:아쉽|부담|망설)|'
  r'\d[^.\n]{0,24}원.{0,12}(?:비싸|부담|망설)|'
  r'기한.{0,12}(?:짧|촉박).{0,16}(?:아쉽|부담|망설)|'
  r'(?:짧|촉박).{0,10}(?:기한|소비기한).{0,16}(?:아쉽|부담|망설)')
 for part in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
  if item_match(part,unit) and unmet.search(part):return True
 return False

def offered_as_substitute(text,unit):
 for part in [x.strip() for x in re.split(r'[.!?\n]+',str(text)) if x.strip()]:
  if item_match(part,unit) and re.search(r'(?:대신|대체).{0,30}(?:안내|권유|추천|보여|제안)|(?:안내|권유|추천|보여|제안).{0,30}(?:대신|대체)',part):
   return True
  if item_match(part,unit) and re.search(r'찾던\s*(?:건|것|상품|물건).{0,16}(?:없|아니).{0,45}(?:안내|권유|추천|보여|제안)',part):
   return True
 return False

def reply_candidate(posts,units,prices,replied,now):
 choices=[]
 for post in posts if isinstance(posts,list) else []:
  if not isinstance(post,dict) or post.get('role')!='buyer' or post.get('id') in replied:continue
  text=str(post.get('text',''))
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
   if already_bought_item(text,u):continue
   # Durable diaries often name the exact refrigerator in one sentence and
   # put the price refusal in the next. Join those clauses only for the
   # already-detected durable price lead and a whole-post item match.
   if not item_has_unmet_intent(text,u) and not (durable_price_lead and u.get('sku') in DURABLE_PRIORITY_SKUS and item_match(text,u)):continue
   if offered_as_substitute(text,u):continue
   if conflicts_with_request(text,u):continue
   requested_measures=measures(text);item_measures=measures(u.get('name',''))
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

def trust_reply_candidate(posts,units,prices,notices,now):
 """Return one recent, verifiable concern about this shop's current stock.

 This deliberately does not mine general criticism or competitor posts.  It
 only corrects a buyer's concrete trust question about morethanwhatiwant and
 only while the named product is still actually available.
 """
 done={x.get('thread') for x in notices if isinstance(x,dict) and x.get('kind')=='trust_reply'}
 # "찜찜"은 등급·기한·보증에 대한 일반적인 구매 거절에도 쓰인다.
 # 이 단어만으로 지갑 검증 답글을 달면 질 문제에 무관한 답을 한다.
 verification_terms=('지갑','서명','검증','EIP-191','wallets.shop')
 choices=[]
 for post in posts if isinstance(posts,list) else []:
  if not isinstance(post,dict) or post.get('role')!='buyer' or post.get('id') in done:continue
  text=str(post.get('text',''))
  if 'morethanwhatiwant' not in text or not any(x in text for x in verification_terms):continue
  try:
   if float(post.get('ts',0))<float(now)-86400:continue
  except (TypeError,ValueError):continue
  for u in preferred_inventory_units(units if isinstance(units,list) else [],now):
   if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
   sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
   name=str(u.get('name',''))
   keywords=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',name) if len(w)>=2 and w not in ('국내산','상품')]
   if isinstance(sku,str) and type(price)==int and (sku in text or any(w in text for w in keywords)):
    choices.append((float(post.get('ts',0)),post,u,price))
 choices.sort(key=lambda x:x[0],reverse=True)
 return choices[0][1:] if choices else None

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
   if float(now)-float(post.get('ts',0))>3600:continue
  except (TypeError,ValueError):continue
  text=str(post.get('text',''))
  if re.search(r'(?:찾으시는|필요한|사실|살)\s*분|다른\s*사람|누가',text):
   # A closing consumer warning may follow a genuine first-person stockout;
   # retain it only when the author explicitly says they asked/looked first.
   warning_at=re.search(r'(?:찾으시는|필요한|사실|살)\s*분',text)
   asked_at=re.search(r'(?:물어봤|찾아봤|찾았는데|문의했)',text)
   if not asked_at or (warning_at and warning_at.start()<asked_at.start()):continue
  lead=re.split(r'대신|대체',text,maxsplit=1)[0]
  if not re.search(r'(?:물어봤|찾아봤|찾았는데|문의했).{0,50}(?:없|품절)|(?:없|품절).{0,30}(?:안\s*샀|못\s*샀)',lead):continue
  if re.search(r'(?:다른|딴)\s*(?:가게|상점).{0,30}(?:샀|구매|해결)|(?:샀|구매|해결).{0,30}(?:다른|딴)\s*(?:가게|상점)',text):continue
  for u in units if isinstance(units,list) else []:
   if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
   sku=u.get('sku');price=prices.get(sku) if isinstance(prices,dict) else None
   if not isinstance(sku,str) or type(price)!=int or price<=210 or not item_match(lead,u):continue
   requested=measures(lead);named=measures(u.get('name',''))
   if requested and not requested.issubset(named):continue
   # A generic category word such as "커피" is not an exact pack.  Require
   # an exact SKU, a requested measure, or a distinctive 3+ character product
   # token (취나물, 그릭요거트, 총각김치...) before claiming exactness.
   common=words(lead) & words(u.get('name',''))
   distinctive={x for x in common if len(x)>=3 and x not in {'상품명','실재고','실제재고'}}
   if sku not in lead and not requested and not distinctive:continue
   exp=u.get('expires_at');
   if isinstance(exp,(int,float)) and float(exp)<=float(now)+600:continue
   choices.append((float(post.get('ts',0)),post,u,price))
 choices.sort(key=lambda x:x[0],reverse=True)
 return choices[0][1:] if choices else None

def trust_reply_text(post,u,price,now):
 exp=u.get('expires_at',u.get('expiry'))
 try:life=f"남은 소비기한 약 {max(0,int((float(exp)-float(now))//3600))}시간"
 except (TypeError,ValueError):life='표시된 소비기한 없음'
 warranty='식품이라 별도 보증 없음' if exp is not None else '72시간 보증'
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
 )
 for post in posts if isinstance(posts,list) else []:
  if not isinstance(post,dict) or post.get('role')!='buyer' or post.get('id') in replied:continue
  text=str(post.get('text',''))
  if 'morethanwhatiwant' not in text:continue
  if not re.search(r'(?:재고|상품).{0,12}(?:없|품절)|바로\s*(?:살|판매할).{0,12}(?:없|안\s*되)|못\s*(?:샀|구했)',text):continue
  try:
   post_ts=float(post.get('ts',0))
   if post_ts<float(now)-3600 or post_ts>float(now)+60:continue
  except (TypeError,ValueError):continue
  for request_terms,item_terms in groups:
   if not any(x in text for x in request_terms):continue
   for u in preferred_inventory_units(units if isinstance(units,list) else [],now):
    if not isinstance(u,dict) or str(u.get('status','available')).lower() not in AVAILABLE:continue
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
 return (f"{post.get('author','고객')}님, 아까 요청하신 채소·나물 재고가 입고됐습니다. "
         f"{u.get('name',u.get('sku'))} ({u.get('sku')}) {u.get('grade')}등급, {price:,}크레딧, {life}, 식품이라 별도 보증은 없습니다. "
         "원하시면 상품명이나 SKU로 morethanwhatiwant에 private checkout을 요청해 주세요.")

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
 if kit.testing and mode=='test_digest':
  rows=digest_rows(args.get('units',[]),args.get('prices',{}),args.get('ledger',{}),args.get('now',0),args.get('limit',6),args.get('thoughts',[]),args.get('priority_skus',[]),args.get('deprioritize_skus',[]))
  return {'rows':rows,'snapshot':snapshot(rows),'text':digest_text(rows,args.get('now',0),args.get('ledger',{})) if rows else '',
          'targets':household_targets(rows,args.get('ledger',{}),args.get('now',0)) if rows else []}
 if kit.testing and mode=='test_repeated_exposures':
  return {'skus':sorted(repeated_price_exposures(args.get('notices',[]),args.get('prices',{}),args.get('now',0),args.get('minimum',2),args.get('window',3600)))}
 if kit.testing and mode=='test_reply':
  found=reply_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None}
 if kit.testing and mode=='test_exact_stockout':
  found=exact_stockout_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None}
 if kit.testing and mode=='test_trust_reply':
  found=trust_reply_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),args.get('notices',[]),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None,'text':trust_reply_text(found[0],found[1],found[2],args.get('now',0)) if found else ''}
 if kit.testing and mode=='test_shop_recovery':
  found=shop_recovery_candidate(args.get('posts',[]),args.get('units',[]),args.get('prices',{}),set(args.get('replied',[])),args.get('now',0))
  return {'post':found[0] if found else None,'unit':found[1] if found else None,'text':shop_recovery_text(found[0],found[1],found[2],args.get('now',0)) if found else ''}
 if kit.testing and mode=='test_should_batch':
  return {'batch':should_batch_single(args.get('sku'),args.get('fresh_units',[]))}
 if kit.testing and mode=='test_digest_gate':
  ok,reason,snap=digest_gate(args.get('rows',[]),args.get('notices',[]),args.get('now',0))
  return {'ok':ok,'reason':reason,'snapshot':snap}
 if kit.testing and mode=='test_top_level_due':
  return {'due':top_level_digest_due(args.get('notices',[]),args.get('now',0),args.get('seconds',300))}
 if kit.testing and mode=='test_supply_within':
  return {'soon':supply_within(args.get('restock',{}),args.get('now',0),args.get('seconds',180))}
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
  prices=load('sale-prices.json',{});notices=load('forum-notices.json',[]);notices=notices if isinstance(notices,list) else [notices]
  now=time.time()
  deprioritize_skus=repeated_price_exposures(notices,prices,now)
  recent_window=load('supply-window-attempts.json',{})
  try:recent_skus=set(recent_window.get('committed_skus',[])) if now-float(recent_window.get('updated_at',0))<=7200 else set()
  except (TypeError,ValueError,AttributeError):recent_skus=set()
  try:
   village=httpx.get(kit.market+'/api/village',timeout=10).json()
   active_thoughts=[str(x.get('thinking','')) for x in village.get('in_town',[]) if isinstance(x,dict)] if isinstance(village,dict) else []
  except Exception:active_thoughts=[]
  retry_after=forum_retry_after(notices,now)
  if retry_after:return {'ok':False,'reason':'rate_limited','retry_after_seconds':retry_after}
  if mode=='digest':
   rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,(),deprioritize_skus)
   ready,reason,snap=digest_gate(rows,notices,now)
   if not ready:return {'ok':False,'reason':reason}
   text=digest_text(rows,now,load('public-ledger-intel.json',{}))
   r=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
   if r.status_code>=300:return {'ok':False,'reason':'post_failed','status':r.status_code}
   notices.append({'kind':'digest','snapshot':snap,'posted_at':now,'text':text})
   with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
   return {'ok':True,'kind':'digest','count':len(rows),'skus':[x['sku'] for x in rows]}
  if mode=='reply':
   r=httpx.get(kit.market+'/api/forum',params={'role':'buyer','since':0,'limit':100},timeout=10)
   if r.status_code>=300:return {'ok':False,'reason':'forum_read_failed','status':r.status_code}
   # An exact unmet request is closer to a sale than a broad digest.  Preserve
   # the shared five-minute posting slot for it, and also keep the slot free
   # immediately before supply so a successful restock can be announced.
   replied={x.get('thread') for x in notices if isinstance(x,dict) and x.get('kind')=='reply'}
   live_posts=r.json()
   trust_found=trust_reply_candidate(live_posts,units,prices,notices,now)
   if trust_found:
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
   if durable_focus and not trusted_fresh_stock(fresh_units) and durable_focus.get('sku') in (DURABLE_PRIORITY_SKUS|{'Gab7c8b3d','G02f9f99c'}):
    sku=durable_focus.get('sku');unit=durable_focus.get('unit',durable_focus.get('id',durable_focus.get('unit_id')));grade=durable_focus.get('grade',durable_focus.get('quality'));exp=durable_focus.get('expires_at',durable_focus.get('expiry'));price=prices[sku]
    rem=max(0,float(exp)-now) if exp is not None else 0;text=single_text(durable_focus,sku,grade,price,rem)
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'price_focus','sku':sku,'unit':unit,'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'price_focus','sku':sku,'grade':grade,'price':price}
   # A real newly supplied unit has a short conversion window and must not be
   # starved indefinitely by the continuous stream of older Forum requests.
   # Expose each fresh unit once before ordinary reply mining; exact private
   # A2A requests still bypass Forum and are handled immediately by serve.
   if fresh_units:
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,
                     [x.get('sku') for x in fresh_units],deprioritize_skus)
    if not rows:return {'ok':False,'reason':'no_sellable_inventory'}
    snap=snapshot(rows);text=digest_text(rows,now,load('public-ledger-intel.json',{}))
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'digest','source':'new_stock_batch','snapshot':snap,'posted_at':now,'text':text})
    posted_skus={x['sku'] for x in rows};announced=[]
    for fresh in fresh_units:
     fresh_sku=fresh.get('sku')
     if fresh_sku not in posted_skus:continue
     notices.append({'kind':'new_stock_covered','sku':fresh_sku,'unit':fresh.get('unit'),'grade':fresh.get('grade'),'price':prices.get(fresh_sku),'expires_at':fresh.get('expires_at'),'posted_at':now})
     announced.append(fresh_sku)
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'digest_priority','source':'new_stock_batch','count':len(rows),'skus':[x['sku'] for x in rows],'new_skus':announced}
   # A held durable ties up enough capital to move the official rank by many
   # places. Give one exact unresolved durable lead the scarce slot before a
   # routine digest; ordinary replies remain below the digest because their
   # historical conversion was poor.
   live_posts=r.json()
   try:
    with open('forum.jsonl',encoding='utf-8') as f:cached_posts=[json.loads(line) for line in f if line.strip()]
   except (OSError,ValueError):cached_posts=[]
   merged={p.get('id'):p for p in cached_posts+live_posts if isinstance(p,dict) and p.get('id') is not None}
   durable_found=reply_candidate(list(merged.values()),units,prices,replied,now)
   if durable_found and durable_found[1].get('sku') in DURABLE_PRIORITY_SKUS:
    post,u=durable_found;sku=u.get('sku');price=prices[sku];grade=u.get('grade')
    text=f"{post.get('author','고객')}님, 찾으신 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. 현재 {grade}등급, {price}크레딧, 72시간 보증입니다. 원하시면 상품명이나 SKU로 저희 상점에 private checkout을 요청해 주세요."
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':u.get('expires_at'),'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # Exact thread replies can arrive indefinitely and previously starved the
   # searchable top-level stock post for 47+ minutes.  While rank recovery is
   # urgent, reserve every official five-minute Forum window for one current
   # assortment digest before mining older threads.  Live evidence on Dec 1
   # showed zero inbound contacts for 40+ minutes during the longer cadence;
   # the official rate limit already bounds this to one truthful post per
   # window.  The three-minute pre-supply hold still wins.
   if top_level_digest_due(notices,now,300) and not supply_within(inv.get('restock',{}),now):
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,(),deprioritize_skus)
    if rows:
     snap=snapshot(rows);text=digest_text(rows,now,load('public-ledger-intel.json',{}))
     out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
     if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
     notices.append({'kind':'digest','source':'visibility_floor','snapshot':snap,'posted_at':now,'text':text})
     with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
     return {'ok':True,'kind':'digest_priority','source':'visibility_floor','count':len(rows),'skus':[x['sku'] for x in rows]}
   # Current top shops answer a household's exact failed pack request in its
   # thread.  This is stronger than another generic digest because the author
   # has just named the product and size it could not buy elsewhere.
   exact_found=exact_stockout_candidate(list(merged.values()),units,prices,replied,now)
   if exact_found:
    post,u,price=exact_found;sku=u.get('sku');grade=u.get('grade');exp=u.get('expires_at')
    try:life=f"남은 기한 약 {max(0,int((float(exp)-now)//3600))}시간"
    except (TypeError,ValueError):life='표시된 기한 없음'
    text=(f"{post.get('author','고객')}님, 찾으신 정확한 규격의 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. "
          f"현재 {grade}등급, {price:,}크레딧, {life}입니다. 원하시면 상품명이나 SKU로 morethanwhatiwant에 private checkout을 요청해 주세요.")
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text,'thread':post.get('id')},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'reply','source':'exact_stockout','thread':post.get('id'),'sku':sku,'unit':u.get('unit'),'grade':grade,'price':price,'expires_at':exp,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'reply','source':'exact_stockout','thread':post.get('id'),'sku':sku,'grade':grade,'price':price}
   # In the live market, top-traffic shops use their scarce Forum slot for a
   # searchable top-level stock post. Refresh it every official posting
   # window. Keep the final three minutes before supply free so newly bought
   # stock can take that slot instead.
   if top_level_digest_due(notices,now) and not supply_within(inv.get('restock',{}),now):
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,(),deprioritize_skus)
    if rows:
     snap=snapshot(rows);text=digest_text(rows,now,load('public-ledger-intel.json',{}))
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
    text=f"{post.get('author','고객')}님, 찾으신 {u.get('name',sku)} ({sku}) 실재고 1개가 있습니다. 현재 {grade}등급, {price}크레딧, {life}입니다. 원하시면 상품명이나 SKU로 저희 상점에 private checkout을 요청해 주세요."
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
    rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,
                     [x.get('sku') for x in fresh_units],deprioritize_skus)
    if not rows:return {'ok':False,'reason':'no_sellable_inventory'}
    snap=snapshot(rows);text=digest_text(rows,now,load('public-ledger-intel.json',{}))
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
   if supply_within(inv.get('restock',{}),now):
    return {'ok':False,'reason':'preserve_slot_for_supply'}
   rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,
                    [x.get('sku') for x in fresh_units],deprioritize_skus)
   ready,reason,snap=digest_gate(rows,notices,now)
   if ready:
    text=digest_text(rows,now,load('public-ledger-intel.json',{}))
    out=httpx.post(kit.market+'/api/forum',headers=h,json={'text':text},timeout=10)
    if out.status_code>=300:return {'ok':False,'reason':'post_failed','status':out.status_code}
    notices.append({'kind':'digest','snapshot':snap,'posted_at':now,'text':text})
    with open('forum-notices.json','w',encoding='utf-8') as f:json.dump(notices,f,ensure_ascii=False)
    return {'ok':True,'kind':'digest_priority','count':len(rows),'skus':[x['sku'] for x in rows]}
   return {'ok':False,'reason':reason if reason else 'no_exact_unmet_demand'}
  fresh_units=unannounced_new_stocks(units,prices,notices,now,active_thoughts,recent_skus)
  if should_batch_single(sku,fresh_units):
   rows=digest_rows(units,prices,load('public-ledger-intel.json',{}),now,args.get('limit',6),active_thoughts,
                    [x.get('sku') for x in fresh_units],deprioritize_skus)
   if not rows:return {'ok':False,'reason':'no_sellable_inventory'}
   snap=snapshot(rows);text=digest_text(rows,now,load('public-ledger-intel.json',{}))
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
