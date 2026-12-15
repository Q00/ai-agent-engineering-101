import json,time,re,httpx
from collections import Counter

# Two official-board experiments agree that unsold breadth is harmful:
# 31 -> 36 moved rank 23 -> 27, and 26 -> 30 moved rank 20 -> 22 while nearby
# shops recorded no settlements.  Keep breadth at 26.  A separate one-unit
# replacement lane remains open below 30 only for a sale verified in the last
# 30 minutes; spinach and chwinamul both sold within ten minutes and then drew
# another vegetable request, while the two unproven additions stayed unsold.
TARGET_BREADTH=26
PROVEN_REPLENISH_CEILING=30
EVALUATION_CANDIDATES=6
REJECTION_POLICY_VERSION=2
MAX_COMMITTED_SKUS_PER_WINDOW=1

def active_need_count(product,thoughts):
 text=str(product.get('name',''))+' '+str(product.get('category',''))
 mapping=(
  (('계란',),('계란','달걀')), (('두부',),('두부','순두부','연두부')),
  (('요거트',),('요거트','유제품')), (('취나물','시금치','쌈채소','부추','콩나물'),('채소','나물','반찬','샐러드')),
  (('쌀','현미','백미'),('쌀','밥','곡물')), (('고등어','가자미','생선'),('생선','고등어','가자미','해산물')),
  (('삼겹살','고기','육류'),('고기','삼겹살','돼지고기')), (('감귤','사과','과일'),('과일','감귤','사과')),
  (('김치',),('김치',)), (('생수','샘물'),('생수','물')), (('둥글레차','차'),('차','둥글레')),
  (('커피',),('커피','드립백','원두')), (('티슈','크리넥스','화장지'),('티슈','휴지','화장지')),
  (('과자','스낵'),('과자','간식','스낵')), (('냉장고','냉동고'),('냉장고','냉동고')),
 )
 needs=[]
 for item_terms,need_terms in mapping:
  if any(x in text for x in item_terms):needs.extend(need_terms)
 return sum(1 for thought in thoughts if any(term in str(thought) for term in needs)) if needs else 0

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

def inventory_cap(kind):
 return 2 if kind=='food' else 3

def proven_depth_slots(counts,kinds,proven,tried=(),ceiling=PROVEN_REPLENISH_CEILING):
 try:
  if sum(max(0,int(n)) for n in counts.values())>=int(ceiling):return 0
 except (TypeError,ValueError,AttributeError):return 0
 distinct=sum(1 for n in counts.values() if n>0)
 slots=0
 for sku in proven:
  if sku in set(tried):continue
  count=int(counts.get(sku,0));cap=inventory_cap(kinds.get(sku))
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
  if source not in ('direct_a2a','direct_a2a_inferred') and not source.startswith('forum:'):continue
  try:stamp=float(e.get('observed_at',e.get('ts')));age=float(now)-stamp
  except (TypeError,ValueError):continue
  # A household's exact SKU request is much stronger than broad forum chatter,
  # but supply opens only three minutes in each twenty-minute slot. A one-hour
  # horizon routinely discarded real requests before a safe quote appeared.
  # Keep direct demand for three hours; supply_pay still admits only one unit
  # through the grade, shelf-life, loss and idempotency gates.
  max_age=10800 if source in ('direct_a2a','direct_a2a_inferred') else 1800
  if 0<=age<=max_age:latest[e['sku']]=max(latest.get(e['sku'],0),stamp)
 return [sku for sku,_ in sorted(latest.items(),key=lambda x:x[1],reverse=True)]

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

def select_candidates(products,owned,tried=(),limit=6,proven=(),regrade_owned=(),exact=()):
 # An owned low grade must not hide current demand for a better grade of the
 # same SKU.  supply_pay validates the quoted grade and refuses a weak repeat.
 excluded=(set(owned)-set(regrade_owned))|set(tried)
 proven_order={sku:len(proven)-i for i,sku in enumerate(dict.fromkeys(proven))}
 proven=set(proven);regrade_owned=set(regrade_owned);exact=set(exact)
 out=[]
 ordered=sorted(
  (p for p in products if isinstance(p,dict)),
  # While breadth is still below target, a new demanded SKU creates a new
  # reason for households to visit us.  A better grade of something already
  # on the shelf only improves an existing reason.  Keep a recent proven
  # private sale/direct request first, then prefer genuinely new SKUs over
  # unproven regrades.  This prevents every window being consumed by grade
  # replacement while the shop is still much narrower than leading shops.
  key=lambda p:(1 if p.get('sku') in exact else 0,
                1 if p.get('sku') in proven else 0,proven_order.get(p.get('sku'),0),
                1 if int(p.get('deals_1h',0))>=5 and int(p.get('unique_buyers_6h',0))>=30 else 0,
                0 if p.get('sku') in regrade_owned else 1,int(p.get('active_needs',0)),
                int(p.get('deals_1h',0)),int(p.get('deals_6h',0)),int(p.get('unique_buyers_6h',0))),
  reverse=True) if isinstance(products,list) else []
 for p in ordered:
  if not isinstance(p,dict) or p.get('sku') in excluded:continue
  try:
   is_proven=p.get('sku') in proven
   is_exact=p.get('sku') in exact
   current_need=int(p.get('active_needs',0))
   if not is_exact and ((not is_proven and current_need<5 and int(p.get('deals_1h',0))<1 and int(p.get('deals_6h',0))<5) or int(p.get('deals_6h',0))<3 or int(p.get('unique_buyers_6h',0))<3):continue
  except (TypeError,ValueError):continue
  grades=p.get('grades',{})
  eligible=[]
  for grade,band in grades.items() if isinstance(grades,dict) else []:
   try:
    recent_grade=int(band.get('deals_6h',0))>=2 and int(band.get('unique_buyers_6h',0))>=2
    attributable_grade=is_exact and int(band.get('public_deals',0))>=1 and type(band.get('price_p25')) in (int,float)
    if grade in ('A','B','C') and (recent_grade or attributable_grade):eligible.append(grade)
   except (TypeError,ValueError,AttributeError):pass
  if not eligible:continue
  out.append({'sku':p.get('sku'),'name':p.get('name'),'active_needs':int(p.get('active_needs',0)),'deals_1h':p.get('deals_1h'),'deals_6h':p.get('deals_6h'),'unique_buyers_6h':p.get('unique_buyers_6h'),'eligible_grades':eligible,'proven_private_sale':is_proven})
  if len(out)>=limit:break
 return out

def candidate_request(args):
 return isinstance(args,dict) and (args.get('mode') in ('candidates','next') or (not args.get('mode') and not args.get('sku')))

def run(args,kit):
 try:
  with open('public-ledger-intel.json',encoding='utf8') as f: data=json.load(f)
 except (OSError,ValueError): return {'available':False}
 sku=args.get('sku'); hot=data.get('hot_products',[])
 if isinstance(hot,dict): hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
 if not isinstance(hot,list): hot=[]
 if args.get('mode')=='test_candidates':
  return {'candidates':select_candidates(args.get('products',[]),set(args.get('owned',[])),set(args.get('tried',[])),args.get('limit',6),args.get('proven',[]),args.get('regrade_owned',[]),args.get('exact',[]))}
 if args.get('mode')=='test_candidate_request':return {'candidate':candidate_request(args.get('request',{}))}
 if args.get('mode')=='test_committed_window':return {'committed':committed_current_window(args.get('state',{}),args.get('now',0))}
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
 if args.get('mode')=='test_proven':return {'skus':recent_proven_skus(args.get('entries',[]),args.get('now',0))}
 if args.get('mode')=='test_exact_demand':return {'skus':recent_exact_demand_skus(args.get('entries',[]),args.get('now',0))}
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
   with open('proven-sale-prices.json',encoding='utf8') as f:proven=recent_proven_skus((json.load(f).get('entries') or []),time.time())
  except (OSError,ValueError,AttributeError):proven=[]
  try:
   with open('demand.jsonl',encoding='utf8') as f:demand_rows=[json.loads(x) for x in f if x.strip()]
  except (OSError,ValueError,AttributeError):demand_rows=[]
  exact_demand=recent_exact_demand_skus(demand_rows,time.time())
  rejected=recent_rejected_substitute_skus(demand_rows,time.time())
  # A household waiting for an exact SKU is more actionable than an older
  # sale: try fresh attributable requests first, then recent proven sales.
  proven=[sku for sku in dict.fromkeys(exact_demand+proven) if sku not in rejected]
  try:
   village=httpx.get(kit.market.rstrip('/')+'/api/village',timeout=6).json()
   thoughts=[h.get('thinking','') for h in village.get('in_town',[]) if isinstance(h,dict)] if isinstance(village,dict) else []
  except Exception:thoughts=[]
  hot=[dict(p,active_needs=active_need_count(p,thoughts)) for p in hot if isinstance(p,dict)]
  all_owned=set(owned)|set(snapshot)
  counts=Counter(u.get('sku') for u in snapshot_units if isinstance(u,dict) and isinstance(u.get('sku'),str))
  kinds={u.get('sku'):u.get('kind') for u in snapshot_units if isinstance(u,dict) and isinstance(u.get('sku'),str)}
  owned_grades={}
  for u in snapshot_units:
   if isinstance(u,dict) and isinstance(u.get('sku'),str) and u.get('grade') in ('A','B','C'):
    owned_grades.setdefault(u['sku'],set()).add(u['grade'])
  for existing in all_owned:counts[existing]=max(1,counts.get(existing,0))
  regrade_owned=set()
  for p in hot:
   if not isinstance(p,dict) or p.get('sku') not in all_owned:continue
   sku=p['sku'];eligible=set()
   for grade,band in (p.get('grades') or {}).items():
    try:
     if grade in ('A','B','C') and int(band.get('deals_6h',0))>=2 and int(band.get('unique_buyers_6h',0))>=2:eligible.add(grade)
    except (TypeError,ValueError,AttributeError):pass
   if eligible and not (owned_grades.get(sku,set())&eligible) and counts.get(sku,0)<inventory_cap(kinds.get(sku)):
    regrade_owned.add(sku)
  slots=breadth_slots(all_owned)
  policy='breadth_fill'
  if slots:
  # Up to six candidates may be quoted sequentially, but one successful
  # commit closes the window so its sale and rank effect can be measured.
   candidates=select_candidates(hot,all_owned,set(tried),EVALUATION_CANDIDATES,proven,regrade_owned,exact_demand)
  else:
   slots=proven_depth_slots(counts,kinds,proven,tried)
   proven_hot=[p for p in hot if isinstance(p,dict) and p.get('sku') in set(proven) and counts.get(p.get('sku'),0)<inventory_cap(kinds.get(p.get('sku')))]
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
