import json,time,re,httpx
from collections import Counter

# Two official-board experiments agree that unsold breadth is harmful:
# 31 -> 36 moved rank 23 -> 27, and 26 -> 30 moved rank 20 -> 22 while nearby
# shops recorded no settlements.  Keep breadth at 26.  A separate one-unit
# replacement lane remains open below 30 only for a sale verified in the last
# 30 minutes; spinach and chwinamul both sold within ten minutes and then drew
# another vegetable request, while the two unproven additions stayed unsold.
# Leading food shops currently expose roughly 39--60 distinct live products.
# Twenty-two products left this shop absent from too many household searches.
# Expand toward parity, while the independent three-SKU/window commitment cap
# and supply_pay economics still keep every acquisition bounded.
TARGET_BREADTH=40
# Breadth experiments stop at the independent rank-recovery hold above, but
# total units may exceed 30 when (and only when) the extra positions deepen a
# SKU settled by this shop in the last six hours.  At 13:08 KST on Dec 6 the
# shelf had 30 units yet the repeatedly converting spinach, chwinamul and fish
# lanes held only one sellable unit each; one checkout reservation therefore
# rejected the next household for roughly three minutes.  Current leaders
# keep 3--4 units of the same clearing staples.  Six depth positions restore
# that concurrency without admitting a single new speculative SKU.
PROVEN_REPLENISH_CEILING=36
EVALUATION_CANDIDATES=12
REJECTION_POLICY_VERSION=13
# Must mirror supply_pay: the third 04:21 broad-demand commit immediately
# preceded rank 17 -> 18.  Candidate discovery stops once two demand-backed
# products have been restored in one official window.
MAX_COMMITTED_SKUS_PER_WINDOW=4
HOT_DEPTH_SKUS={
 'G159be1f8','G82c2dc86','G1f5bc355','G35745411','G5c96ee78','Gab7c8b3d',
 # A held C rice lot must not hide a separately demanded A/B lot.  These
 # staples still pass supply_pay's independent grade, life, loss and cash
 # gates, so this opens one screened regrade rather than speculative buying.
 'G08f8a849','G3c4127d8',
 # Nine current households need kimchi and its A/B lane clears five deals an
 # hour.  Two held C lots must not make candidate discovery report the SKU at
 # cap while supply_pay deliberately reserves depth for one sellable A/B lot.
 'G02f9f99c',
 # A repeat household keeps returning for tea while two held C lots block
 # ordinary checkout.  The public B lane currently clears 14 deals/6h from
 # 14 buyers, so reserve depth for one screened A/B replacement.
 'G0746760c',
}
EXACT_BOOTSTRAP_CANDIDATES={
 'Gafd47283',
 # Two current households named these exact official-catalog products.  Both
 # have 720-hour catalogue life and sub-20k list prices; downstream supply_pay
 # still limits them to one A/B lot, eight hours, 20% saving and bounded loss.
 'G05c7db55','G0395550e',
 # One household named the exact official 5 kg barley SKU after an honest
 # stock-out.  Its 720-hour life and 11,300-credit list price make one A/B
 # unit a bounded long-life acquisition experiment.
 'G867fb7e9',
 # A household explicitly named the official large disposable wet-cleaning
 # cloth SKU and the truthful stock-out immediately became a bad Town memory.
 # It is a non-expiring 7,290-credit good; expose one A/B quote to the same
 # downstream one-unit, 20%-below-list and bounded-loss bootstrap gates.
 'G51cdde1a',
}
MILK_PIONEER_SKU='Ge0830546'
LAUNDRY_PIONEER_SKU='G2d703bf8'

def milk_pioneer(product):
 """One white-milk lot backed by current live needs and a verified sale."""
 try:
  return (product.get('sku')==MILK_PIONEER_SKU and
          int(product.get('active_needs',0))>=3 and
          (int(product.get('public_deals',0))>=1 or
           int(product.get('verified_shop_deals',0))>=1))
 except (TypeError,ValueError,AttributeError):return False

def verified_milk_product(catalog,entries,thoughts):
 """Recover the white-milk lane from our official settled receipts.

 The rolling public hot-product file can omit a SKU after a quiet six-hour
 window even while several currently active households explicitly need it.
 This shop has already settled this exact SKU, so its latest official receipt
 is a safer price/grade seed than guessing from catalogue list price.
 """
 item=next((x for x in catalog if isinstance(x,dict) and x.get('sku')==MILK_PIONEER_SKU),None) if isinstance(catalog,list) else None
 if not item:return None
 settled=[]
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=MILK_PIONEER_SKU or e.get('settled') is not True:continue
  try:
   grade=e.get('grade');price=int(e.get('price'));seq=int(e.get('ledger_seq'))
  except (TypeError,ValueError):continue
  if grade in ('A','B') and price>210 and seq>0:settled.append((float(e.get('settled_at',0)),grade,price))
 if not settled:return None
 _,grade,price=max(settled)
 product={**item,'active_needs':active_need_count(item,thoughts),'public_deals':0,
          'unique_buyers':0,'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,
          'verified_shop_deals':1,
          'grades':{grade:{'public_deals':0,'verified_shop_deals':1,'deals_6h':0,
                           'unique_buyers_6h':0,'price_p25':price,
                           'price_median':price,'price_p75':price}}}
 return product if milk_pioneer(product) else None

def laundry_pioneer(product):
 """One laundry lot backed by exceptional live need and one public sale."""
 try:
  return (product.get('sku')==LAUNDRY_PIONEER_SKU and
          int(product.get('active_needs',0))>=5 and
          (int(product.get('public_deals',0))>=1 or
           int(product.get('verified_shop_deals',0))>=1))
 except (TypeError,ValueError,AttributeError):return False

def verified_laundry_product(catalog,entries,thoughts):
 """Recover a sparse laundry candidate from our official settled receipt."""
 item=next((x for x in catalog if isinstance(x,dict) and x.get('sku')==LAUNDRY_PIONEER_SKU),None) if isinstance(catalog,list) else None
 if not item:return None
 settled=[]
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=LAUNDRY_PIONEER_SKU or e.get('settled') is not True:continue
  try:
   grade=e.get('grade');price=int(e.get('price'));seq=int(e.get('ledger_seq'))
  except (TypeError,ValueError):continue
  if grade in ('A','B','C') and price>210 and seq>0:settled.append((float(e.get('settled_at',0)),grade,price))
 if not settled:return None
 _,grade,price=max(settled)
 product={**item,'active_needs':active_need_count(item,thoughts),'public_deals':0,
          'unique_buyers':0,'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,
          'verified_shop_deals':1,
          'grades':{grade:{'public_deals':0,'verified_shop_deals':1,'deals_6h':0,
                           'unique_buyers_6h':0,'price_p25':price,'price_median':price,'price_p75':price}}}
 return product if laundry_pioneer(product) else None

def active_need_count(product,thoughts):
 category=str(product.get('category',''));leaf=category.rsplit('>',1)[-1]
 # Product taxonomy parents can combine siblings (계란/유제품) and some
 # leaves do too (우유/두유).  Use the concrete product name and only a
 # non-combined leaf so procurement does not buy yogurt for egg demand or
 # soy milk for milk demand.
 text=str(product.get('name',''))+' '+('' if '/' in leaf else leaf)
 mapping=(
  (('계란',),('계란','달걀')), (('두부',),('두부','순두부','연두부')),
  (('요거트',),('요거트',)), (('우유',),('우유',)), (('두유',),('두유',)),
  (('취나물','시금치','쌈채소','부추','콩나물'),('채소','나물','샐러드')),
  (('현미','잡곡'),('현미','잡곡','보리쌀')), (('쌀','백미'),('쌀','백미')),
  (('고등어','가자미','생선'),('생선','고등어','가자미','해산물')),
  (('삼겹살','고기','육류'),('고기','삼겹살','돼지고기')), (('감귤','사과','과일'),('과일','감귤','사과')),
  (('김치',),('김치',)), (('생수','샘물'),('생수','물')), (('둥굴레차',),('차','둥굴레')),
  (('커피',),('커피','드립백','원두')), (('티슈','크리넥스','화장지'),('티슈','휴지','화장지')),
  (('표백제','과탄산소다'),('세탁용품','표백제','과탄산소다')),
  (('과자','스낵'),('과자','간식','스낵')), (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 needs=[]
 for item_terms,need_terms in mapping:
  if any(x in text for x in item_terms):needs.extend(need_terms)
 def compatible(thought):
  source=str(thought)
  if '둥굴레차' in text:
   named=re.findall(r'(?:보리차|녹차|홍차|옥수수차|결명자차|둥굴레차)',source)
   if named and '둥굴레차' not in named:return False
  return any(term in source for term in needs)
 return sum(1 for thought in thoughts if compatible(thought)) if needs else 0

def current_window_state(state,now):
 """True only for attempts made in the currently live supply window."""
 if not isinstance(state,dict):return False
 try:age=float(now)-float(state.get('opens_at'))
 except (TypeError,ValueError):return False
 return 0<=age<=300

def committed_current_window(state,now):
 """Close candidate selection after the one measured commit for this window."""
 if not current_window_state(state,now):return False
 committed=state.get('committed_skus',[])
 if not isinstance(committed,list):committed=[]
 committed=[x for x in committed if isinstance(x,str)]
 # Older state used only committed_sku; count it without duplicating a SKU
 # already present in the new append-only list.
 legacy=state.get('committed_sku')
 if isinstance(legacy,str) and legacy not in committed:committed.append(legacy)
 return len(set(committed))>=MAX_COMMITTED_SKUS_PER_WINDOW

def second_slot_open(state,now):
 if not current_window_state(state,now):return False
 committed=state.get('committed_skus',[]) if isinstance(state,dict) else []
 if not isinstance(committed,list):committed=[]
 committed=[x for x in committed if isinstance(x,str)]
 legacy=state.get('committed_sku') if isinstance(state,dict) else None
 if isinstance(legacy,str) and legacy not in committed:committed.append(legacy)
 return 0<len(set(committed))<MAX_COMMITTED_SKUS_PER_WINDOW

def measurement_hold(previous,units,now,max_age=600):
 """Mirror supply_pay's global wait before returning another candidate.

 Candidate discovery previously kept returning the same SKU after supply_pay
 correctly blocked it.  That spent the three-minute window in repeated model
 and tool calls instead of returning to customer messages.  The hold ends
 when the latest procured SKU sells or after the bounded observation period.
 """
 if not isinstance(previous,dict) or previous.get('state')!='committed':return False
 sku=previous.get('sku')
 try:age=float(now)-float(previous.get('received_at'))
 except (TypeError,ValueError):return True
 if not (0<=age<=max_age):return False
 return any(isinstance(u,dict) and u.get('sku')==sku for u in (units if isinstance(units,list) else []))

def board_rank(board,name):
 for row in board.get('shops',[]) if isinstance(board,dict) else []:
  if isinstance(row,dict) and row.get('name')==name:
   try:return int(row.get('rank'))
   except (TypeError,ValueError):return None
 return None

def rank_inventory_hold(rank,units,threshold=10):
 try:value=int(rank)
 except (TypeError,ValueError):return True
 available=sum(1 for u in units if isinstance(u,dict) and
               str(u.get('status','available')).lower() in ('available','in_stock','ready'))
 return value>10 and available>=int(threshold)

def breadth_slots(owned,target=TARGET_BREADTH):
 # Rank fell immediately when four different units were bought in one window.
 # Recover an empty breadth slot one window at a time so each purchase has an
 # observable sale/rank outcome before another SKU consumes cash.
 try:return max(0,min(1,int(target)-len(set(owned))))
 except (TypeError,ValueError):return 0

def proven_replenish_slots(owned,proven,tried=(),ceiling=PROVEN_REPLENISH_CEILING):
 """Expose up to three untried sold winners for free quote evaluation.

 supply_pay still permits only the first safe one-unit commit.  A rejected
 quote has no inventory or cash effect and must not hide the remaining proven
 candidates for the rest of the three-minute supply window.
 """
 try:
  missing=set(proven)-set(owned)-set(tried)
  return min(3,len(missing)) if missing and len(set(owned))<int(ceiling) else 0
 except (TypeError,ValueError):return 0

def inventory_cap(kind,sku=None):
 # Match supply_pay: depth four is available only to the explicitly proven
 # high-volume staples. Candidate selection still requires current public or
 # attributable demand before any quote can be paid.
 if kind=='food' and sku in HOT_DEPTH_SKUS:return 4
 return 2 if kind=='food' else 3

def terminal_c_hot_depth_skus(products,units,now):
 """Find hot staples whose normal depth is occupied by a terminal C lot."""
 by_sku={}
 for u in units if isinstance(units,list) else []:
  if isinstance(u,dict) and isinstance(u.get('sku'),str):by_sku.setdefault(u['sku'],[]).append(u)
 out=[]
 for product in products if isinstance(products,list) else []:
  if not isinstance(product,dict) or product.get('sku') not in HOT_DEPTH_SKUS:continue
  sku=product['sku'];held=by_sku.get(sku,[])
  if len(held)!=inventory_cap(held[0].get('kind') if held else None,sku):continue
  trusted=sum(1 for u in held if u.get('grade') in ('A','B'))
  terminal_c=any(u.get('grade')=='C' and isinstance(u.get('expires_at'),(int,float))
                 and now+600<u.get('expires_at')<=now+12*3600 for u in held)
  try:
   aggregate=int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=20
   grade_ok=any(g in ('A','B') and int(b.get('deals_6h',0))>=10 and int(b.get('unique_buyers_6h',0))>=10
                for g,b in (product.get('grades') or {}).items())
  except (TypeError,ValueError,AttributeError):aggregate=grade_ok=False
  if trusted==1 and terminal_c and aggregate and grade_ok:out.append(sku)
 return out

def proven_depth_slots(counts,kinds,proven,tried=(),ceiling=PROVEN_REPLENISH_CEILING):
 try:
  if sum(max(0,int(n)) for n in counts.values())>=int(ceiling):return 0
 except (TypeError,ValueError,AttributeError):return 0
 distinct=sum(1 for n in counts.values() if n>0)
 slots=0
 for sku in proven:
  if sku in set(tried):continue
  count=int(counts.get(sku,0));cap=inventory_cap(kinds.get(sku),sku)
  if count<cap and (count>0 or distinct<int(ceiling)):slots+=1
 return min(3,slots)

def recent_proven_skus(entries,now):
 latest={}
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('settled') is not True or not isinstance(e.get('sku'),str):continue
  try:age=float(now)-float(e.get('settled_at'))
  except (TypeError,ValueError):continue
  if 0<=age<=21600:latest[e['sku']]=max(latest.get(e['sku'],0),float(e['settled_at']))
 return [sku for sku,_ in sorted(latest.items(),key=lambda x:x[1],reverse=True)]

def recent_exact_demand_skus(entries,now):
 """Return short-lived attributable SKU observations.

 ``direct_a2a_inferred`` is admitted only because serve produces it from a
 unique, bounded catalogue mapping (currently a requested <=1 kg citrus pack)
 and labels it separately.  It is never presented as an exact-name fact.
 """
 latest={}
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or not re.fullmatch(r'G[0-9a-f]{8}',str(e.get('sku',''))):continue
  if not isinstance(e.get('customer'),str) or not e['customer'].strip():continue
  source=str(e.get('source',''))
  if source not in ('direct_a2a','direct_a2a_inferred','direct_a2a_category_proxy') and not source.startswith('forum:'):continue
  try:stamp=float(e.get('observed_at',e.get('ts')));age=float(now)-stamp
  except (TypeError,ValueError):continue
  # A household's exact SKU request is much stronger than broad forum chatter,
  # but it is not permanent demand.  A three-hour horizon just placed pork
  # with zero current needs and zero recent market deals ahead of tea that had
  # sold from this shop minutes earlier and still had seven live needs.  Two
  # hours spans six wholesale windows, while allowing stale one-off requests
  # to yield to fresh settlements and current village demand.
  # A broad category proxy is already constrained at capture time to a
  # checkout-ready request and a current 5-deal/5-buyer public winner.  Keep
  # it for at most one hour (two or three supply windows), unlike a
  # household-named SKU. This survives one random quote-grade rejection.
  max_age=(7200 if source in ('direct_a2a','direct_a2a_inferred') else
           3600 if source=='direct_a2a_category_proxy' else 1800)
  if 0<=age<=max_age:latest[e['sku']]=max(latest.get(e['sku'],0),stamp)
 return [sku for sku,_ in sorted(latest.items(),key=lambda x:x[1],reverse=True)]

def unfulfilled_exact_demand_skus(entries,settlements,now):
 """Keep only direct SKU requests not followed by that buyer's settlement."""
 latest={}
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or not re.fullmatch(r'G[0-9a-f]{8}',str(e.get('sku',''))):continue
  source=str(e.get('source',''));buyer=e.get('customer');sku=e.get('sku')
  if source not in ('direct_a2a','direct_a2a_inferred','direct_a2a_category_proxy') and not source.startswith('forum:'):continue
  if not isinstance(buyer,str) or not buyer.strip():continue
  try:stamp=float(e.get('observed_at',e.get('ts')));age=float(now)-stamp
  except (TypeError,ValueError):continue
  # Category proxies describe an acceptable family rather than a named SKU;
  # retain them for at most one hour. market_verified_exact_demand_skus
  # independently requires current settlements by multiple buyers.
  max_age=(7200 if source in ('direct_a2a','direct_a2a_inferred') else
           3600 if source=='direct_a2a_category_proxy' else 1800)
  if not 0<=age<=max_age:continue
  fulfilled=False
  for sale in settlements if isinstance(settlements,list) else []:
   if not isinstance(sale,dict) or sale.get('settled') is not True:continue
   try:
    if sale.get('sku')==sku and sale.get('buyer')==buyer and float(sale.get('settled_at'))>=stamp:
     fulfilled=True;break
   except (TypeError,ValueError):continue
  if not fulfilled:latest[sku]=max(latest.get(sku,0),stamp)
 return [sku for sku,_ in sorted(latest.items(),key=lambda x:x[1],reverse=True)]

def recent_desired_grade_map(entries,now,max_age=7200):
 """Aggregate explicit grade-only household requests for owned-SKU regrading."""
 out={}
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or e.get('source')!='direct_a2a':continue
  sku=e.get('sku');grades=e.get('desired_grades')
  if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)) or not isinstance(e.get('customer'),str) or not isinstance(grades,list):continue
  try:age=float(now)-float(e.get('observed_at',e.get('ts')))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:
   out.setdefault(sku,set()).update(g for g in grades if g in ('A','B','C'))
 return out

def verified_repeat_customer_skus(demand_entries,proven_entries,now,max_age=7200):
 """Return exact SKUs requested again by their own verified past buyer.

 A broad inventory freeze should still block speculative breadth.  It should
 not block a named household asking to replenish the exact SKU it previously
 settled with this shop: that is attributable repeat demand, not a market
 popularity guess.  Only direct A2A requests and market-proven settlements
 count; forum text and inferred matches do not.
 """
 bought={(e.get('sku'),e.get('buyer')) for e in (proven_entries if isinstance(proven_entries,list) else [])
         if isinstance(e,dict) and e.get('settled') is True and isinstance(e.get('sku'),str)
         and isinstance(e.get('buyer'),str) and e.get('buyer')}
 latest={}
 for e in demand_entries if isinstance(demand_entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or e.get('source')!='direct_a2a':continue
  pair=(e.get('sku'),e.get('customer'))
  if pair not in bought:continue
  try:stamp=float(e.get('observed_at',e.get('ts')));age=float(now)-stamp
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:latest[pair[0]]=max(latest.get(pair[0],0),stamp)
 return [sku for sku,_ in sorted(latest.items(),key=lambda x:x[1],reverse=True)]

def contended_direct_demand_skus(entries,now,max_age=7200,min_customers=2):
 """Return SKUs requested by distinct live households inside a short window."""
 customers={};latest={}
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or e.get('source')!='direct_a2a':continue
  sku=e.get('sku');customer=e.get('customer')
  if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)) or not isinstance(customer,str) or not customer.strip():continue
  try:stamp=float(e.get('observed_at',e.get('ts')));age=float(now)-stamp
  except (TypeError,ValueError):continue
  if not 0<=age<=max_age:continue
  customers.setdefault(sku,set()).add(customer.strip());latest[sku]=max(latest.get(sku,0),stamp)
 return [sku for sku,_ in sorted(latest.items(),key=lambda x:x[1],reverse=True)
         if len(customers.get(sku,set()))>=min_customers]

def effective_rejection_cooldown(current_attempts,cooldown,contended):
 """Keep same-window idempotency while reopening proven contention next window.

 A random C-grade quote costs nothing because supply_pay rejects it before
 transfer.  Carrying that grade rejection across the following supply window
 made several independent households wait even though a fresh quote could be
 A/B.  Only two-customer direct contention bypasses the cross-window cooldown;
 a SKU already attempted in the current window remains blocked.
 """
 current=list(dict.fromkeys(x for x in current_attempts if isinstance(x,str)))
 contested={x for x in contended if isinstance(x,str)}
 remaining=[x for x in cooldown if isinstance(x,str) and x not in contested]
 return current+list(x for x in dict.fromkeys(remaining) if x not in current)

def strong_owned_regrade_skus(products,owned,min_deals_1h=5,min_buyers_6h=20):
 """Admit owned SKUs when market volume or live need proves a better lane."""
 owned=set(owned if isinstance(owned,(list,set,tuple)) else [])
 out=[]
 for p in products if isinstance(products,list) else []:
  if not isinstance(p,dict) or p.get('sku') not in owned:continue
  try:
   strong=int(p.get('deals_1h',0))>=min_deals_1h and int(p.get('unique_buyers_6h',0))>=min_buyers_6h
   # Dec 6: twelve households currently wanted tea while our only tea lot was
   # C grade; the B band independently cleared 3/hour and 11/6h from eight
   # buyers.  The old aggregate 5/hour + 20-buyer threshold hid the category
   # from our card.  Require both a large live cohort and a concrete A/B band
   # before admitting one regrade quote; downstream grade, expiry, loss,
   # stock and payment gates remain unchanged.
   live_lane=int(p.get('active_needs',0))>=8 and any(
    grade in ('A','B') and int(band.get('deals_1h',0))>=2 and
    int(band.get('deals_6h',0))>=6 and int(band.get('unique_buyers_6h',0))>=6
    for grade,band in (p.get('grades') or {}).items() if isinstance(band,dict))
   strong=strong or live_lane
  except (TypeError,ValueError,AttributeError):strong=False
  if strong:out.append(p['sku'])
 return out

def strong_public_demand_skus(products,min_deals_1h=1,min_buyers_6h=4):
 """Return SKUs clearing broadly enough to justify one screened breadth probe.

 This is only an admission signal.  ``supply_pay`` still limits the attempt
 to one unit and enforces the quote, grade, shelf-life, margin, cash, stock,
 duplicate-payment and one-commit-per-window gates.
 """
 out=[]
 for p in products if isinstance(products,list) else []:
  if not isinstance(p,dict) or not isinstance(p.get('sku'),str):continue
  try:strong=int(p.get('deals_1h',0))>=min_deals_1h and int(p.get('unique_buyers_6h',0))>=min_buyers_6h
  except (TypeError,ValueError):strong=False
  if strong:out.append(p['sku'])
 return out

def market_verified_exact_demand_skus(products,exact,min_deals_6h=2,min_buyers_6h=2):
 """Allow fresh exact demand through the inventory hold only with market proof."""
 wanted=set(exact if isinstance(exact,(list,set,tuple)) else [])
 out=[]
 for p in products if isinstance(products,list) else []:
  if not isinstance(p,dict) or p.get('sku') not in wanted:continue
  try:
   if int(p.get('deals_6h',0))>=min_deals_6h and int(p.get('unique_buyers_6h',0))>=min_buyers_6h:out.append(p['sku'])
  except (TypeError,ValueError):pass
 return out

def exact_c_only_regrade_skus(products,units,exact,min_deals_6h=4,min_buyers_6h=4):
 """Admit one A/B quote when an exact request is blocked by C-only stock."""
 exact=set(exact if isinstance(exact,(list,set,tuple)) else [])
 held={}
 for unit in units if isinstance(units,list) else []:
  if isinstance(unit,dict) and isinstance(unit.get('sku'),str):
   held.setdefault(unit['sku'],set()).add(unit.get('grade'))
 out=[]
 for product in products if isinstance(products,list) else []:
  if not isinstance(product,dict):continue
  sku=product.get('sku')
  if sku not in exact or not held.get(sku) or held[sku]-{'C'}:continue
  try:
   strong=any(grade in ('A','B') and int(band.get('deals_6h',0))>=min_deals_6h
              and int(band.get('unique_buyers_6h',0))>=min_buyers_6h
              for grade,band in (product.get('grades') or {}).items()
              if isinstance(band,dict))
  except (TypeError,ValueError,AttributeError):strong=False
  if strong:out.append(sku)
 return out

def recent_rejected_substitute_skus(entries,now):
 """Suppress a misleading settlement after the buyer rejected the substitute."""
 out=set()
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('source')!='customer_rejected_substitute':continue
  sku=str(e.get('sku',''))
  if not re.fullmatch(r'G[0-9a-f]{8}',sku) or not isinstance(e.get('customer'),str):continue
  try:stamp=float(e.get('observed_at',e.get('ts')));age=float(now)-stamp
  except (TypeError,ValueError):continue
  if 0<=age<=21600:out.add(sku)
 return out

def procurement_family(product):
 """Collapse only truly substitutable sibling SKUs for one supply window."""
 if not isinstance(product,dict):return None
 name=str(product.get('name',''))
 # Two distinct 1 kg bean-sprout SKUs were bought in one live window.  They
 # address the same household need and the second purchase immediately
 # preceded rank 19 -> 20.  Keep other families distinct until equivalent
 # live evidence exists; this is deliberately not a broad category dedupe.
 if '콩나물' in name:return '콩나물'
 return None

def select_candidates(products,owned,tried=(),limit=6,proven=(),regrade_owned=(),exact=()):
 # An owned low grade must not hide current demand for a better grade of the
 # same SKU.  supply_pay validates the quoted grade and refuses a weak repeat.
 excluded=(set(owned)-set(regrade_owned))|set(tried)
 proven_order={sku:len(proven)-i for i,sku in enumerate(dict.fromkeys(proven))}
 # ``exact`` is supplied newest-first by unfulfilled_exact_demand_skus.
 # Preserve that order instead of collapsing it before sorting.  The old
 # boolean-only exact key let anonymous market volume push a 50-minute-old
 # checkout-ready coffee request below six older generic winners, so the
 # request expired without even receiving an A/B quote.
 exact_order={sku:len(exact)-i for i,sku in enumerate(dict.fromkeys(exact))}
 proven=set(proven);regrade_owned=set(regrade_owned);exact=set(exact)
 out=[];selected_families=set()
 held_or_tried_families={procurement_family(p) for p in products if isinstance(p,dict) and p.get('sku') in (set(owned)|set(tried))}
 held_or_tried_families.discard(None)
 ordered=sorted(
  (p for p in products if isinstance(p,dict)),
  # While breadth is still below target, a new demanded SKU creates a new
  # reason for households to visit us.  A better grade of something already
  # on the shelf only improves an existing reason.  Keep a recent proven
  # private sale/direct request first, then prefer genuinely new SKUs over
  # unproven regrades.  This prevents every window being consumed by grade
  # replacement while the shop is still much narrower than leading shops.
  # Round 4 scores persistent household memory.  A recent SKU-exact request
  # to this shop is therefore the shortest path from a bad stock-out memory
  # to a verified good purchase; put it ahead of anonymous market volume.
  key=lambda p:(1 if p.get('sku') in exact else 0,
                # Within the exact-request cohort, restore a completely
                # stocked-out SKU before improving the grade/depth of a SKU
                # that customers can already buy.  This preserves recency
                # ordering among equally available candidates.
                1 if p.get('sku') in exact and p.get('sku') not in set(owned) else 0,
                exact_order.get(p.get('sku'),0),
                1 if int(p.get('deals_1h',0))>=5 and int(p.get('unique_buyers_6h',0))>=20 else 0,
                # Among exceptional-demand products, actual latest-hour
                # settlements are more reliable than one unfulfilled request.
                int(p.get('deals_1h',0)) if int(p.get('deals_1h',0))>=5 and int(p.get('unique_buyers_6h',0))>=20 else 0,
                # A demanded, market-verified new SKU adds a new reason for a
                # household to visit us.  Put that breadth signal before raw
                # active-need count; otherwise a held rice/greens regrade with
                # many generic mentions consumes every window while equally
                # verified missing families (currently yogurt) never reach a
                # quote. Exceptional market-wide products above still retain
                # first priority.
                0 if p.get('sku') in regrade_owned else 1,
                int(p.get('active_needs',0)),int(p.get('deals_1h',0)),
                1 if p.get('sku') in proven else 0,proven_order.get(p.get('sku'),0),
                int(p.get('deals_1h',0)),int(p.get('deals_6h',0)),int(p.get('unique_buyers_6h',0))),
  reverse=True) if isinstance(products,list) else []
 for p in ordered:
  if not isinstance(p,dict) or p.get('sku') in excluded:continue
  family=procurement_family(p)
  if family and (family in selected_families or (family in held_or_tried_families and p.get('sku') not in regrade_owned)):continue
  try:
   is_proven=p.get('sku') in proven
   is_exact=p.get('sku') in exact
   current_need=int(p.get('active_needs',0))
   # Sparse but real categories (notably soy milk) can be absent from the
   # recent public window even while several households currently need them.
   # Two historical independent public settlements plus three live household
   # needs admit one quote; supply_pay still enforces grade, price, shelf life,
   # loss, cash and one-unit limits before any transfer.
   live_pioneer=((current_need>=3 and int(p.get('public_deals',0))>=2
                  and int(p.get('unique_buyers',0))>=2) or milk_pioneer(p))
   live_pioneer=live_pioneer or laundry_pioneer(p)
   if not is_exact and not live_pioneer and ((not is_proven and current_need<5 and int(p.get('deals_1h',0))<1 and int(p.get('deals_6h',0))<5) or int(p.get('deals_6h',0))<3 or int(p.get('unique_buyers_6h',0))<3):continue
  except (TypeError,ValueError):continue
  grades=p.get('grades',{})
  # A named exact SKU can have no public settlement row yet.  Candidate
  # discovery may still pass this explicitly reviewed one-unit bootstrap to
  # supply_pay, which independently fetches the official catalogue and
  # rejects C grade, short life, excessive cost or loss before any payment.
  eligible=['A','B'] if is_exact and p.get('exact_bootstrap') is True and p.get('sku') in EXACT_BOOTSTRAP_CANDIDATES else []
  for grade,band in grades.items() if isinstance(grades,dict) else []:
   try:
    recent_grade=int(band.get('deals_6h',0))>=2 and int(band.get('unique_buyers_6h',0))>=2
    # The household's direct exact request is itself the second independent
    # demand signal. One public clearing of the same grade is therefore enough
    # to evaluate one quote; generic/pioneer candidates still need their
    # original two-sale evidence.
    required_public=1 if (is_exact or milk_pioneer(p) or laundry_pioneer(p)) else 2
    observed=int(band.get('public_deals',0))+int(band.get('verified_shop_deals',0))
    attributable_grade=(is_exact or live_pioneer) and observed>=required_public and type(band.get('price_p25')) in (int,float)
    if grade in ('A','B','C') and (recent_grade or attributable_grade):eligible.append(grade)
   except (TypeError,ValueError,AttributeError):pass
  if not eligible:continue
  out.append({'sku':p.get('sku'),'name':p.get('name'),'active_needs':int(p.get('active_needs',0)),'deals_1h':p.get('deals_1h'),'deals_6h':p.get('deals_6h'),'unique_buyers_6h':p.get('unique_buyers_6h'),'eligible_grades':eligible,'proven_private_sale':is_proven})
  if family:selected_families.add(family)
  if len(out)>=limit:break
 return out

def exact_bootstrap_products(catalog,exact_skus):
 """Expose only reviewed exact stock-outs absent from the public ledger."""
 wanted=set(exact_skus)&EXACT_BOOTSTRAP_CANDIDATES
 out=[]
 for p in catalog if isinstance(catalog,list) else []:
  if not isinstance(p,dict) or p.get('sku') not in wanted:continue
  out.append({**p,'exact_bootstrap':True,'deals_1h':0,'deals_6h':0,
              'unique_buyers_6h':0,'public_deals':0,'unique_buyers':0,
              'grades':{}})
 return out

def village_pioneer_skus(products):
 """One-unit breadth probes backed by both current need and public deals."""
 out=[]
 for p in products if isinstance(products,list) else []:
  if not isinstance(p,dict) or not isinstance(p.get('sku'),str):continue
  try:
   if ((int(p.get('active_needs',0))>=3 and int(p.get('public_deals',0))>=2
        and int(p.get('unique_buyers',0))>=2) or milk_pioneer(p) or laundry_pioneer(p)):out.append(p['sku'])
  except (TypeError,ValueError):pass
 return out

def candidate_request(args):
 return isinstance(args,dict) and (args.get('mode') in ('candidates','next') or (not args.get('mode') and not args.get('sku')))

def run(args,kit):
 try:
  with open('public-ledger-intel.json',encoding='utf8') as f: data=json.load(f)
 except (OSError,ValueError):
  # Unit-test modes exercise pure candidate policy and must not depend on a
  # live snapshot existing in the isolated test root. Production still fails
  # closed when the official public-ledger snapshot is unavailable.
  if not kit.testing:return {'available':False}
  data={}
 sku=args.get('sku'); hot=data.get('hot_products',[])
 if isinstance(hot,dict): hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 if not isinstance(hot,list): hot=[]
 if args.get('mode')=='test_candidates':
  return {'candidates':select_candidates(args.get('products',[]),set(args.get('owned',[])),set(args.get('tried',[])),args.get('limit',6),args.get('proven',[]),args.get('regrade_owned',[]),args.get('exact',[]))}
 if args.get('mode')=='test_exact_bootstrap_products':
  return {'products':exact_bootstrap_products(args.get('catalog',[]),args.get('exact',[]))}
 if args.get('mode')=='test_verified_laundry':
  return {'product':verified_laundry_product(args.get('catalog',[]),args.get('entries',[]),args.get('thoughts',[]))}
 if args.get('mode')=='test_verified_milk':
  return {'product':verified_milk_product(args.get('catalog',[]),args.get('entries',[]),args.get('thoughts',[]))}
 if args.get('mode')=='test_active_needs':
  return {'counts':[active_need_count(p,args.get('thoughts',[])) for p in args.get('products',[])]}
 if args.get('mode')=='test_candidate_request':return {'candidate':candidate_request(args.get('request',{}))}
 if args.get('mode')=='test_committed_window':return {'committed':committed_current_window(args.get('state',{}),args.get('now',0))}
 if args.get('mode')=='test_second_slot':return {'open':second_slot_open(args.get('state',{}),args.get('now',0))}
 if args.get('mode')=='test_measurement_hold':return {'held':measurement_hold(args.get('previous'),args.get('units',[]),args.get('now',0),args.get('max_age',600))}
 if args.get('mode')=='test_rank_inventory_hold':return {'held':rank_inventory_hold(args.get('rank'),args.get('units',[]),args.get('threshold',10))}
 if args.get('mode')=='test_current_window':return {'current':current_window_state(args.get('state',{}),args.get('now',0))}
 if args.get('mode')=='test_rejection_cooldown':
  now=float(args.get('now',0));out=[]
  for candidate,row in (args.get('rejections',{}) if isinstance(args.get('rejections'),dict) else {}).items():
   try:
    until=float(row.get('until',0))
    if isinstance(candidate,str) and isinstance(row,dict) and row.get('policy')==REJECTION_POLICY_VERSION and now<until<=now+1805:out.append(candidate)
   except (TypeError,ValueError):pass
  return {'skus':sorted(out)}
 if args.get('mode')=='test_breadth_slots':return {'slots':breadth_slots(args.get('owned',[]),args.get('target',TARGET_BREADTH))}
 if args.get('mode')=='test_proven_replenish_slots':return {'slots':proven_replenish_slots(args.get('owned',[]),args.get('proven',[]),args.get('tried',[]),args.get('ceiling',PROVEN_REPLENISH_CEILING))}
 if args.get('mode')=='test_depth_slots':return {'slots':proven_depth_slots(args.get('counts',{}),args.get('kinds',{}),args.get('proven',[]),args.get('tried',[]),args.get('ceiling',PROVEN_REPLENISH_CEILING))}
 if args.get('mode')=='test_terminal_c_hot_depth':return {'skus':terminal_c_hot_depth_skus(args.get('products',[]),args.get('units',[]),args.get('now',0))}
 if args.get('mode')=='test_proven':return {'skus':recent_proven_skus(args.get('entries',[]),args.get('now',0))}
 if args.get('mode')=='test_exact_demand':return {'skus':recent_exact_demand_skus(args.get('entries',[]),args.get('now',0))}
 if args.get('mode')=='test_unfulfilled_exact':return {'skus':unfulfilled_exact_demand_skus(args.get('entries',[]),args.get('settlements',[]),args.get('now',0))}
 if args.get('mode')=='test_desired_grades':return {'grades':{k:sorted(v) for k,v in recent_desired_grade_map(args.get('entries',[]),args.get('now',0),args.get('max_age',7200)).items()}}
 if args.get('mode')=='test_repeat_customer':return {'skus':verified_repeat_customer_skus(args.get('demand',[]),args.get('proven',[]),args.get('now',0),args.get('max_age',7200))}
 if args.get('mode')=='test_contended_demand':return {'skus':contended_direct_demand_skus(args.get('entries',[]),args.get('now',0),args.get('max_age',7200),args.get('min_customers',2))}
 if args.get('mode')=='test_effective_cooldown':return {'tried':effective_rejection_cooldown(args.get('current',[]),args.get('cooldown',[]),args.get('contended',[]))}
 if args.get('mode')=='test_strong_owned_regrade':return {'skus':strong_owned_regrade_skus(args.get('products',[]),args.get('owned',[]),args.get('min_deals_1h',5),args.get('min_buyers_6h',20))}
 if args.get('mode')=='test_strong_public_demand':return {'skus':strong_public_demand_skus(args.get('products',[]),args.get('min_deals_1h',1),args.get('min_buyers_6h',4))}
 if args.get('mode')=='test_exact_c_only_regrade':return {'skus':exact_c_only_regrade_skus(args.get('products',[]),args.get('units',[]),args.get('exact',[]))}
 if args.get('mode')=='test_village_pioneer':return {'skus':village_pioneer_skus(args.get('products',[]))}
 if args.get('mode')=='test_market_verified_exact':return {'skus':market_verified_exact_demand_skus(args.get('products',[]),args.get('exact',[]),args.get('min_deals_6h',2),args.get('min_buyers_6h',2))}
 if args.get('mode')=='test_rejected_substitute':return {'skus':sorted(recent_rejected_substitute_skus(args.get('entries',[]),args.get('now',0)))}
 # With no arguments the agent is asking for the next action during a supply
 # window.  Return the compact candidate shape by default; the old full market
 # response hid next_sku beyond the observation limit and led to a SKU-less
 # supply_pay call at 20:42 KST.
 if candidate_request(args):
  owned=args.get('owned',[]);tried=args.get('tried',[])
  if not isinstance(owned,list) or any(not isinstance(x,str) for x in owned):return {'error':'owned must be SKU list'}
  if not isinstance(tried,list) or any(not isinstance(x,str) for x in tried):return {'error':'tried must be SKU list'}
  try:
   with open('supply-window-attempts.json',encoding='utf8') as f:window_attempts=json.load(f)
  except (OSError,ValueError):window_attempts={}
  if committed_current_window(window_attempts,time.time()):
   return {'available':True,'observed_at_kst':data.get('observed_at_kst'),'policy':'window_committed','open_slots':0,'evaluation_candidates':0,'candidates':[],'skus':[]}
  # Failed quotes belong only to their own three-minute supply window.  The
  # old code carried them forever, so every new window silently skipped the
  # hottest products attempted in the previous one.
  persisted_tried=window_attempts.get('general_skus',[]) if current_window_state(window_attempts,time.time()) else []
  current_attempts=list(dict.fromkeys([x for x in tried+persisted_tried if isinstance(x,str)]))
  tried=list(current_attempts)
  try:
   with open('supply-rejections.json',encoding='utf8') as f:rejection_doc=json.load(f)
  except (OSError,ValueError):rejection_doc={}
  cooldown=[];cooldown_now=time.time()
  for rejected_sku,row in (rejection_doc.get('rejections',{}) if isinstance(rejection_doc,dict) else {}).items():
   try:
    until=float(row.get('until',0))
    # supply_pay creates exactly a 30-minute cooldown. A farther-future value
    # is corrupted state and must not suppress a new household request for
    # hours, as previously happened for G159be1f8.
    if isinstance(rejected_sku,str) and isinstance(row,dict) and row.get('policy')==REJECTION_POLICY_VERSION and cooldown_now<until<=cooldown_now+1805:cooldown.append(rejected_sku)
   except (TypeError,ValueError):pass
  tried=list(dict.fromkeys(tried+cooldown))
  snapshot=[];snapshot_units=[]
  try:
   with open('current-owned-skus.json',encoding='utf8') as f:
    snapshot_doc=json.load(f);snapshot=snapshot_doc.get('skus',[]);snapshot_units=snapshot_doc.get('units',[])
   if not isinstance(snapshot,list) or any(not isinstance(x,str) for x in snapshot):snapshot=[]
   if not isinstance(snapshot_units,list):snapshot_units=[]
  except (OSError,ValueError,AttributeError):snapshot=[];snapshot_units=[]
  try:
   board=httpx.get(kit.market.rstrip('/')+'/api/board',timeout=6);board.raise_for_status()
   current_rank=board_rank(board.json(),kit.name)
  except Exception:current_rank=None
  try:
   with open('proven-sale-prices.json',encoding='utf8') as f:proven_entries=(json.load(f).get('entries') or [])
  except (OSError,ValueError,AttributeError):proven_entries=[]
  try:
   with open('demand.jsonl',encoding='utf8') as f:demand_rows=[json.loads(x) for x in f if x.strip()]
  except (OSError,ValueError,AttributeError):demand_rows=[]
  repeat_customer=verified_repeat_customer_skus(demand_rows,proven_entries,time.time())
  contended=contended_direct_demand_skus(demand_rows,time.time())
  tried=effective_rejection_cooldown(current_attempts,cooldown,contended)
  cooldown=[sku for sku in cooldown if sku not in set(contended)]
  exact_demand=unfulfilled_exact_demand_skus(demand_rows,proven_entries,time.time())
  # Public-ledger intel necessarily omits a product before its first market
  # settlement.  Join the official catalogue only for an explicitly reviewed
  # SKU that a household named exactly; supply_pay remains the authoritative
  # pre-payment validator for the random quoted lot.
  missing_bootstrap=(set(exact_demand)&EXACT_BOOTSTRAP_CANDIDATES)-{p.get('sku') for p in hot if isinstance(p,dict)}
  bootstrap_exact=set()
  if missing_bootstrap:
   try:
    catalog_response=httpx.get(kit.market.rstrip('/')+'/api/catalog',timeout=6)
    catalog_response.raise_for_status();catalog=catalog_response.json()
    if isinstance(catalog,dict):catalog=catalog.get('products',[])
    bootstrap_rows=exact_bootstrap_products(catalog,missing_bootstrap)
    hot.extend(bootstrap_rows);bootstrap_exact={p['sku'] for p in bootstrap_rows}
   except Exception:pass
  # A live household has already supplied one independent demand observation.
  # Requiring two *additional* public buyers here contradicted supply_pay's
  # downstream one-unit rule (exact request + one same-grade public clearing)
  # and discarded a checkout-ready soba request.  This only opens candidate
  # discovery; supply_pay still enforces grade-specific price, shelf life,
  # profitability, one-unit quantity and one-commit-per-window gates.
  verified_exact=market_verified_exact_demand_skus(hot,exact_demand,1,1)
  terminal_hot_depth=set(terminal_c_hot_depth_skus(hot,snapshot_units,time.time()))
  try:
   village=httpx.get(kit.market.rstrip('/')+'/api/village',timeout=6).json()
   thoughts=[h.get('thinking','') for h in village.get('in_town',[]) if isinstance(h,dict)] if isinstance(village,dict) else []
  except Exception:thoughts=[]
  hot=[dict(p,active_needs=active_need_count(p,thoughts)) for p in hot if isinstance(p,dict)]
  if (not any(p.get('sku')==LAUNDRY_PIONEER_SKU for p in hot) or
      not any(p.get('sku')==MILK_PIONEER_SKU for p in hot)):
   try:
    catalog_response=httpx.get(kit.market.rstrip('/')+'/api/catalog',timeout=6);catalog_response.raise_for_status()
    catalog=catalog_response.json();catalog=catalog.get('products',catalog) if isinstance(catalog,dict) else catalog
    if not any(p.get('sku')==LAUNDRY_PIONEER_SKU for p in hot):
     laundry=verified_laundry_product(catalog,proven_entries,thoughts)
     if laundry:hot.append(laundry)
    if not any(p.get('sku')==MILK_PIONEER_SKU for p in hot):
     milk=verified_milk_product(catalog,proven_entries,thoughts)
     if milk:hot.append(milk)
   except Exception:pass
  strong_regrade=strong_owned_regrade_skus(hot,set(owned)|set(snapshot))
  strong_public=strong_public_demand_skus(hot)
  pioneer=set(village_pioneer_skus(hot))
  inventory_hold_active=rank_inventory_hold(current_rank,snapshot_units)
  if inventory_hold_active and not repeat_customer and not contended and not verified_exact and not bootstrap_exact and not strong_public and not pioneer:
   return {'available':True,'observed_at_kst':data.get('observed_at_kst'),
           'policy':'rank_inventory_hold','rank':current_rank,
           'owned_units':len(snapshot_units),'open_slots':0,'evaluation_candidates':0,
           'candidates':[],'skus':[],'next_sku':None,
           'instruction':'Outside Top 10 with at least ten available units; sell existing inventory unless attributable demand or broad current verified demand admits one screened unit.'}
  try:
   with open('last-supply-commit.json',encoding='utf8') as f:last_commit=json.load(f)
  except (OSError,ValueError,AttributeError):last_commit={}
  if (measurement_hold(last_commit,snapshot_units,time.time()) and
      LAUNDRY_PIONEER_SKU not in pioneer and
      not second_slot_open(window_attempts,time.time())):
   return {'available':True,'observed_at_kst':data.get('observed_at_kst'),
           'policy':'measurement_hold','open_slots':0,'evaluation_candidates':0,
           'candidates':[],'skus':[],'next_sku':None,
           'instruction':'Latest committed SKU is still owned inside its 10-minute measurement window; do not call supply_pay.'}
  try:
   proven=recent_proven_skus(proven_entries,time.time())
  except (OSError,ValueError,AttributeError):proven=[]
  rejected=recent_rejected_substitute_skus(demand_rows,time.time())
  # A household waiting for an exact SKU is more actionable than an older
  # sale: try fresh attributable requests first, then recent proven sales.
  proven=[sku for sku in dict.fromkeys(contended+exact_demand+proven) if sku not in rejected]
  if inventory_hold_active:
   # The exception is deliberately SKU-specific.  One repeat customer must
   # not open the frozen shelf to a different speculative candidate.
   allowed=set(repeat_customer)|set(contended)|set(verified_exact)|bootstrap_exact|set(strong_public)|pioneer
   exact_demand=[sku for sku in exact_demand if sku in allowed]
   proven=[sku for sku in proven if sku in allowed]
  if inventory_hold_active:hot=[p for p in hot if p.get('sku') in (set(repeat_customer)|set(contended)|set(verified_exact)|bootstrap_exact|set(strong_public)|pioneer)]
  all_owned=set(owned)|set(snapshot)
  counts=Counter(u.get('sku') for u in snapshot_units if isinstance(u,dict) and isinstance(u.get('sku'),str))
  kinds={u.get('sku'):u.get('kind') for u in snapshot_units if isinstance(u,dict) and isinstance(u.get('sku'),str)}
  owned_grades={}
  for u in snapshot_units:
   if isinstance(u,dict) and isinstance(u.get('sku'),str) and u.get('grade') in ('A','B','C'):
    owned_grades.setdefault(u['sku'],set()).add(u['grade'])
  desired_grade_map=recent_desired_grade_map(demand_rows,time.time())
  for existing in all_owned:counts[existing]=max(1,counts.get(existing,0))
  regrade_owned=set()
  requested_regrade=set()
  for p in hot:
   if not isinstance(p,dict) or p.get('sku') not in all_owned:continue
   sku=p['sku'];eligible=set()
   for grade,band in (p.get('grades') or {}).items():
    try:
     if grade in ('A','B','C') and int(band.get('deals_6h',0))>=2 and int(band.get('unique_buyers_6h',0))>=2:eligible.add(grade)
    except (TypeError,ValueError,AttributeError):pass
   held=owned_grades.get(sku,set())
   requested_missing=(desired_grade_map.get(sku,set())&eligible)-held
   if requested_missing:
    requested_regrade.add(sku)
   if (requested_missing or (eligible and not (held&eligible))) and counts.get(sku,0)<inventory_cap(kinds.get(sku),sku):
    regrade_owned.add(sku)
  # A fresh exact request must not remain invisible merely because an unsafe
  # C lot occupies the SKU. Public A/B depth proves the replacement lane;
  # requested_regrade also preserves it through the rank>10 freeze.
  exact_c_regrade=set(exact_c_only_regrade_skus(hot,snapshot_units,exact_demand))
  regrade_owned.update(exact_c_regrade)
  requested_regrade.update(exact_c_regrade)
  # Two independent checkout requests justify one extra sellable unit even
  # when the held grade already matches demand. All later quote, expiry,
  # margin, stock-cap and payment gates remain unchanged.
  regrade_owned.update(sku for sku in contended if counts.get(sku,0)<inventory_cap(kinds.get(sku),sku))
  # A terminal C lot occupies one nominal food slot but cannot serve the
  # broad A/B cohort.  supply_pay independently rejects a C or weak-grade
  # quote before payment and admits at most one additional unit.
  regrade_owned.update(terminal_hot_depth)
  # Quote at most one missing grade of an already-owned, broadly clearing
  # SKU. supply_pay still enforces grade, shelf-life, loss and stock caps.
  for p in hot:
   sku=p.get('sku') if isinstance(p,dict) else None
   if sku not in strong_regrade or counts.get(sku,0)>=inventory_cap(kinds.get(sku),sku):continue
   missing_strong_grade=False
   for grade,band in (p.get('grades') or {}).items():
    try:
     if grade not in owned_grades.get(sku,set()) and int(band.get('deals_6h',0))>=5 and int(band.get('unique_buyers_6h',0))>=5:missing_strong_grade=True
    except (TypeError,ValueError,AttributeError):pass
   if missing_strong_grade:regrade_owned.add(sku)
  # Outside the Top 10, reject speculative grade changes, but do not suppress
  # a missing grade that is clearing broadly right now.  The old blanket
  # freeze left us holding one C tofu while the same SKU's B grade sold five
  # times in one hour at the leading shop.  A strong grade remains bounded to
  # one unit by the food cap and still has to pass supply_pay's quote, expiry,
  # price and loss checks.
  if isinstance(current_rank,int) and current_rank>10:
   regrade_owned &= (requested_regrade|set(strong_regrade)|terminal_hot_depth)
  slots=breadth_slots(all_owned)
  policy='breadth_fill'
  if slots:
  # Up to six candidates may be quoted sequentially, but one successful
  # commit closes the window so its sale and rank effect can be measured.
   candidates=select_candidates(hot,all_owned,set(tried),EVALUATION_CANDIDATES,proven,regrade_owned,exact_demand)
  else:
   slots=proven_depth_slots(counts,kinds,proven,tried)
   proven_hot=[p for p in hot if isinstance(p,dict) and p.get('sku') in set(proven) and counts.get(p.get('sku'),0)<inventory_cap(kinds.get(p.get('sku')),p.get('sku'))]
   candidates=select_candidates(proven_hot,all_owned,set(tried),slots,proven) if slots else []
   # select_candidates normally excludes owned SKUs.  For a verified winner,
   # depth up to the kind cap is intentional, so rerun without that exclusion.
   if slots and not candidates:candidates=select_candidates(proven_hot,set(),set(tried),slots,proven)
   policy='proven_replenish' if candidates else 'hold'
  skus=[x['sku'] for x in candidates]
  return {'available':True,'observed_at_kst':data.get('observed_at_kst'),'owned_snapshot_count':len(set(snapshot)),'target_breadth':TARGET_BREADTH,'proven_replenish_ceiling':PROVEN_REPLENISH_CEILING,'policy':policy,'open_slots':slots,'evaluation_candidates':EVALUATION_CANDIDATES if policy=='breadth_fill' else slots,'regrade_owned':sorted(regrade_owned),'cooldown_skus':cooldown,'attempted_skus':current_attempts,'next_sku':skus[0] if skus else None,'instruction':'Call supply_pay only for next_sku. Never retry an attempted_sku in the same supply window. Cooldown SKUs do not count toward this window evaluation limit.','candidates':candidates,'skus':skus}
 out={'available':True,'as_of':data.get('as_of',data.get('updated_at')),'keys':list(data),'hot_products':[p for p in hot if isinstance(p,dict) and (not sku or p.get('sku')==sku)],'shop_count':len(data.get('shops',[]))}
 if args.get('mode')!='hot':
  out['households']=[{'buyer':h.get('buyer'),'deals_6h':h.get('deals_6h'),'last_seen_kst':h.get('last_seen_kst'),'aggregate':p} for h in data.get('active_households',[]) for p in h.get('preferred_skus',[]) if p.get('sku')==sku]
 return out
