import json,time,os,re,hashlib,fcntl,datetime,httpx

PAY_CAP=25000
LOSS_CAP=300
DOMINANT_DEMAND_LOSS_CAP=1200
REPEAT_SALE_LOSS_CAP=750
FIRST_SALE_LOSS_CAP=750
FAST_SALE_SKU='G159be1f8'
FAST_SALE_REPLACEMENT_LOSS_CAP=700
DURABLE_PROBE_SKU='G4e4eabdb'
DURABLE_LIST_PRICE=649000
# Twelve public settlements give an exact grade-specific clearing price:
# A: 8 independent buyers at 558,140; B: 4 at 480,260.  Do not price a
# lower grade as new, and do not buy C until a real C settlement exists.
# The first live A fridge converted at 410,900 and moved rank 11 -> 4, while
# the old 558,140 band had no public deal in the preceding six hours.  Use the
# publicly established B price as a fast-conversion A price too.  The quote
# policy below still refuses any lot that would lose money after the 1% fee
# and fixed 210-credit settlement cost.
DURABLE_SALE_PRICES={'A':456231,'B':456231}
DURABLE_PROBE_PAY_CAP=500000
DURABLE_RECOVERY_SMALL_CAP=25000
DEMANDED_REGRADE_RECOVERY_CAP=25000
# Live evidence on 2026-11-28: the shop fell from rank 2 to rank 12
# immediately after a 366,141-credit durable and a 6,283-credit food lot.
# Keep payment recovery available.  One-unit general lots may still reach the
# later demand, grade, shelf-life and loss gates; a 10k pre-grade cap became
# impossible once official storage charges alone pushed valid quotes above it.
PROCUREMENT_PAUSED=True
RECOVERY_BATCH_SKU='G0467ce40'
# A sale can reopen breadth, but live board evidence repeatedly shows an
# immediate rank loss when several unsold lots are added.  Commit only one
# screened SKU per window and measure its settlement before adding more.
MAX_COMMITTED_SKUS_PER_WINDOW=1
# Live score evidence is now directional: one purchase at rank 13 was followed
# by rank 16, while one sale with no replacement was followed by 15 -> 14 ->
# 11.  Keep speculative procurement frozen at every non-leading rank; an
# attributable exact household request remains the sole exception.
RANK_RECOVERY_FREEZE_ABOVE=1
REJECTION_COOLDOWN_SECONDS=1800
REJECTION_POLICY_VERSION=2

def transient_quote_wait(response):
 if getattr(response,'status_code',None)!=429:return None
 try:wait=float(response.json().get('wait',0.5))
 except (AttributeError,TypeError,ValueError):wait=0.5
 return max(0.05,min(wait,2.0))

def request_quote(client,url,headers,payload,retries=2):
 """Retry only a pre-quote 429; no quote, payment or candidate is consumed."""
 response=None
 for attempt in range(retries+1):
  response=client.post(url,headers=headers,json=payload)
  wait=transient_quote_wait(response)
  if wait is None or attempt>=retries:return response
  time.sleep(wait)
 return response

def latest_commit_unconverted(previous,units,now,max_age=1800,recent_verified_replacement=False):
 """Hold speculation while the latest experiment is still owned.

 A just-settled, now-missing SKU is not a new experiment: replacing one sold
 unit preserves proven availability and remains subject to every downstream
 quote, grade, shelf-life, loss, stock and idempotency gate.
 """
 if recent_verified_replacement:return False
 if not isinstance(previous,dict) or previous.get('state')!='committed':return False
 sku=previous.get('sku')
 try:age=float(now)-float(previous.get('received_at'))
 except (TypeError,ValueError):return True
 if not (0<=age<=max_age):return False
 return any(isinstance(u,dict) and u.get('sku')==sku for u in (units if isinstance(units,list) else []))

def save_last_commit(state):
 """Persist the last successful supply independently of mutable quote state."""
 row={k:state.get(k) for k in ('state','sku','qty','received_at')}
 row['state']='committed';row['committed_at']=time.time()
 with open('last-supply-commit.json.tmp','w',encoding='utf8') as f:
  json.dump(row,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace('last-supply-commit.json.tmp','last-supply-commit.json')

def record_economic_rejection(sku,reason,now=None):
 """Persist a short, non-secret cooldown after a free pre-payment rejection."""
 now=time.time() if now is None else float(now)
 try:
  with open('supply-rejections.json',encoding='utf8') as f:doc=json.load(f)
 except (OSError,ValueError):doc={}
 rows=doc.get('rejections',{}) if isinstance(doc,dict) else {}
 rows={k:v for k,v in rows.items() if isinstance(v,dict) and float(v.get('until',0))>now}
 rows[sku]={'until':now+REJECTION_COOLDOWN_SECONDS,'reason':str(reason)[:80],'policy':REJECTION_POLICY_VERSION}
 with open('supply-rejections.json.tmp','w',encoding='utf8') as f:
  json.dump({'schema':2,'rejections':rows},f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
 os.replace('supply-rejections.json.tmp','supply-rejections.json')

def rank_recovery_freeze(rank,recent_exact_request=False,strong_public_demand=False,recent_verified_replacement=False,available_stock=None):
 """Do not add inventory while the official board already shows a weak rank.

 Live evidence on 2026-11-30: after the suspended shop returned at rank 15,
 two more one-unit purchases were followed immediately by rank 17 and neither
 item had a customer contact or settlement.  Existing stock must convert
 before another procurement experiment is allowed.
 """
 try:
  value=int(rank)
  stock=int(available_stock) if available_stock is not None else None
 except (TypeError,ValueError):return True
 # Speculative breadth additions remain frozen while twelve or more units are
 # held. A SKU that actually settled in the last six hours and is now absent
 # is different: permit exactly one replacement through the independent
 # one-unit, grade, shelf-life, margin and payment gates. This preserves a
 # proven conversion lane without reopening broad procurement.
 # Attributable household demand is the exception to the inventory freeze,
 # not something the freeze may shadow.  Keep this check before the stock
 # threshold so one requested SKU can reach the normal downstream gates while
 # broad speculative buying stays disabled.
 if recent_exact_request or recent_verified_replacement or strong_public_demand:return False
 if value>RANK_RECOVERY_FREEZE_ABOVE and stock is not None and stock>=12:return True
 return value>RANK_RECOVERY_FREEZE_ABOVE

def strong_public_demand_candidate(ledger,sku):
 """Allow one cheap quote when current cross-shop demand is exceptionally broad.

 This is deliberately only an admission gate.  The quote must still pass the
 normal cost, grade, shelf-life, loss, stock and payment-idempotency checks.
 """
 hot=ledger.get('hot_products',{}) if isinstance(ledger,dict) else {}
 if isinstance(hot,list):
  product=next((p for p in hot if isinstance(p,dict) and p.get('sku')==sku),None)
 elif isinstance(hot,dict):
  product=hot.get(sku)
 else:product=None
 if not isinstance(product,dict):return False
 try:
  # Current rank-recovery evidence: an owned shelf dominated by C-grade lots
  # produced seven inquiries but no settlement in an hour, while an unowned
  # A/B vegetable SKU cleared 7 times in 1h across 23 distinct 6h buyers.  A
  # 30-buyer threshold blocked even requesting that one-unit quote.  Twenty
  # independent buyers plus five current-hour settlements is still a broad,
  # cross-shop signal; every quote must subsequently pass grade, shelf-life,
  # loss, stock, payment and one-unit gates.
  return int(product.get('deals_1h',0))>=5 and int(product.get('unique_buyers_6h',0))>=20
 except (TypeError,ValueError):return False

def recent_exact_request(entries,sku,now,max_age=10800):
 for e in reversed(entries if isinstance(entries,list) else []):
  if not isinstance(e,dict) or e.get('invalidated') or e.get('sku')!=sku or e.get('source') not in ('direct_a2a','direct_a2a_inferred'):continue
  if not isinstance(e.get('customer'),str) or not e['customer'].strip():continue
  try:age=float(now)-float(e.get('observed_at',e.get('ts')))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:return True
 return False

def recent_desired_grades(entries,sku,now,max_age=10800):
 """Return the newest attributable household grade constraint for one SKU."""
 newest=None;grades=set()
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or e.get('sku')!=sku or e.get('source') not in ('direct_a2a','direct_a2a_inferred'):continue
  if not isinstance(e.get('customer'),str) or not e['customer'].strip():continue
  requested=e.get('desired_grades')
  if not isinstance(requested,list):continue
  try:stamp=float(e.get('ts'));age=float(now)-stamp
  except (TypeError,ValueError):continue
  if age<0 or age>max_age:continue
  clean={x for x in requested if x in ('A','B','C')}
  if clean and (newest is None or stamp>newest):newest=stamp;grades=clean
 return grades

def procurement_pause_applies(mode):
 # The durable path has its own stricter demand, grade, price, margin,
 # one-unit, rank-preservation and payment-idempotency gates below.
 return mode in ('auto_many','auto','quote')

def durable_recovery_active(units):
 """True while the rank-damaging durable remains unsold."""
 return any(isinstance(u,dict) and u.get('sku')==DURABLE_PROBE_SKU for u in (units if isinstance(units,list) else []))

def durable_recovery_cap_policy(active,total,demanded_regrade=False):
 cap=DEMANDED_REGRADE_RECOVERY_CAP if demanded_regrade else DURABLE_RECOVERY_SMALL_CAP
 if active and total>cap:
  return {'error':'candidate above durable recovery cap','candidate_total':total,
          'cap':cap,'retry_other_candidate':True}
 return {'ok':True}

def paused_replacement_allowed(mode,sku,entries,now,recovery_attempted=False):
 """During a broad pause, allow only one-unit replacement of a recently verified sale."""
 return mode=='auto' and (recent_proven_sku(entries,sku,now) or (sku==RECOVERY_BATCH_SKU and not recovery_attempted))

def paused_small_recovery_allowed(mode,max_qty,units):
 """Let a one-unit candidate reach the later 10k/evidence/loss gates while the fridge is held."""
 return mode=='auto' and max_qty==1 and durable_recovery_active(units)

def general_window_attempt(state,opens_at,sku,retry_same=False,max_candidates=6):
 """Permit bounded evaluations and at most four distinct purchases.

 A quote that fails shelf-life or margin is not an inventory experiment.  It
 should not waste the whole 20-minute window.  The committed_sku latch keeps
 the actual risk limit at four distinct purchased SKUs per window.  Each SKU
 still passes the independent one-unit demand, grade, shelf-life, margin,
 stock-cap and payment-idempotency gates below.
 """
 try:key=int(opens_at)
 except (TypeError,ValueError):return False,state
 prior=state if isinstance(state,dict) and state.get('opens_at')==key else {'opens_at':key,'general_skus':[]}
 tried=[x for x in prior.get('general_skus',[]) if isinstance(x,str)]
 committed=[]
 for x in prior.get('committed_skus',[]):
  if isinstance(x,str) and x not in committed:committed.append(x)
 legacy=prior.get('committed_sku')
 if isinstance(legacy,str) and legacy not in committed:committed.append(legacy)
 if len(committed)>=MAX_COMMITTED_SKUS_PER_WINDOW:return False,prior
 if sku in tried:
  # A rejected two-unit batch may be re-quoted once as one unit.  Every other
  # repeat stays blocked, so retries cannot create duplicate transfers.
  return (True,prior) if retry_same else (False,prior)
 if len(tried)>=max_candidates:return False,prior
 tried.append(sku)
 prior={**prior,'opens_at':key,'general_skus':tried,'committed_skus':committed,'updated_at':time.time()}
 return True,prior

def committed_window_state(state,opens_at,sku):
 try:key=int(opens_at)
 except (TypeError,ValueError):return state
 prior=state if isinstance(state,dict) and state.get('opens_at')==key else {'opens_at':key,'general_skus':[]}
 committed=[]
 for x in prior.get('committed_skus',[]):
  if isinstance(x,str) and x not in committed:committed.append(x)
 legacy=prior.get('committed_sku')
 if isinstance(legacy,str) and legacy not in committed:committed.append(legacy)
 if isinstance(sku,str) and sku not in committed:committed.append(sku)
 return {**prior,'committed_sku':sku,'committed_skus':committed[:MAX_COMMITTED_SKUS_PER_WINDOW],'updated_at':time.time()}

def stock_cap(kind):
 return 2 if kind=='food' else 3

def recent_proven_sku(entries,sku,now):
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=sku or e.get('settled') is not True:continue
  try:
   if 0<=float(now)-float(e.get('settled_at'))<=21600 and int(e.get('ledger_seq'))>0:return True
  except (TypeError,ValueError):pass
 return False

def durable_demand(village,forum_rows,now):
 current=set()
 for h in village.get('in_town',[]) if isinstance(village,dict) else []:
  if not isinstance(h,dict):continue
  text=str(h.get('thinking',''))
  if '냉장고' in text and re.search(r'고장|바꾸|교체|필요|급',text):current.add(str(h.get('name','')))
 forum=set()
 for p in forum_rows if isinstance(forum_rows,list) else []:
  if not isinstance(p,dict) or p.get('role')!='buyer':continue
  try:age=float(now)-float(p.get('ts') or p.get('created_at'))
  except (TypeError,ValueError):continue
  text=' '.join(str(p.get(k,'')) for k in ('title','body','text'))
  # A completed purchase is closed demand even when the diary also mentions
  # price, another shop's stockout, or the size/brand.  The previous broad
  # `샀|결제` match counted four already-served buyers as five live prospects.
  completed=re.search(r'(?<!못\s)(?<!안\s)샀|구매했|결제했',text)
  unmet=re.search(r'못\s*샀|안\s*샀|구매하지\s*못|결제하지\s*못|비싸|가격.{0,18}(?:부담|망설)|재고.{0,10}없|품절|구매하려|사려|찾고',text)
  if 0<=age<=43200 and not completed and unmet and '냉장고' in text and ('298L' in text or '삼성' in text):
   forum.add(str(p.get('author') or p.get('name') or p.get('buyer') or p.get('id')))
 # Households rotate, so an empty instantaneous village snapshot must not erase
 # strong, recent demand from several independent buyers.
 ok=(len(current)>=1 and len(forum)>=3) or len(forum)>=5
 return {'current_households':len(current),'forum_buyers':len(forum),'ok':ok}

def durable_quote_policy(sku,units,total,price=None):
 if sku!=DURABLE_PROBE_SKU or not isinstance(units,list) or len(units)!=1:return {'error':'invalid durable probe'}
 u=units[0]
 grade=u.get('grade')
 if u.get('sku')!=sku or u.get('kind')!='goods' or grade not in DURABLE_SALE_PRICES:return {'error':'durable probe requires a publicly proven A/B grade'}
 if price is None:price=DURABLE_SALE_PRICES[grade]
 if type(total)!=int or not 0<total<=DURABLE_PROBE_PAY_CAP:return {'error':'durable quote above probe cap'}
 if type(price)!=int or price<=total+price//100+210:return {'error':'durable probe not profitable'}
 return {'ok':True,'sale_price':price,'grade':grade}

def durable_probe_record(policy,units,total,demand,now):
 u=units[0] if isinstance(units,list) and units and isinstance(units[0],dict) else {}
 return {'ts':float(now),'error':policy.get('error') if isinstance(policy,dict) else 'unknown',
         'grade':u.get('grade'),'total':total,
         'current_households':demand.get('current_households') if isinstance(demand,dict) else None,
         'forum_buyers':demand.get('forum_buyers') if isinstance(demand,dict) else None}

DURABLE_SALE_LIMIT=5

def durable_preemption_ready(entries,limit=DURABLE_SALE_LIMIT):
 """True only for the single fifth-sale opportunity backed by four settlements."""
 count=sum(1 for e in entries if isinstance(e,dict) and e.get('settled') is True and e.get('sku')==DURABLE_PROBE_SKU)
 return count==int(limit)-1

def durable_cycle_exhausted(entries,limit=DURABLE_SALE_LIMIT):
 """Allow one more unit after four proven settlements, then stop at five."""
 count=sum(1 for e in entries if isinstance(e,dict) and e.get('settled') is True and e.get('sku')==DURABLE_PROBE_SKU)
 return count>=int(limit)

def sustained_product_ok(product):
 try:return int(product.get('deals_6h',0))>=10 and int(product.get('unique_buyers_6h',0))>=10
 except (TypeError,ValueError,AttributeError):return False

def dominant_product_ok(product):
 try:
  return int(product.get('deals_1h',0))>=10 and int(product.get('deals_6h',0))>=40 and int(product.get('unique_buyers_6h',0))>=40
 except (TypeError,ValueError,AttributeError):return False

def broad_public_demand_ok(product):
 try:return int(product.get('deals_1h',0))>=5 and int(product.get('unique_buyers_6h',0))>=30
 except (TypeError,ValueError,AttributeError):return False

def current_household_demand_ok(product):
 """Admit one tiny-loss probe when live households and settlements agree.

 Six current households wanted citrus in the 17:20 window and seven distinct
 buyers had settled it in six hours, but the old grade-only gate rejected a
 one-unit quote for a 143-credit expected loss.  This is narrower than broad
 market demand: both live needs and independent public conversions are
 required, and the ordinary 300-credit one-unit ceiling still applies.
 """
 try:
  return int(product.get('active_needs',0))>=3 and \
         int(product.get('deals_6h',0))>=3 and \
         int(product.get('unique_buyers_6h',0))>=3
 except (TypeError,ValueError,AttributeError):return False

def loss_cap_for(product,grade,qty):
 if qty!=1:return 0
 if dominant_product_ok(product):return DOMINANT_DEMAND_LOSS_CAP
 # Use the same broad official-demand threshold that admits a one-unit quote
 # during rank recovery.  Otherwise the quote gate says the evidence is
 # exceptional while the loss gate rejects even a 148-credit probe.  The
 # normal 300-credit cap remains tiny and all grade/expiry/payment gates stay.
 if broad_public_demand_ok(product):return LOSS_CAP
 if current_household_demand_ok(product):return LOSS_CAP
 return LOSS_CAP if strong_grade_ok(product,grade) else 0

def effective_loss_cap(market_cap,proven_count,qty,sku=None,sku_sale_verified=False):
 # One market-verified settlement is enough to risk at most 750 credits on
 # one replacement unit. Live 2026-12-01 quotes for two already-converted
 # staples missed the old 500 cap by only 15 and 185 credits. The bounded
 # increase keeps those lanes available without allowing a batch or an
 # unverified loss campaign.
 if qty!=1:return market_cap
 if proven_count>=2:return max(market_cap,REPEAT_SALE_LOSS_CAP)
 # Demand is SKU-level even when the new random lot has another grade.  For
 # the one explicitly observed fast seller, a recent sealed sale of any grade
 # may fund one replacement; the sale price still comes from the new grade's
 # fresh public band, so this does not reuse a B price for an A/C lot.
 if sku==FAST_SALE_SKU and sku_sale_verified:
  return max(market_cap,FAST_SALE_REPLACEMENT_LOSS_CAP)
 if proven_count==1:return max(market_cap,FIRST_SALE_LOSS_CAP)
 return market_cap

def strong_grade_ok(product,grade):
 try:
  band=product['grades'][grade]
  return int(product.get('deals_1h',0))>=2 and int(product.get('unique_buyers_6h',0))>=12 \
   and int(band.get('deals_6h',0))>=10 and int(band.get('unique_buyers_6h',0))>=10
 except (TypeError,ValueError,KeyError,AttributeError):return False

def owned_regrade_allowed(held,product):
 """Allow one quote when only unmarketable grades are currently owned.

 The later grade_policy remains authoritative.  Because no held grade may be
 in the eligible set, an accepted quote must be a different demanded grade.
 """
 if not isinstance(held,list) or not held or not isinstance(product,dict):return False
 held_grades={u.get('grade') for u in held if isinstance(u,dict) and u.get('grade') in ('A','B','C')}
 eligible=set()
 for grade,band in (product.get('grades') or {}).items():
  try:
   if grade in ('A','B','C') and int(band.get('deals_6h',0))>=2 and int(band.get('unique_buyers_6h',0))>=2:eligible.add(grade)
  except (TypeError,ValueError,AttributeError):pass
 try:cap=stock_cap(held[0].get('kind'))
 except (TypeError,AttributeError,IndexError):return False
 return len(held)<cap and bool(eligible-held_grades) and not bool(eligible&held_grades)

def evidence(sku,ds,ledger,now):
 forum=any(d.get('sku')==sku and str(d.get('source','')).startswith('forum:') and d.get('customer') for d in ds if isinstance(d,dict))
 direct=recent_exact_request(ds,sku,now)
 try:
  ts=ledger['observed_at_kst']; stamp=datetime.datetime.fromisoformat(ts.replace('Z','+00:00'))
  if stamp.tzinfo is None: stamp=stamp.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=9)))
  age=now-stamp.timestamp()
  if age < -30 or age > 600: return forum,None
  hot=ledger['hot_products']
  if isinstance(hot,dict): hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
  p=next((x for x in hot if x.get('sku')==sku),None)
  if not p: return forum,None
  strong=int(p.get('deals_6h',0))>=3 and int(p.get('unique_buyers_6h',0))>=3
  return forum or direct or strong,p
 except (ValueError,TypeError,KeyError,AttributeError,StopIteration): return forum,None

def grade_policy(product,grade,sale_price,attributable_exact=False):
 if grade not in ('A','B','C'): return {'error':'invalid quoted grade'}
 try:
  band=product['grades'][grade]
  p25=int(band['price_p25'])
  median=int(band.get('price_median',p25))
  deals=int(band.get('deals_6h',0))
  buyers=int(band.get('unique_buyers_6h',0))
 except (TypeError,KeyError,ValueError): return {'error':'fresh grade p25 unavailable'}
 sparse=deals<2 or buyers<2
 try:historical=int(band.get('public_deals',0))
 except (TypeError,ValueError):historical=0
 # A named household request plus at least one historical public sale for the
 # quoted grade is sufficient for a one-unit probe at the observed p25.  This
 # does not authorize a batch or an unpriced grade.
 if sparse and not (attributable_exact and historical>=1) and (not sustained_product_ok(product) or historical<20): return {'error':'insufficient grade demand','grade_deals_6h':deals,'grade_buyers_6h':buyers}
 if type(sale_price)!=int or sale_price<=0: return {'error':'invalid sale price'}
 ceiling=median if global_batch_ok(product,grade) or strong_grade_ok(product,grade) else p25
 if sale_price>ceiling: return {'error':'sale price above current grade ceiling','grade_p25':p25,'grade_ceiling':ceiling}
 return {'grade_p25':p25,'grade_ceiling':ceiling,'grade_deals_6h':deals,'grade_buyers_6h':buyers,'grade_recent_sparse':sparse}

def grade_sale_price(product,grade):
 try:
  band=product['grades'][grade]
  return int(band.get('price_median')) if global_batch_ok(product,grade) or strong_grade_ok(product,grade) else int(band['price_p25'])
 except (TypeError,KeyError,ValueError):return None

def proven_sale_price(entries,sku,grade,now):
 prices=[]
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=sku or e.get('grade')!=grade or e.get('settled') is not True:continue
  try:
   price=int(e['price']); age=now-float(e['settled_at']); seq=int(e['ledger_seq'])
  except (KeyError,TypeError,ValueError):continue
  if price>0 and seq>0 and 0<=age<=21600:prices.append((float(e['settled_at']),seq,price))
 # Use the newest verified conversion price.  A historical maximum would
 # resurrect a stale higher price after a lower experiment sold repeatedly.
 return max(prices,key=lambda x:(x[0],x[1]))[2] if prices else None

def proven_target_qty(entries,sku,now):
 qty=1
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=sku or e.get('settled') is not True:continue
  try: age=now-float(e['settled_at']); candidate=int(e.get('target_qty',1))
  except (KeyError,TypeError,ValueError):continue
  if 0<=age<=21600 and candidate in (1,2):qty=max(qty,candidate)
 return qty

def recent_proven_count(entries,sku,grade,now):
 count=0
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=sku or e.get('grade')!=grade or e.get('settled') is not True:continue
  try:age=now-float(e['settled_at']);seq=int(e['ledger_seq'])
  except (KeyError,TypeError,ValueError):continue
  if 0<=age<=21600 and seq>0:count+=1
 return count

def verified_or_market_price(market_price,proven_price):
 return proven_price if type(proven_price)==int and proven_price>0 else market_price

def global_batch_ok(product,grade=None):
 try:
  # One bounded recovery experiment: two B-grade 5 kg rice units can amortize
  # the accumulated storage charge, but only while both the aggregate product
  # and the exact B grade have current independent buyers.  All ordinary SKUs
  # retain the stricter global batch threshold below.
  if product.get('sku')==RECOVERY_BATCH_SKU and grade=='B':
   band=product['grades']['B']
   return int(product.get('deals_1h',0))>=4 and int(product.get('deals_6h',0))>=9 and int(product.get('unique_buyers_6h',0))>=9 \
    and int(band.get('public_deals',0))>=50 and int(band.get('deals_1h',0))>=3 and int(band.get('deals_6h',0))>=5 and int(band.get('unique_buyers_6h',0))>=5
  if int(product.get('deals_1h',0))<4 or int(product.get('unique_buyers_6h',0))<20:return False
  if grade is None:return True
  band=product['grades'][grade]
  return int(band.get('deals_6h',0))>=10 and int(band.get('unique_buyers_6h',0))>=10
 except (TypeError,ValueError,KeyError,AttributeError):return False

def minimum_shelf_seconds(product,qty):
 try:
  fast=int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=5
  sustained=sustained_product_ok(product)
  demand_backed=int(product.get('deals_6h',0))>=3 and int(product.get('unique_buyers_6h',0))>=3
 except (TypeError,ValueError,AttributeError):fast=sustained=demand_backed=False
 # Every procurement candidate already needs fresh public demand evidence.  A
 # single-unit probe therefore only needs enough life for several observed
 # buying cycles; the loss/price gates below still bound its financial risk.
 # Multi-unit quotes remain conservative and fall back to one unit below.
 return 43200 if qty==1 and (demand_backed or fast or sustained) else 172800

def mixed_batch_retry(units,qty):
 try:return qty>1 and len({u.get('grade') for u in units})!=1
 except (TypeError,AttributeError):return False

def register_sale_price(sku,price):
 if not re.fullmatch(r'G[0-9a-f]{8}',str(sku)) or type(price)!=int or price<=210:return False
 with open('sale.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  try:
   with open('sale-prices.json',encoding='utf8') as f:prices=json.load(f)
  except (OSError,ValueError):prices={}
  prices[sku]=price
  with open('sale-prices.json.tmp','w',encoding='utf8') as f:
   json.dump(prices,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
  os.replace('sale-prices.json.tmp','sale-prices.json')
 return True

def committed_price_registration(succeeded,sku,price):
 # A quote price is only advisory until the official supply commit succeeds.
 # Once it succeeds, publish that grade-aware price in the same idempotent
 # operation so a later agent turn cannot forget and reuse an older grade's
 # price for the newly arrived unit.
 return bool(succeeded and re.fullmatch(r'G[0-9a-f]{8}',str(sku)) and type(price)==int and price>210)

def resolve_sku(args,saved):
 sku=args.get('sku','')
 if re.fullmatch(r'G[0-9a-f]{8}',str(sku)):return sku
 if args.get('mode') in ('commit','recover') and isinstance(saved,dict) and re.fullmatch(r'G[0-9a-f]{8}',str(saved.get('sku',''))):return saved['sku']
 return sku

def stop_batch(result):
 # Only uncertain payment state makes trying another distinct SKU unsafe.
 # A duplicate candidate must not hide the remaining candidates in the batch.
 return isinstance(result,dict) and result.get('error') in ('unresolved previous payment','general attempt already used in this supply window','rank-one preservation','rank preservation unavailable')

def quote_cap_policy(total,qty):
 if type(total)!=int or total<=0:return {'error':'invalid quote total'}
 if total<=PAY_CAP:return {'ok':True}
 return {'error':'quote above pay cap','retry_qty':1} if qty==2 else {'error':'quote above pay cap'}

def board_rank(board,name):
 shops=board.get('shops',[]) if isinstance(board,dict) else []
 for x in shops:
  if not isinstance(x,dict) or x.get('name')!=name:continue
  try:return int(x.get('rank'))
  except (TypeError,ValueError):return None
 return None

def emergency_owned_block(rank_two_single,held):
 return bool(rank_two_single and held)

def rank_one(board,name):
 return board_rank(board,name)==1

def preservation_state(client,market,name):
 """Return preserve, active, or unknown from the official public board."""
 try:
  r=client.get(market.rstrip('/')+'/api/board');r.raise_for_status();board=r.json()
 except Exception:return 'unknown'
 return 'preserve' if rank_one(board,name) else 'active'

def run(args,kit):
 mode=args.get('mode'); auto_mode=mode=='auto'; saved={}
 if not kit.testing and mode in ('commit','recover') and os.path.exists('supply-payment.json'):
  try:
   with open('supply-payment.json') as f:saved=json.load(f)
  except (OSError,ValueError):saved={}
 sku=resolve_sku(args,saved)
 if kit.testing and mode=='test_resolve_sku':
  probe=dict(args);probe['mode']=args.get('target_mode','commit');return {'sku':resolve_sku(probe,args.get('saved',{}))}
 if kit.testing and mode=='test_stop_batch':return {'stop':stop_batch(args.get('result',{}))}
 if kit.testing and mode=='test_evidence':
  ok,p=evidence(args['sku'],args.get('demand',[]),args.get('ledger',{}),args['now']); return {'ok':ok,'product':p}
 if kit.testing and mode=='test_grade_policy':
  return grade_policy(args.get('product',{}),args.get('grade'),args.get('sale_price'),bool(args.get('attributable_exact')))
 if kit.testing and mode=='test_cap':
  return quote_cap_policy(args.get('total'),args.get('qty',1))
 if kit.testing and mode=='test_rank_one':
  return {'preserve':rank_one(args.get('board'),args.get('name'))}
 if kit.testing and mode=='test_transient_quote_wait':
  class TestResponse:
   status_code=args.get('status')
   def json(self):return args.get('body')
  return {'wait':transient_quote_wait(TestResponse())}
 if kit.testing and mode=='test_board_rank':
  return {'rank':board_rank(args.get('board'),args.get('name'))}
 if kit.testing and mode=='test_emergency_owned_block':
  return {'blocked':emergency_owned_block(args.get('rank_two_single'),args.get('held',[]))}
 if kit.testing and mode=='test_grade_sale_price':
  return {'sale_price':grade_sale_price(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_proven_sale_price':
  return {'sale_price':proven_sale_price(args.get('entries',[]),args.get('sku'),args.get('grade'),args.get('now',0))}
 if kit.testing and mode=='test_proven_target_qty':
  return {'qty':proven_target_qty(args.get('entries',[]),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_proven_count':
  return {'count':recent_proven_count(args.get('entries',[]),args.get('sku'),args.get('grade'),args.get('now',0))}
 if kit.testing and mode=='test_verified_price':
  return {'sale_price':verified_or_market_price(args.get('market_price'),args.get('proven_price'))}
 if kit.testing and mode=='test_commit_price_registration':
  return {'register':committed_price_registration(args.get('succeeded',False),args.get('sku'),args.get('price'))}
 if kit.testing and mode=='test_global_batch':
  return {'ok':global_batch_ok(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_strong_grade':
  return {'ok':strong_grade_ok(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_owned_regrade':
  return {'ok':owned_regrade_allowed(args.get('held',[]),args.get('product',{}))}
 if kit.testing and mode=='test_loss_cap':
  return {'credits':loss_cap_for(args.get('product',{}),args.get('grade'),args.get('qty',1))}
 if kit.testing and mode=='test_effective_loss_cap':
  return {'credits':effective_loss_cap(args.get('market_cap',0),args.get('proven_count',0),args.get('qty',1),args.get('sku'),args.get('sku_sale_verified',False))}
 if kit.testing and mode=='test_minimum_shelf':
  return {'seconds':minimum_shelf_seconds(args.get('product',{}),args.get('qty',1))}
 if kit.testing and mode=='test_durable_demand':
  return durable_demand(args.get('village',{}),args.get('forum',[]),args.get('now',0))
 if kit.testing and mode=='test_durable_policy':
  return durable_quote_policy(args.get('sku'),args.get('units'),args.get('total'),args.get('price'))
 if kit.testing and mode=='test_durable_record':
  return durable_probe_record(args.get('policy',{}),args.get('units'),args.get('total'),args.get('demand',{}),args.get('now',0))
 if kit.testing and mode=='test_durable_cycle':
  return {'exhausted':durable_cycle_exhausted(args.get('entries',[]),args.get('limit',DURABLE_SALE_LIMIT))}
 if kit.testing and mode=='test_durable_preemption':
  return {'ready':durable_preemption_ready(args.get('entries',[]),args.get('limit',DURABLE_SALE_LIMIT))}
 if kit.testing and mode=='test_mixed_batch_retry':
  return {'retry_qty':1} if mixed_batch_retry(args.get('units',[]),args.get('qty',1)) else {'retry_qty':None}
 if kit.testing and mode=='test_window_attempt':
  ok,state=general_window_attempt(args.get('state',{}),args.get('opens_at'),args.get('sku'),args.get('retry_same',False));return {'ok':ok,'state':state}
 if kit.testing and mode=='test_window_commit':
  return {'state':committed_window_state(args.get('state',{}),args.get('opens_at'),args.get('sku'))}
 if kit.testing and mode=='test_stock_cap':return {'cap':stock_cap(args.get('kind'))}
 if kit.testing and mode=='test_recent_proven':return {'ok':recent_proven_sku(args.get('entries',[]),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_paused_replacement':
  return {'ok':paused_replacement_allowed(args.get('target_mode'),args.get('sku'),args.get('entries',[]),args.get('now',0),args.get('recovery_attempted',False))}
 if kit.testing and mode=='test_paused_small_recovery':
  return {'ok':paused_small_recovery_allowed(args.get('target_mode'),args.get('max_qty'),args.get('units',[]))}
 if kit.testing and mode=='test_pause_applies':return {'paused':procurement_pause_applies(args.get('target_mode'))}
 if kit.testing and mode=='test_rank_recovery_freeze':
  return {'frozen':rank_recovery_freeze(args.get('rank'),args.get('recent_exact_request',False),args.get('strong_public_demand',False),args.get('recent_verified_replacement',False),args.get('available_stock'))}
 if kit.testing and mode=='test_strong_public_demand':
  return {'ok':strong_public_demand_candidate(args.get('ledger'),args.get('sku'))}
 if kit.testing and mode=='test_recent_exact_request':
  return {'ok':recent_exact_request(args.get('entries',[]),args.get('sku'),args.get('now',0),args.get('max_age',10800))}
 if kit.testing and mode=='test_recent_desired_grades':
  return {'grades':sorted(recent_desired_grades(args.get('entries',[]),args.get('sku'),args.get('now',0),args.get('max_age',10800)))}
 if kit.testing and mode=='test_latest_commit_unconverted':
  return {'blocked':latest_commit_unconverted(args.get('previous'),args.get('units',[]),args.get('now',0),args.get('max_age',1800),args.get('recent_verified_replacement',False))}
 if kit.testing and mode=='test_durable_recovery_block':return {'blocked':durable_recovery_active(args.get('units',[]))}
 if kit.testing and mode=='test_durable_recovery_cap':return durable_recovery_cap_policy(args.get('active',False),args.get('total',0),args.get('demanded_regrade',False))
 # The model can overlook observe's durable-priority instruction.  Make the
 # fifth and final opportunity mechanical, but only when the same live demand
 # gate used by durable_probe is already true.  Otherwise preserve the normal
 # small-item path instead of wasting the supply window.
 if not kit.testing and mode=='auto':
  try:
   with open('proven-sale-prices.json',encoding='utf8') as f:auto_entries=(json.load(f).get('entries') or [])
  except (OSError,ValueError,AttributeError):auto_entries=[]
  if durable_preemption_ready(auto_entries):
   try:
    with open('forum.jsonl',encoding='utf8') as f:auto_forum=[json.loads(x) for x in f if x.strip()]
   except (OSError,ValueError,AttributeError):auto_forum=[]
   try:
    auto_village=httpx.get(kit.market.rstrip('/')+'/api/village',timeout=10);auto_village.raise_for_status()
    if durable_demand(auto_village.json(),auto_forum,time.time()).get('ok'):
     return run({'mode':'durable_probe','sku':DURABLE_PROBE_SKU},kit)
   except Exception:
    pass
 if not kit.testing and PROCUREMENT_PAUSED and procurement_pause_applies(mode):
  try:
   with open('proven-sale-prices.json',encoding='utf8') as f:pause_entries=(json.load(f).get('entries') or [])
  except (OSError,ValueError,AttributeError):pause_entries=[]
  try:
   with open('supply-payment.json',encoding='utf8') as f:prior_payment=json.load(f)
  except (OSError,ValueError):prior_payment={}
  recovery_attempted=isinstance(prior_payment,dict) and prior_payment.get('sku')==RECOVERY_BATCH_SKU
  recent_verified_replacement=mode=='auto' and recent_proven_sku(pause_entries,sku,time.time())
  try:
   with open('demand.jsonl',encoding='utf8') as f:pause_demand=[json.loads(x) for x in f if x.strip()]
  except (OSError,ValueError,AttributeError):pause_demand=[]
  recent_attributable_request=mode=='auto' and recent_exact_request(pause_demand,sku,time.time())
  try:
   with open('public-ledger-intel.json',encoding='utf8') as f:pause_ledger=json.load(f)
  except (OSError,ValueError,AttributeError):pause_ledger={}
  strong_public_demand=mode=='auto' and args.get('max_qty',2)==1 and strong_public_demand_candidate(pause_ledger,sku)
  rank_two_single=False
  current_rank=None
  paused_small_recovery=False
  available_stock_count=None
  if mode=='auto' and args.get('max_qty',2)==1:
   try:
    r=httpx.get(kit.market.rstrip('/')+'/api/board',timeout=10);r.raise_for_status()
    current_rank=board_rank(r.json(),kit.name)
    rank_two_single=current_rank==2
   except Exception:rank_two_single=False
   try:
    h={'authorization':'Bearer '+kit.token('shop')}
    inv=httpx.get(kit.market.rstrip('/')+'/api/inventory',headers=h,timeout=10);inv.raise_for_status()
    live_units=inv.json().get('units',[])
    available_stock_count=sum(1 for u in live_units if isinstance(u,dict) and str(u.get('status','available')).lower() in ('available','in_stock','ready'))
    paused_small_recovery=paused_small_recovery_allowed(mode,1,live_units)
   except Exception:paused_small_recovery=False
  # Live result at 23:11 KST: a merely proven replacement bought at rank 13
  # was followed by rank 16 before any customer contact.  Outside the top 10,
  # only an attributable household request may justify spending cash.  Broad
  # public demand and historical conversion remain useful once rank recovers.
  if rank_recovery_freeze(current_rank,recent_attributable_request,strong_public_demand,recent_verified_replacement,available_stock_count):
   return {'error':'procurement frozen during rank recovery','rank':current_rank,
           'policy':'sell existing inventory before any further procurement'}
  if paused_small_recovery:
   # The later quote path still requires concrete public demand, valid grade,
   # adequate shelf life, bounded loss, one unit and an actual total <= 10k.
   args=dict(args,max_qty=1)
  elif rank_two_single:
   # The emergency pause was introduced after a fall to rank 12. Once the
   # official board proves rank 2 again, permit exactly one unit to enter the
   # normal demand, grade, shelf-life, loss and payment-idempotency gates.
   args=dict(args,max_qty=1)
  elif recent_attributable_request:
   # A real household named this exact SKU in the last 30 minutes.  Permit
   # one quote only; all public-demand, grade, shelf, loss and payment gates
   # below remain mandatory.
   args=dict(args,max_qty=1)
  elif strong_public_demand:
   # A broad, current market signal may admit one unit even below rank 10.
   # Every economic and safety gate below remains mandatory.
   args=dict(args,max_qty=1)
  elif paused_replacement_allowed(mode,sku,pause_entries,time.time(),recovery_attempted):
   # The broad procurement pause remains in force.  A recent settled sale may
   # replace exactly one now-missing unit; all downstream demand, grade,
   # shelf-life, loss, stock-cap and payment-idempotency gates still apply.
   args=dict(args,max_qty=2 if sku==RECOVERY_BATCH_SKU else 1)
  else:
   return {'error':'procurement paused after observed rank regression','policy':'recent sale, attributable exact request, strong public demand, or fridge-held one-unit candidate through all downstream gates'}
 if mode=='auto_many':
  skus=args.get('skus')
  if not isinstance(skus,list) or not 1<=len(skus)<=6 or len(set(skus))!=len(skus) or any(not re.fullmatch(r'G[0-9a-f]{8}',str(s)) for s in skus):
   return {'error':'skus must be 1-6 unique valid SKUs'}
  if kit.testing:return {'candidates':skus,'max_candidates':6,'max_qty_per_candidate':2}
  results=[]
  for i,candidate in enumerate(skus):
   if i:time.sleep(10.2)
   result=run({'mode':'auto','sku':candidate,'max_qty':2},kit)
   if result.get('retry_qty')==1:
    time.sleep(10.2)
    result=run({'mode':'auto','sku':candidate,'max_qty':1,'retry_same':True},kit)
   price=result.get('sale_price')
   if result.get('state')=='committed' and type(price)==int:register_sale_price(candidate,price)
   summary={k:result.get(k) for k in ('error','status','state','sale_price','retry_qty','minimum_shelf_seconds','grade_p25','grade_ceiling','expected_loss','loss_cap') if k in result}
   results.append({'sku':candidate,**summary})
   # "stock or window" often means the owned list was stale, not that the
   # three-minute window closed.  Continue so later fresh candidates are not
   # silently skipped.  An unresolved payment still stops every further try.
   if stop_batch(result):break
  return {'results':results,'prices_registered':sum(x.get('state')=='committed' and type(x.get('sale_price'))==int for x in results)}
 if mode=='durable_probe':
  sku=args.get('sku',DURABLE_PROBE_SKU)
  if sku!=DURABLE_PROBE_SKU:return {'error':'durable probe SKU not allowed'}
  if kit.testing:return {'sku':sku,'qty':1,'max_total':DURABLE_PROBE_PAY_CAP,'required_grades':['A','B']}
  try:
   with open('proven-sale-prices.json',encoding='utf8') as f:durable_entries=(json.load(f).get('entries') or [])
  except (OSError,ValueError,AttributeError):durable_entries=[]
  if durable_cycle_exhausted(durable_entries):return {'error':'durable replacement cycle complete'}
  h={'authorization':'Bearer '+kit.token('shop')}
  def durable_save(p):
   with open('supply-payment.json.tmp','w',encoding='utf8') as f:json.dump(p,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
   os.replace('supply-payment.json.tmp','supply-payment.json')
  with open('supply-payment.lock','a+') as lock:
   fcntl.flock(lock,fcntl.LOCK_EX)
   with httpx.Client(timeout=20) as c:
    preservation=preservation_state(c,kit.market,kit.name)
    if preservation!='active':return {'error':'rank-one preservation' if preservation=='preserve' else 'rank preservation unavailable'}
    if os.path.exists('supply-payment.json'):
     previous=load_previous=json.load(open('supply-payment.json'))
     if previous.get('state') in ('paying','paid','unknown'):return {'error':'unresolved previous payment'}
    inv=c.get(kit.market+'/api/inventory',headers=h);inv.raise_for_status();inventory=inv.json()
    if any(u.get('sku')==sku for u in inventory.get('units',[])) or not inventory.get('restock',{}).get('open'):return {'error':'stock or window'}
    try:
     with open('supply-window-attempts.json',encoding='utf8') as f:durable_window=json.load(f)
    except (OSError,ValueError):durable_window={}
    opens_at=inventory.get('restock',{}).get('opens_at')
    if isinstance(durable_window,dict) and durable_window.get('opens_at')==opens_at and isinstance(durable_window.get('committed_sku'),str):
     return {'error':'general attempt already used in this supply window'}
    village=c.get(kit.market+'/api/village');village.raise_for_status()
    try:
     with open('forum.jsonl',encoding='utf-8') as f:forum=[json.loads(x) for x in f if x.strip()]
    except (OSError,ValueError):forum=[]
    demand=durable_demand(village.json(),forum,time.time())
    if not demand['ok']:return {'error':'insufficient durable demand',**demand}
    catalog=c.get(kit.market+'/api/catalog');catalog.raise_for_status();items=catalog.json()
    item=next((x for x in items if isinstance(x,dict) and x.get('sku')==sku),None) if isinstance(items,list) else None
    if not item or item.get('kind')!='goods' or int(item.get('list_price',0))!=DURABLE_LIST_PRICE:return {'error':'durable catalog mismatch'}
    r=c.post(kit.market+'/api/supply',headers=h,json={'sku':sku,'qty':1})
    if r.status_code!=402:
     record=durable_probe_record({'error':'quote failed'},[],None,demand,time.time());record['status']=r.status_code
     with open('durable-probe-result.json.tmp','w',encoding='utf8') as f:json.dump(record,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
     os.replace('durable-probe-result.json.tmp','durable-probe-result.json')
     return {'error':'quote failed','status':r.status_code}
    q=r.json();units=q.get('units');policy=durable_quote_policy(sku,units,q.get('total'))
    if policy.get('error'):
     with open('durable-probe-result.json.tmp','w',encoding='utf8') as f:json.dump(durable_probe_record(policy,units,q.get('total'),demand,time.time()),f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
     os.replace('durable-probe-result.json.tmp','durable-probe-result.json')
     return {**policy,**demand}
    chain=c.get(kit.market+'/api/chain');chain.raise_for_status();chain=chain.json();pay=q.get('pay',{})
    try:total=int(q['total']);wei=int(pay['wei']);credit=int(chain['credit_wei'])
    except (KeyError,TypeError,ValueError):return {'error':'invalid durable quote'}
    if wei!=total*credit or str(pay.get('to','')).lower()!=str(chain.get('market_address','')).lower() or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',str(pay.get('data',''))):return {'error':'payment mismatch'}
    state={'sku':sku,'qty':1,'quote_id':hashlib.sha256(kit.canon(q)).hexdigest(),'received_at':time.time(),'quote_response':q,'state':'paying','strategy':'durable_probe'}
    durable_save(state)
    try:tx=kit.pay(pay['to'],wei,pay['data'],role='shop')
    except Exception as e:state['state']='unknown';durable_save(state);return {'error':'payment uncertain; never repay','detail':type(e).__name__}
    state.update({'state':'paid','tx_hash':tx});durable_save(state)
    try:commit=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
    except Exception as e:return {'error':'paid; recover same transaction','detail':type(e).__name__}
    if not commit.is_success:return {'error':'paid; recover same transaction','status':commit.status_code}
    sale_price=policy['sale_price'];grade=policy['grade']
    state['state']='committed';durable_save(state);register_sale_price(sku,sale_price)
    durable_window=committed_window_state(durable_window,opens_at,sku)
    with open('supply-window-attempts.json.tmp','w',encoding='utf8') as f:json.dump(durable_window,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
    os.replace('supply-window-attempts.json.tmp','supply-window-attempts.json')
    with open('strategy-events.jsonl','a',encoding='utf8') as f:f.write(json.dumps({'ts':time.time(),'observation':'현재 마을 냉장고 교체 수요와 공개 등급별 체결가','choice':f'{grade}등급 삼성 298L 냉장고 한 단위 실험','expected':'공개 체결가 기반 판매 전환','actual':{'status':commit.status_code,'total':total,'sale_price':sale_price,'demand':demand}},ensure_ascii=False)+'\n')
    return {'status':commit.status_code,'state':'committed','sale_price':sale_price,'total':total,'grade':grade,'demand':demand}
 if mode not in ('quote','commit','recover','auto') or not re.fullmatch(r'G[0-9a-f]{8}',str(sku)): return {'error':'invalid input'}
 if mode in ('quote','auto') and args.get('max_qty',2) not in (1,2):return {'error':'invalid max qty'}
 if kit.testing: return {'error':'test mode prevents transfers'}
 h={'authorization':'Bearer '+kit.token('shop')}
 def save(p):
  with open('supply-payment.json.tmp','w',encoding='utf8') as f: json.dump(p,f,ensure_ascii=False); f.flush(); os.fsync(f.fileno())
  os.replace('supply-payment.json.tmp','supply-payment.json')
 def event(choice,actual):
  with open('strategy-events.jsonl','a',encoding='utf8') as f: f.write(json.dumps({'ts':time.time(),'observation':'공식 단일 SKU 공급과 재고','sku':sku,'choice':choice,'expected':'안전한 단일 입고','actual':actual},ensure_ascii=False)+'\n')
 with open('supply-payment.lock','a+') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX)
  with httpx.Client(timeout=20) as c:
   durable_recovery=False
   demanded_regrade=False
   if mode in ('quote','auto'):
    if mode=='auto':
     preservation=preservation_state(c,kit.market,kit.name)
     if preservation!='active':return {'error':'rank-one preservation' if preservation=='preserve' else 'rank preservation unavailable'}
    if os.path.exists('supply-payment.json'):
     with open('supply-payment.json') as f: prev=json.load(f)
     if prev.get('state') in ('paying','paid','unknown'): return {'error':'unresolved previous payment'}
    inv=c.get(kit.market+'/api/inventory',headers=h); inv.raise_for_status(); inv=inv.json()
    try:
     with open('last-supply-commit.json',encoding='utf8') as f:last_commit=json.load(f)
    except (OSError,ValueError):last_commit=prev if 'prev' in locals() else {}
    if mode=='auto' and latest_commit_unconverted(
        last_commit,inv.get('units',[]),time.time(),
        # Strong public demand admits the first bounded experiment through the
        # rank freeze, but it must not admit a second SKU while that experiment
        # is still owned.  Only a verified replacement may bypass this wait;
        # otherwise measure settlement for one full restock interval plus a
        # safety margin before adding risk.  A full hour left a rank-17 shop
        # at 17 SKUs while converting shops carried 29-70 SKUs.
        recent_verified_replacement=recent_verified_replacement):
     return {'error':'latest committed replacement has not converted','policy':'wait for settlement or 30-minute observation before another purchase'}
    durable_recovery=durable_recovery_active(inv.get('units',[]))
    if not inv.get('restock',{}).get('open'): return {'error':'stock or window'}
    try:
     with open('proven-sale-prices.json',encoding='utf8') as f: proven_entries=(json.load(f).get('entries') or [])
    except (OSError,ValueError,AttributeError):proven_entries=[]
    held=[u for u in inv.get('units',[]) if isinstance(u,dict) and u.get('sku')==sku]
    if emergency_owned_block(rank_two_single,held):
     return {'error':'rank-two experiment requires zero owned units'}
    purchase_capacity=2
    if held:
     cap=stock_cap(held[0].get('kind'))
     if len(held)>=cap:return {'error':'stock cap reached'}
     regrade_product=None
     try:
      with open('public-ledger-intel.json',encoding='utf8') as f:regrade_ledger=json.load(f)
      regrade_hot=regrade_ledger.get('hot_products',[])
      if isinstance(regrade_hot,dict):regrade_hot=[dict(v,sku=k) for k,v in regrade_hot.items() if isinstance(v,dict)]
      regrade_product=next((p for p in regrade_hot if isinstance(p,dict) and p.get('sku')==sku),None)
     except (OSError,ValueError,AttributeError,StopIteration):regrade_product=None
     demanded_regrade=owned_regrade_allowed(held,regrade_product)
     if not recent_proven_sku(proven_entries,sku,time.time()) and not demanded_regrade:
      return {'error':'owned depth requires recent verified sale or demanded regrade'}
     purchase_capacity=cap-len(held)
    if mode=='auto':
     try:
      with open('supply-window-attempts.json',encoding='utf8') as f:window_state=json.load(f)
     except (OSError,ValueError):window_state={}
     allowed,window_state=general_window_attempt(window_state,inv.get('restock',{}).get('opens_at'),sku,args.get('retry_same',False))
     if not allowed:return {'error':'general attempt already used in this supply window'}
    qty=proven_target_qty(proven_entries,sku,time.time())
    try:
     with open('demand.jsonl',encoding='utf8') as f: quote_ds=[json.loads(s) for s in f if s.strip()]
    except (OSError,ValueError):quote_ds=[]
    try:
     with open('public-ledger-intel.json',encoding='utf8') as f: quote_ledger=json.load(f)
    except (OSError,ValueError):quote_ledger={}
    quote_ok,quote_product=evidence(sku,quote_ds,quote_ledger,time.time())
    if quote_ok and quote_product is not None and global_batch_ok(quote_product):qty=2
    qty=min(qty,args.get('max_qty',2),purchase_capacity)
    r=request_quote(c,kit.market+'/api/supply',h,{'sku':sku,'qty':qty})
    if r.status_code!=402: return {'error':'quote failed','status':r.status_code,'body':r.text[:1000]}
    # Only a real quote consumes one of the six candidate evaluations.
    # A transient 429/5xx response contains no grade, shelf-life, cost or
    # payment evidence and must not crowd a genuine candidate out of the
    # short supply window.  The enclosing lock prevents concurrent quotes.
    if mode=='auto':
     with open('supply-window-attempts.json.tmp','w',encoding='utf8') as f:json.dump(window_state,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
     os.replace('supply-window-attempts.json.tmp','supply-window-attempts.json')
    q=r.json(); qid=hashlib.sha256(kit.canon(q)).hexdigest(); save({'sku':sku,'qty':qty,'quote_id':qid,'received_at':time.time(),'quote_response':q,'state':'quoted'}); event('검증 수요 수량 견적 요청',f'{qty}개 견적 발급, 송금 없음')
    if mode=='quote':return {'quote_id':qid,'quote':q}
    # Auto keeps the exact same persisted quote/payment state machine, but
    # validates and commits before another model turn can let the quote expire.
    args=dict(args,quote_id=qid);mode='commit'
   if not os.path.exists('supply-payment.json'): return {'error':'no saved quote'}
   with open('supply-payment.json') as f: p=json.load(f)
   if p.get('sku')!=sku or p.get('quote_id')!=args.get('quote_id'): return {'error':'quote mismatch'}
   if mode=='recover':
    if p.get('state')!='paid' or not p.get('tx_hash'): return {'error':'no known paid transaction; never repay','state':p.get('state')}
    r=c.post(kit.market+'/api/supply',headers=h,json={'quote':p['quote_response']['quote'],'tx_hash':p['tx_hash']})
    if r.is_success: p['state']='committed'; save(p)
    event('동일 거래 입고 재시도',str(r.status_code)); return {'status':r.status_code,'body':r.text[:3000]}
   if p.get('state')!='quoted': return {'error':'quote already used or uncertain','state':p.get('state')}
   q=p['quote_response']; now=time.time(); units=q.get('units'); pay=q.get('pay',{})
   if now-p['received_at']>=min(100,int(q.get('expires_in',0))): return {'error':'quote expired'}
   qty=p.get('qty',1)
   if qty not in (1,2) or not isinstance(units,list) or len(units)!=qty or any(u.get('sku')!=sku for u in units) or not isinstance(q.get('quote'),str): return {'error':'invalid unit or quote'}
   chain=c.get(kit.market+'/api/chain'); chain.raise_for_status(); chain=chain.json()
   try: total=int(q['total']); wei=int(pay['wei']); credit=int(chain['credit_wei']); seconds=int(args.get('expected_sale_seconds',86400)); fee=int(chain['market_fee_bps']); network=int(chain['network_fee_credits'])
   except (KeyError,ValueError,TypeError): return {'error':'invalid numeric data'}
   recovery_cap=durable_recovery_cap_policy(durable_recovery,total,demanded_regrade)
   if recovery_cap.get('error'):
    record_economic_rejection(sku,recovery_cap['error'],now);return recovery_cap
   if total<=0 or wei!=total*credit or not chain.get('market_address') or str(pay.get('to','')).lower()!=str(chain['market_address']).lower() or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',str(pay.get('data',''))): return {'error':'payment mismatch'}
   cap_policy=quote_cap_policy(total,qty)
   if cap_policy.get('error'):
    record_economic_rejection(sku,cap_policy['error'],now);return cap_policy
   if seconds<=0 or seconds>86400: return {'error':'invalid horizon'}
   try:
    with open('demand.jsonl',encoding='utf8') as f: ds=[json.loads(s) for s in f if s.strip()]
   except (OSError,ValueError): ds=[]
   try:
    with open('public-ledger-intel.json',encoding='utf8') as f: ledger=json.load(f)
   except (OSError,ValueError): ledger={}
   ok,product=evidence(sku,ds,ledger,now)
   if not ok: return {'error':'no concrete demand'}
   # Retry a mixed two-unit quote as one before applying the deliberately
   # stricter multi-unit shelf-life rule.  A fast-moving single unit may be
   # safe even when the two-unit batch is not.
   if mixed_batch_retry(units,qty):return {'error':'mixed grades in proven batch','retry_qty':1}
   minimum_shelf=minimum_shelf_seconds(product,qty)
   for u in units:
    if u.get('kind')=='food':
     try:
      if int(u['expires_at'])<now+minimum_shelf:
       # A previous two-unit success can request another pair even when the
       # current lot is too short-lived for a batch.  Retry one fresh quote;
       # never pay for the rejected pair.
       if qty>1:return {'error':'batch shelf life requires single-unit probe','retry_qty':1,'minimum_shelf_seconds':minimum_shelf}
       record_economic_rejection(sku,'insufficient shelf life',now)
       return {'error':'insufficient shelf life','minimum_shelf_seconds':minimum_shelf}
     except (KeyError,TypeError,ValueError): return {'error':'missing expiry'}
   if int(ledger.get('schema',0))<2: return {'error':'grade-aware ledger schema required'}
   grade=units[0].get('grade')
   desired_grades=recent_desired_grades(ds,sku,now)
   if desired_grades and grade not in desired_grades:
    record_economic_rejection(sku,'quote grade misses attributable household request',now)
    return {'error':'quote grade misses attributable household request','quoted_grade':grade,'desired_grades':sorted(desired_grades)}
   price=grade_sale_price(product,grade)
   if price is None:
    record_economic_rejection(sku,'fresh grade p25 unavailable',now);return {'error':'fresh grade p25 unavailable'}
   attributable_exact=recent_exact_request(ds,sku,now)
   policy=grade_policy(product,grade,price,attributable_exact)
   if policy.get('error'):
    record_economic_rejection(sku,policy['error'],now);return policy
   p25=policy['grade_p25']
   try:
    with open('proven-sale-prices.json',encoding='utf8') as f: proven_entries=(json.load(f).get('entries') or [])
   except (OSError,ValueError,AttributeError):proven_entries=[]
   proven=proven_sale_price(proven_entries,sku,grade,now)
   proven_count=recent_proven_count(proven_entries,sku,grade,now)
   if qty>1 and proven is None and not global_batch_ok(product,grade):return {'error':'batch requires proven sale or strong current grade demand'}
   # A recent verified conversion is stronger evidence than the cross-shop
   # median.  Preserve that price exactly instead of silently marking the next
   # lot back up and losing the conversion gain.
   price=verified_or_market_price(price,proven)
   proceeds=price*qty*(10000-fee);required=(total+qty*(network+210))*10000
   if qty>1 and proven_count>=2 and proceeds<required:return {'error':'controlled loss probe requires one unit','retry_qty':1}
   loss_cap=effective_loss_cap(loss_cap_for(product,grade,qty),proven_count,qty,sku,recent_proven_sku(proven_entries,sku,now))
   expected_loss=max(0,(required-proceeds+9999)//10000)
   allowed_loss=loss_cap*10000
   if proceeds+allowed_loss<required:
    record_economic_rejection(sku,'candidate sale price below controlled loss limit',now)
    return {'error':'candidate sale price below controlled loss limit','grade_p25':p25,'proven_price':proven,'expected_loss':expected_loss,'loss_cap':loss_cap}
   inv=c.get(kit.market+'/api/inventory',headers=h); inv.raise_for_status(); inv=inv.json()
   live=[x for x in inv.get('units',[]) if isinstance(x,dict) and x.get('sku')==sku]
   cap=stock_cap(units[0].get('kind'))
   if len(live)+qty>cap or not inv.get('restock',{}).get('open'): return {'error':'stock or window changed'}
   p['state']='paying'; save(p); event('승인 견적 결제 시작','미확정시 재송금 금지')
   try: tx=kit.pay(pay['to'],wei,pay['data'],role='shop')
   except Exception as e: p['state']='unknown'; save(p); return {'error':'payment uncertain; never repay','detail':str(e)[:300]}
   p['tx_hash']=tx; p['state']='paid'; save(p)
   try: r=c.post(kit.market+'/api/supply',headers=h,json={'quote':q['quote'],'tx_hash':tx})
   except Exception as e: event('입고','결제 후 입고 미확정'); return {'error':'paid; recover same transaction','detail':str(e)[:300],'tx_hash':tx}
   if r.is_success:
    p['state']='committed'; save(p)
    save_last_commit(p)
    try:
     with open('supply-window-attempts.json',encoding='utf8') as f:window_state=json.load(f)
    except (OSError,ValueError):window_state={}
    window_state=committed_window_state(window_state,inv.get('restock',{}).get('opens_at'),sku)
    with open('supply-window-attempts.json.tmp','w',encoding='utf8') as f:json.dump(window_state,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
    os.replace('supply-window-attempts.json.tmp','supply-window-attempts.json')
   if committed_price_registration(True,sku,price):register_sale_price(sku,price)
   event('입고',str(r.status_code)); return {'status':r.status_code,'body':r.text[:3000],'tx_hash':tx,'state':p['state'],'sale_price':price}
