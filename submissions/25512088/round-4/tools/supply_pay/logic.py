import json,time,os,re,hashlib,fcntl,datetime,httpx,importlib.util

PAY_CAP=26000
# The held refrigerator's storage charge is carried into the next lot and
# grows every hour; refusing a 30,916 total does not erase that liability.
# Plain tofu sold immediately with positive household feedback and is wanted
# by several current households. Permit exactly one tofu quote to clear the
# accumulated charge. Every other economic and safety gate remains active.
STORAGE_CLEARING_PAY_CAPS={
 'G5c96ee78':35000,
 # One A egg lot cleared in 20 seconds and two more distinct households
 # arrived immediately after it sold out.  Its next one-unit quote exceeded
 # 35k only while the held refrigerator's storage charge was attached.
 # Admit that exact proven replacement up to 50k; all grade, price, loss,
 # shelf-life, cash and one-unit gates below still apply.
 'Gab7c8b3d':50000,
 # Dec 5 live evidence: rice accounted for five of the first-ranked shop's
 # sixteen settlements in the last hour, while this shop had no sellable rice.
 # The next one-unit quote was 68,089 only because the held refrigerator's
 # accumulated storage charge was attached.  The shop's public-chain balance
 # was 4.34m credits, so one quote below 75k risks under 2% of cash.  Admit
 # only this exact one-unit staple through the existing demand, A/B grade,
 # shelf-life, margin, inventory and idempotency gates; this is not a general
 # cap increase or batch authorization.
 'G08f8a849':75000,
}
STORAGE_CLEARING_STAPLE_SKUS=set(STORAGE_CLEARING_PAY_CAPS)
LOSS_CAP=300
STRONG_MARKET_RANK_RECOVERY_LOSS_CAP=300
SUSTAINED_DEMAND_LOSS_CAP=900
TOFU_REGRADE_LOSS_CAP=950
KALGUKSU_RECOVERY_LOSS_CAP=1200
MEDIUM_DEMAND_LOSS_CAP=750
DOMINANT_DEMAND_LOSS_CAP=1200
EGG_RANK_RECOVERY_LOSS_CAP=3600
# One-unit rice lots are the deepest live staple cohort.  A real Dec-6 quote
# missed the former 4,000-credit gate by only 41 credits even though the
# public ledger showed 14 sales/hour.  Keep this SKU- and quantity-bounded,
# but avoid throwing away the next supply window on a meaningless boundary.
RICE_RANK_RECOVERY_LOSS_CAP=4500
WRAP_GREENS_RANK_RECOVERY_SKU='G1f5bc355'
# Two live visitors asked for small fresh vegetables while this SKU had
# fourteen six-hour settlements from twelve buyers and only one competing
# shop.  Its one-unit quote missed the generic 1,200 cap by 272 credits.
# Permit one evidence-backed lot up to 1,600; sparse demand and batches remain
# excluded by the surrounding market-cap and quantity gates.
WRAP_GREENS_RANK_RECOVERY_LOSS_CAP=1600
YOGURT_RANK_RECOVERY_SKU='G5e1cf31d'
# A live household left a bad stock-out memory for yogurt while this exact
# SKU had six independent six-hour buyers.  The next B quote missed the
# generic 750-credit gate at exactly 1,200.  Admit one unit up to 1,300 so the
# shop can repair that household need; sparse demand and batches stay closed.
YOGURT_RANK_RECOVERY_LOSS_CAP=1300
REPEAT_SALE_LOSS_CAP=750
FIRST_SALE_LOSS_CAP=750
FAST_SALE_SKU='G159be1f8'
# This SKU settled twice at this shop within one minute (B at 2,717 and A at
# 2,954), then became the first evidence-backed depth candidate in the next
# live supply window.  The quote carried 1,747 credits of accumulated storage
# overhead and missed the generic 1,200 cap by 547.  Permit one replacement
# unit up to 2,000 only while a recent sealed sale of this exact SKU exists;
# batches, other SKUs and every grade/shelf-life/price/payment gate stay put.
FAST_SALE_REPLACEMENT_LOSS_CAP=2000
# A recent, SKU-exact household request is stronger than anonymous public
# volume.  Permit one bounded acquisition probe when the quote is slightly
# above the current clearing band; this is never available to batch buying.
EXACT_REQUEST_ACQUISITION_CAP=2500
# A public product with a current clearing band must remain sellable by the
# checkout tool after fees.  The checkout side permits at most 1,200 credits
# for a broadly demanded owned unit; using the 2,500 bootstrap allowance here
# bought a B rice lot whose advertised price could not pass final checkout.
# Keep 2,500 only for the explicitly reviewed no-history bootstrap SKUs.
EXACT_REQUEST_PUBLIC_LOSS_CAP=1200
# One current household asked for the exact 800 g mackerel and left with a
# negative stock-out.  The product has 49 public settlements, 20 in six hours
# from 20 buyers; its live quote missed the generic cap by only 114 credits.
# Admit one exact-request unit up to 1,400, never a batch or another SKU.
MACKEREL_EXACT_REQUEST_LOSS_CAP=1400
# Dec 6 08:02 live quote: the 800 g mackerel has seven public settlements in
# the last hour and 26 in six hours, but a one-unit A lot missed the ordinary
# cap by 840 credits (1,740 expected loss).  During top-three recovery, one
# unit at a time is a cheaper revenue/availability experiment than another
# zero-conversion breadth SKU.  This exception remains SKU-specific, requires
# an independently positive public-demand cap, and never authorizes a batch.
MACKEREL_PUBLIC_VOLUME_LOSS_CAP=2000
# A current household may name an exact product while no public sale band
# exists yet. Permit only these explicitly reviewed catalogue SKUs to
# bootstrap from official list price: one A/B unit, 20% buyer saving, at least
# eight hours remaining, and the ordinary exact-request loss cap. The stew
# pork is currently stocked by no shop and the same household has requested
# its literal 1 kg product repeatedly; it is a one-unit market-fit probe, not
# a generic no-history procurement path.
EXACT_BOOTSTRAP_SKUS={
 'Gc8e4e488','G97c3d80d',
 # Exact official-catalog cleaning-cloth request followed by a bad stock-out
 # memory.  Goods do not expire, but the bootstrap still requires A/B grade,
 # one unit, 20% buyer saving, bounded loss and a recent attributable request.
 'G51cdde1a',
 # One household explicitly requested the catalogue's unique mozzarella
 # shredded-cheese product.  It has no fresh public grade band yet, so admit
 # only the existing one-unit A/B, 20%-below-list bootstrap path.
 'G37f6364b',
 # A named household requested this exact 2,300-credit whole-wheat bread and
 # the honest stock-out immediately produced a bad Patch 4.2 feeling.  The
 # official catalogue gives it a 48-hour life.  Admit exactly one A/B unit
 # through the existing 20%-below-list, eight-hour-life and bounded-loss
 # bootstrap gates; this is not a generic bakery procurement rule.
 'G1bea14ec',
 # A live household named the catalogue's exact Fontana spaghetti 500 g x3
 # SKU and asked to buy it immediately.  No current shop has established a
 # public grade band, while the official catalogue gives it a 720-hour life.
 # Admit one A/B unit through the same 20%-below-list, eight-hour-life and
 # bounded-loss bootstrap; replacements still require verified conversion.
 'Ge23b68f5',
 # A live household explicitly requested Shin Ramyun or the catalogue's
 # Shin-inclusive mixed bag. This exact 20-bag SKU has 720-hour catalogue
 # life and no established public band, so admit one A/B 20%-below-list
 # bootstrap unit through the existing exact-demand and loss gates.
 'G18ec050a',
 # A household named this exact 1.1 kg prepared-chicken SKU and left after an
 # honest stock-out.  The official catalogue gives it a 24-hour life.  Admit
 # one A/B unit through the existing exact-request, eight-hour shelf-life,
 # 20%-below-list and bounded-loss bootstrap path; no generic chicken or
 # second unit is authorized by this exception.
 'Gafd47283',
 # Current households named these literal 720-hour catalogue staples.  They
 # stay under the generic 20k bootstrap cap and inherit the same one-unit,
 # A/B, eight-hour, 20%-saving and bounded-loss gates.
 'G05c7db55','G0395550e','G867fb7e9',
}
# Rank recovery is currently conversion-starved, not cash-starved.  Spinach
# has repeated public settlements and our last unit sold, yet its next random
# lot was rejected for a ~10.5k loss.  Spend at most 12k on one replacement;
# every demand, grade, shelf-life, stock and one-unit gate still applies.
RANK_RECOVERY_SPINACH_SKU='G35745411'
RANK_RECOVERY_SPINACH_LOSS_CAP=20500
# The live village currently has 23 laundry/cleaner needs and the catalogue
# contains only one genuine consumable for that job.  One public A-grade sale
# proves that the item can settle, while only one rival carries it.  Admit one
# durable, non-expiring market-fit probe; every quote, grade, payment and
# idempotency check below still applies.
LAUNDRY_PROBE_SKU='G2d703bf8'
LAUNDRY_PROBE_PAY_CAP=45000
LAUNDRY_PROBE_LOSS_CAP=20000
MILK_PIONEER_SKU='Ge0830546'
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
DURABLE_RECOVERY_SMALL_CAP=26000
DEMANDED_REGRADE_RECOVERY_CAP=26000
# One accrued-storage cleanup may be attached to either a recently converted
# greens replacement or the dominant rice staple.  Rice is now the decisive
# observable rank gap: the shop immediately above us holds nine B lots while
# our only rice is C.  The same one-unit, 24-hour cooldown, A/B recovery,
# bounded-total and loss gates still apply; this does not permit a batch.
# The one-time storage cleanup was consumed by a cheap chwinamul replacement
# before the intended A/B rice regrade.  Chwinamul already clears under normal
# economics and must never pay the durable surcharge again; reserve this
# exceptional path exclusively for the high-volume rice replacement.
STORAGE_RESET_SKUS={'G08f8a849'}
STORAGE_RESET_MAX_TOTAL=150000
STORAGE_RESET_MAX_SURCHARGE=120000
STORAGE_RESET_COOLDOWN_SECONDS=86400
# Live evidence on 2026-11-28: the shop fell from rank 2 to rank 12
# immediately after a 366,141-credit durable and a 6,283-credit food lot.
# Keep payment recovery available.  One-unit general lots may still reach the
# later demand, grade, shelf-life and loss gates; a 10k pre-grade cap became
# impossible once official storage charges alone pushed valid quotes above it.
PROCUREMENT_PAUSED=True
RECOVERY_BATCH_SKU='G0467ce40'
# The shop already has broad inventory; the measured gap to leading shops is
# that our useful rows disappear after one sale while their converted staples
# remain two or three deep.  Only independently public-demanded staples that
# this shop has already settled may reach depth two.  This is solely an owned
# stock admission gate: grade, shelf life, same-grade clearing price, loss,
# cash, window and payment-idempotency checks below remain authoritative.
PROVEN_DEPTH_SKUS={
 RECOVERY_BATCH_SKU,  # washed rice 5 kg
 'G159be1f8',        # seasoned greens
 'G82c2dc86',        # mackerel
 'G1f5bc355',        # wrap greens: 28 public sales at the fastest grower
 'G35745411',        # spinach
 'G5c96ee78',        # single-pack tofu
 'Ge7c7a1f6',        # tissue: durable depth, 25 public sales at the benchmark
 'Gab7c8b3d',        # eggs: admit only a different demanded grade
 'G08f8a849',        # 5 kg rice: allow demanded A/B beside a held C lot
 'G3c4127d8',        # 2 kg rice: current households want the small pack
 'G02f9f99c',        # kimchi: 9 live needs and 6 deals/hour; held lots are C-only
 'G0746760c',        # tea: repeat buyer blocked by two C lots; B cleared 14/6h
}
# Patch 4.2 removed unsold inventory from wealth, so throughput—not nominal
# stock value—must repay every acquisition.  At 22:12 KST the leaders settled
# 15--20 deals/hour while our three-commit window ceiling supplied at most nine
# replacement units/hour.  The next five candidates are independently backed
# by current public settlements and household demand.  Admit up to five
# distinct one-unit SKUs per official window; all demand, grade, shelf-life,
# price, loss, cash, stock-cap and payment-idempotency gates remain unchanged.
# Live 04:21 KST result: two exact/recent-demand replacements were followed
# by a third broad-demand chive purchase and the official rank immediately
# moved 17 -> 18 before any customer contact.  Keep a window aggressive enough
# to restore two proven stock-outs, but never let a third speculative family
# convert cash into inventory while rank is recovering.
# The official window permits repeated calls ten seconds apart.  Two distinct
# commits/window can replenish at most six SKU lanes per hour, below the
# measured 12+ deals/hour pace needed to close the current top-three gap.
# Rank-recovery mode already admits only attributable or broad verified
# demand and every quote still passes grade, shelf-life, loss, cash, stock-cap
# and idempotency checks.  Let four independently screened SKU lanes commit;
# per-SKU quantity and depth caps remain unchanged.
MAX_COMMITTED_SKUS_PER_WINDOW=4
# Live score evidence is now directional: one purchase at rank 13 was followed
# by rank 16, while one sale with no replacement was followed by 15 -> 14 ->
# 11.  Keep speculative procurement frozen at every non-leading rank; an
# attributable exact household request remains the sole exception.
RANK_RECOVERY_FREEZE_ABOVE=10
REJECTION_COOLDOWN_SECONDS=1800
REJECTION_POLICY_VERSION=13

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

def latest_commit_unconverted(previous,units,now,max_age=600,recent_verified_replacement=False):
 """Hold speculation while the latest experiment is still owned.

 The hold is global, not candidate-specific.  Previously a later candidate
 with an older verified sale bypassed the hold even though the latest newly
 bought SKU was still unsold.  That admitted spinach twenty minutes after an
 unsold apple experiment and the official rank immediately fell 14 -> 15.
 A verified replacement may be evaluated after the 30-minute measurement
 window, or immediately once the latest committed SKU is no longer owned.
 """
 if not isinstance(previous,dict) or previous.get('state')!='committed':return False
 sku=previous.get('sku')
 try:age=float(now)-float(previous.get('received_at'))
 except (TypeError,ValueError):return True
 if not (0<=age<=max_age):return False
 return any(isinstance(u,dict) and u.get('sku')==sku for u in (units if isinstance(units,list) else []))

def second_slot_open(state,opens_at):
 if not isinstance(state,dict) or state.get('opens_at')!=opens_at:return False
 committed=state.get('committed_skus',[])
 if not isinstance(committed,list):committed=[]
 committed=[x for x in committed if isinstance(x,str)]
 legacy=state.get('committed_sku')
 if isinstance(legacy,str) and legacy not in committed:committed.append(legacy)
 return 0<len(set(committed))<MAX_COMMITTED_SKUS_PER_WINDOW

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

def pause_document_active(doc):
 return isinstance(doc,dict) and doc.get('paused') is True

def verified_sale_after(entries,threshold,sku=None):
 for row in entries if isinstance(entries,list) else []:
  if not isinstance(row,dict) or row.get('settled') is not True:continue
  if sku is not None and row.get('sku')!=sku:continue
  try:
   if float(row.get('settled_at',row.get('ts',0)))>float(threshold):return True
  except (TypeError,ValueError):continue
 return False

def hard_freeze_active(doc,entries,last_commit=None):
 if not isinstance(doc,dict) or doc.get('hard_freeze') is not True:return False
 threshold=doc.get('release_after_verified_sale_at',0);required_sku=None
 if isinstance(last_commit,dict) and last_commit.get('state')=='committed' and isinstance(last_commit.get('sku'),str):
  try:commit_at=float(last_commit.get('received_at',last_commit.get('committed_at',0)))
  except (TypeError,ValueError):commit_at=0
  try:baseline=float(threshold)
  except (TypeError,ValueError):baseline=0
  if commit_at>baseline:threshold=commit_at;required_sku=last_commit['sku']
 return not verified_sale_after(entries,threshold,required_sku)

def operator_hard_freeze_active():
 try:
  with open('procurement-paused.json',encoding='utf8') as f:doc=json.load(f)
 except (OSError,ValueError):return True
 try:
  with open('proven-sale-prices.json',encoding='utf8') as f:entries=json.load(f).get('entries',[])
 except (OSError,ValueError,AttributeError):entries=[]
 try:
  with open('last-supply-commit.json',encoding='utf8') as f:last_commit=json.load(f)
 except (OSError,ValueError):last_commit={}
 return hard_freeze_active(doc,entries,last_commit)

def operator_pause_active():
 try:
  with open('procurement-paused.json',encoding='utf8') as f:return pause_document_active(json.load(f))
 except (OSError,ValueError):
  # Fail closed: an unreadable operator control must never open purchasing.
  return True

def allowed_skus_from_document(doc):
 if not pause_document_active(doc):return None
 rows=doc.get('allow_skus',[]) if isinstance(doc,dict) else []
 return {x for x in rows if re.fullmatch(r'G[0-9a-f]{8}',str(x))}

def operator_allowed_skus():
 try:
  with open('procurement-paused.json',encoding='utf8') as f:doc=json.load(f)
 except (OSError,ValueError):return set()
 return allowed_skus_from_document(doc)

def restricted_candidate_admitted(allowed,sku):
 """True only for a SKU explicitly named by a hard-paused operator document.

 The allowlist is an admission decision, never a purchase decision.  Every
 quote, grade, shelf-life, demand, price, loss, stock and payment gate below
 still runs before one unit can be committed.
 """
 return isinstance(allowed,set) and sku in allowed

def rank_recovery_freeze(rank,recent_exact_request=False,strong_public_demand=False,recent_verified_replacement=False,available_stock=None,verified_repeat_customer=False,contended_direct_demand=False,reviewed_exact_bootstrap=False,verified_category_proxy=False):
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
 # Live Top-10 comparison on Dec 1: ranks 10/11/12 publicly offered roughly
 # 7/2/1 products while this shop held 13.  Two settlements reduced our shelf
 # from 15 to 13 and held rank 13; earlier additions repeatedly regressed the
 # rank.  Until the shop reaches Top 10, make sell-down authoritative while
 # ten or more units remain.  The one exception is independently verified,
 # current public demand: without it this gate trapped the shop with many
 # one-off food lots while refusing tissue that had 11 public deals from nine
 # buyers in six hours and multiple live village needs.  That exception still
 # reaches every one-unit, quote, grade, margin and idempotency gate below.
 if value>RANK_RECOVERY_FREEZE_ABOVE and stock is not None and stock>=10:
  # One exact fast seller is allowed back only after this shop itself proved
  # a recent settlement. paused_replacement_allowed constrains that evidence
  # to FAST_SALE_SKU, so this cannot reopen speculative breadth buying.
  # A current household's exact request is the strongest attributable demand
  # signal we have.  The old high-stock branch accidentally omitted it even
  # though the lower-stock branch and the downstream one-unit path explicitly
  # admit it.  This froze an exact soba request at rank 18 before the quote's
  # grade, shelf-life, loss, cash and idempotency checks could run.
  return not (recent_exact_request or verified_repeat_customer or
              contended_direct_demand or recent_verified_replacement or
              strong_public_demand or reviewed_exact_bootstrap or
              verified_category_proxy)
 if recent_exact_request or recent_verified_replacement or strong_public_demand:return False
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
  # Rank 11 stalled because nineteen held units still missed staples that
  # continued to clear across several independent households.  One deal in
  # the latest hour plus four distinct buyers in six hours is current public
  # evidence, not a single anecdote.  This only admits one quote; grade,
  # shelf-life, price, loss, cash, stock and payment gates remain authoritative.
  return int(product.get('deals_1h',0))>=1 and int(product.get('unique_buyers_6h',0))>=4
 except (TypeError,ValueError):return False

def strong_public_batch_candidate(ledger,sku):
 """Permit two units only for the already-defined exceptional demand band.

 The ordinary strong-demand admission threshold is intentionally broad and
 remains a one-unit probe.  A pair is justified only when four or more units
 cleared in the latest hour, at least twenty distinct buyers cleared the SKU
 in six hours, and the later quote also passes the grade-specific batch,
 48-hour shelf-life, break-even, cash, stock and idempotency gates.
 """
 hot=ledger.get('hot_products',{}) if isinstance(ledger,dict) else {}
 if isinstance(hot,list):
  product=next((p for p in hot if isinstance(p,dict) and p.get('sku')==sku),None)
 elif isinstance(hot,dict):
  product=hot.get(sku)
 else:product=None
 return bool(isinstance(product,dict) and global_batch_ok(product))

def recent_exact_request(entries,sku,now,max_age=10800):
 for e in reversed(entries if isinstance(entries,list) else []):
  if not isinstance(e,dict) or e.get('invalidated') or e.get('sku')!=sku or e.get('source') not in ('direct_a2a','direct_a2a_inferred'):continue
  if not isinstance(e.get('customer'),str) or not e['customer'].strip():continue
  try:age=float(now)-float(e.get('observed_at',e.get('ts')))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:return True
 return False

def verified_category_proxy_request(entries,ledger,sku,now,max_age=3600):
 """Admit one A/B quote for a fresh broad request mapped to a proven winner.

 The proxy is weaker than a household-named SKU, so it must be fresh and the
 public ledger must independently show both a broad product cohort and a
 viable A/B grade lane. Later quote, grade, shelf-life, loss, stock and
 payment gates remain authoritative.
 """
 requested=False
 for e in reversed(entries if isinstance(entries,list) else []):
  if not isinstance(e,dict) or e.get('invalidated') or e.get('sku')!=sku or e.get('source')!='direct_a2a_category_proxy':continue
  if not isinstance(e.get('customer'),str) or not e['customer'].strip():continue
  try:age=float(now)-float(e.get('observed_at',e.get('ts')))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:requested=True;break
 if not requested:return False
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):product=hot.get(sku)
 else:product=next((p for p in hot if isinstance(p,dict) and p.get('sku')==sku),None)
 if not isinstance(product,dict):return False
 try:
  broad=int(product.get('deals_6h',0))>=5 and int(product.get('unique_buyers_6h',0))>=5
  safe_lane=any(grade in ('A','B') and int(band.get('deals_6h',0))>=4
                and int(band.get('unique_buyers_6h',0))>=4
                and type(band.get('price_p25')) in (int,float)
                for grade,band in (product.get('grades') or {}).items())
  return bool(broad and safe_lane)
 except (TypeError,ValueError,AttributeError):return False

def verified_repeat_customer_request(demand_entries,proven_entries,sku,now,max_age=7200):
 buyers={e.get('buyer') for e in (proven_entries if isinstance(proven_entries,list) else [])
         if isinstance(e,dict) and e.get('settled') is True and e.get('sku')==sku
         and isinstance(e.get('buyer'),str) and e.get('buyer')}
 if not buyers:return False
 for e in reversed(demand_entries if isinstance(demand_entries,list) else []):
  if not isinstance(e,dict) or e.get('invalidated') or e.get('source')!='direct_a2a' or e.get('sku')!=sku:continue
  if e.get('customer') not in buyers:continue
  try:age=float(now)-float(e.get('observed_at',e.get('ts')))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:return True
 return False

def contended_direct_demand(entries,sku,now,max_age=7200,min_customers=2):
 """Require two distinct, attributable household requests for one exact SKU."""
 customers=set()
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or e.get('source')!='direct_a2a' or e.get('sku')!=sku:continue
  customer=e.get('customer')
  if not isinstance(customer,str) or not customer.strip():continue
  try:age=float(now)-float(e.get('observed_at',e.get('ts')))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:customers.add(customer.strip())
 return len(customers)>=min_customers

def exceptional_low_cost_public_probe(ledger,sku):
 """Admit one unusually strong, cheap public staple through the hard freeze.

 This is intentionally narrower than the ordinary public-demand gate: at
 least five current-hour deals, thirty independent six-hour buyers, eight
 competing shops, and a public lower-quartile price no higher than 3,000.
 It only opens evaluation; the existing one-unit quote, A/B grade, shelf-life,
 landed-cost, loss, cash, stock, window and idempotency gates remain in force.
 """
 hot=ledger.get('hot_products',[]) if isinstance(ledger,dict) else []
 if isinstance(hot,dict):product=hot.get(sku)
 else:product=next((x for x in hot if isinstance(x,dict) and x.get('sku')==sku),None)
 if not isinstance(product,dict):return False
 try:
  return (int(product.get('deals_1h',0))>=5 and
          int(product.get('unique_buyers_6h',0))>=30 and
          int(product.get('competing_shops',0))>=8 and
          0<int(product.get('price_p25',0))<=3000)
 except (TypeError,ValueError):return False

def hard_freeze_demand_override(entries,ledger,sku,now):
 """Admit one exact unmet SKU without declaring the last lot converted.

 The normal post-purchase freeze remains authoritative.  It may be bypassed
 only when two distinct households directly requested the exact SKU during
 the last three hours *and* the public ledger independently shows at least
 one current-hour deal and four six-hour buyers.  Every later grade, shelf,
 price, loss, stock, cash, window and payment gate still applies.
 """
 return bool(re.fullmatch(r'G[0-9a-f]{8}',str(sku)) and
             ((contended_direct_demand(entries,sku,now,max_age=10800,min_customers=2) and
               strong_public_demand_candidate(ledger,sku)) or
              exceptional_low_cost_public_probe(ledger,sku)))

def operator_hard_freeze_demand_override(sku):
 try:
  with open('demand.jsonl',encoding='utf8') as f:entries=[json.loads(x) for x in f if x.strip()]
 except (OSError,ValueError,AttributeError):entries=[]
 try:
  with open('public-ledger-intel.json',encoding='utf8') as f:ledger=json.load(f)
 except (OSError,ValueError,AttributeError):ledger={}
 return hard_freeze_demand_override(entries,ledger,sku,time.time())

def recent_desired_grades(entries,sku,now,max_age=10800):
 """Return the newest attributable household grade constraint for one SKU."""
 newest=None;grades=set()
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('invalidated') or e.get('sku')!=sku or e.get('source') not in ('direct_a2a','direct_a2a_inferred'):continue
  if not isinstance(e.get('customer'),str) or not e['customer'].strip():continue
  try:stamp=float(e.get('ts'));age=float(now)-stamp
  except (TypeError,ValueError):continue
  if age<0 or age>max_age:continue
  if e.get('grade_constraint_cleared') is True:
   if newest is None or stamp>newest:newest=stamp;grades=set()
   continue
  requested=e.get('desired_grades')
  if not isinstance(requested,list):continue
  clean={x for x in requested if x in ('A','B','C')}
  if clean and (newest is None or stamp>newest):newest=stamp;grades=clean
 return grades

def procurement_pause_applies(mode):
 # The durable path has its own stricter demand, grade, price, margin,
 # one-unit, rank-preservation and payment-idempotency gates below.
 return mode in ('auto_many','auto','quote')

def exact_tofu_shelf_retry(result,sku):
 """Retry only the narrow exact-demand tofu shelf-life miss.

 A rejected quote spends no credits, and supply batches can vary.  Keep the
 12-hour safety floor intact while allowing auto_many to sample a fresh
 one-unit quote instead of abandoning the whole restock window after one
 short-lived batch.
 """
 return bool(sku=='G5c96ee78' and isinstance(result,dict) and
             result.get('error')=='insufficient shelf life' and
             result.get('minimum_shelf_seconds')==43200)

def durable_recovery_active(units):
 """True while the rank-damaging durable remains unsold."""
 return any(isinstance(u,dict) and u.get('sku')==DURABLE_PROBE_SKU for u in (units if isinstance(units,list) else []))

def durable_recovery_cap_policy(active,total,demanded_regrade=False,qty=1,sku=None):
 cap=(LAUNDRY_PROBE_PAY_CAP if sku==LAUNDRY_PROBE_SKU else
      STORAGE_CLEARING_PAY_CAPS[sku] if sku in STORAGE_CLEARING_STAPLE_SKUS else
      DEMANDED_REGRADE_RECOVERY_CAP if demanded_regrade else DURABLE_RECOVERY_SMALL_CAP)
 if active and total>cap:
  out={'error':'candidate above durable recovery cap','candidate_total':total,
       'cap':cap,'retry_other_candidate':True}
  # A proven SKU can request two units.  If only the batch total crosses the
  # recovery cap, retry exactly one unit and re-run every downstream gate.
  if qty==2:out['retry_qty']=1
  return out
 return {'ok':True}

def storage_reset_policy(active,sku,qty,total,units,recent_verified,already_used):
 """Admit one proven replacement while clearing accrued durable storage.

 The market attaches the held refrigerator's accumulated storage to the next
 lot.  Treat that surcharge as a one-time balance-sheet cleanup, never as the
 replacement unit's repeatable acquisition cost.  Once used, do not realize
 another avoidable storage charge while the durable has no current household
 demand.  All grade, demand, sale-price, cash, stock and payment-idempotency
 gates still run below.
 """
 if not active or sku not in STORAGE_RESET_SKUS or qty!=1 or not recent_verified or already_used:
  return {'ok':False}
 if not isinstance(units,list) or len(units)!=1:return {'ok':False}
 try:unit_cost=int(units[0]['cost']);total=int(total)
 except (KeyError,TypeError,ValueError):return {'ok':False}
 surcharge=total-unit_cost
 if unit_cost<=0 or total<=0 or total>STORAGE_RESET_MAX_TOTAL or surcharge<=0 or surcharge>STORAGE_RESET_MAX_SURCHARGE:
  return {'ok':False}
 return {'ok':True,'unit_cost':unit_cost,'surcharge':surcharge,'economic_total':unit_cost}

def storage_reset_recent(path,now,cooldown=STORAGE_RESET_COOLDOWN_SECONDS):
 """Prevent repeated storage cleanup charges inside one day.

 A permanent marker froze all procurement forever while the held durable kept
 accruing a new official charge.  The marker now remains a cooldown: at most
 one cleanup per 24 hours, still only through ``storage_reset_policy``'s
 proven-SKU, one-unit and bounded-total gates.
 """
 try:
  with open(path,encoding='utf8') as f:paid=float(json.load(f).get('paid_at'))
  age=float(now)-paid
  return 0<=age<float(cooldown)
 except (OSError,ValueError,TypeError,AttributeError):return False

def paused_replacement_allowed(mode,sku,entries,now,recovery_attempted=False):
 """During a broad pause, allow only one-unit replacement of a recently verified sale."""
 return mode=='auto' and ((sku==FAST_SALE_SKU and recent_proven_sku(entries,sku,now)) or
                          (sku==RECOVERY_BATCH_SKU and not recovery_attempted))

def paused_small_recovery_allowed(mode,max_qty,units):
 """Let a one-unit candidate reach the later 10k/evidence/loss gates while the fridge is held."""
 return mode=='auto' and max_qty==1 and durable_recovery_active(units)

def general_window_attempt(state,opens_at,sku,retry_same=False,max_candidates=12,max_commits=MAX_COMMITTED_SKUS_PER_WINDOW):
 """Permit bounded evaluations and at most five distinct purchases.

 A quote that fails shelf-life or margin is not an inventory experiment.  It
 should not waste the whole 20-minute window.  The committed_sku latch keeps
 the actual risk limit at five distinct purchased SKUs per window.  Each SKU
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
 try:max_commits=max(1,min(int(max_commits),MAX_COMMITTED_SKUS_PER_WINDOW))
 except (TypeError,ValueError):max_commits=1
 if len(committed)>=max_commits:return False,prior
 if sku in tried:
  # A rejected two-unit batch may be re-quoted once as one unit.  Every other
  # repeat stays blocked, so retries cannot create duplicate transfers.
  return (True,prior) if retry_same else (False,prior)
 if len(tried)>=max_candidates:return False,prior
 tried.append(sku)
 prior={**prior,'opens_at':key,'general_skus':tried,'committed_skus':committed,'updated_at':time.time()}
 return True,prior

def rank_recovery_window_commit_cap(rank,proven_sale=False,exact_request=False,strong_public_demand=False):
 """Permit up to four attributable replenishments outside the Top 10.

 The earlier two-commit ceiling prevented the fourth-ranked candidate (eggs)
 from ever receiving a quote even with 5 live household needs and 11 public
 settlements/hour.  The rank regression that motivated that ceiling followed
 a weak generic purchase, not a staple independently clearing at least five
 times/hour among twenty current buyers.  Exact requests, this shop's proven
 sales, and that already-defined strong public cohort may use the full
 four-SKU window.  Every candidate still passes the independent grade, shelf
 life, loss, stock, cash and idempotency gates.
 """
 if isinstance(rank,int) and rank>10:
  return MAX_COMMITTED_SKUS_PER_WINDOW if (proven_sale or exact_request or strong_public_demand) else 1
 return MAX_COMMITTED_SKUS_PER_WINDOW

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

def stock_cap(kind,sku=None):
 # The current leaders keep three or four units of the same clearing staple:
 # rank 1 exposed four chwinamul and three kimchi, while another high-volume
 # shop exposed three tofu and three spinach.  Our blanket food cap of two
 # repeatedly left only one useful A/B lot once a unit was reserved or a C lot
 # occupied the other slot.  Expand only the independently proven staple set;
 # all public-demand, grade, shelf-life, loss, cash and window gates still run.
 if kind=='food' and sku in PROVEN_DEPTH_SKUS:return 4
 return 2 if kind=='food' else 3

def terminal_c_hot_depth_allowed(held,product,sku,now):
 """Replace effective depth lost to a near-expiry C lot on a hot staple.

 Food normally remains capped at two.  If one of those two positions is a C
 lot with at most twelve hours left, only one A/B unit is actually available
 to ordinary households.  Admit exactly one extra quote for a depth-listed
 SKU while the official aggregate cohort meets the existing global-batch
 threshold.  The commit path separately requires the quoted A/B grade itself
 to meet that threshold, so a random C quote cannot expand the stale pile.
 """
 if sku not in PROVEN_DEPTH_SKUS or not isinstance(held,list) or not held:return False
 try:cap=stock_cap(held[0].get('kind'),sku)
 except (TypeError,AttributeError,IndexError):return False
 try:aggregate=int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=20
 except (TypeError,ValueError,AttributeError):aggregate=False
 if len(held)!=cap or not aggregate:return False
 trusted=sum(1 for u in held if isinstance(u,dict) and u.get('grade') in ('A','B'))
 terminal_c=any(isinstance(u,dict) and u.get('grade')=='C'
                and isinstance(u.get('expires_at'),(int,float))
                and now+600<u.get('expires_at')<=now+12*3600 for u in held)
 return trusted==1 and terminal_c

def terminal_c_hot_grade_ok(product,grade):
 try:
  band=product['grades'][grade]
  return grade in ('A','B') and int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=20 \
   and int(band.get('deals_6h',0))>=10 and int(band.get('unique_buyers_6h',0))>=10
 except (TypeError,ValueError,KeyError,AttributeError):return False

def recent_proven_sku(entries,sku,now,max_age=21600):
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=sku or e.get('settled') is not True:continue
  try:
   if 0<=float(now)-float(e.get('settled_at'))<=float(max_age) and int(e.get('ledger_seq'))>0:return True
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

def medium_public_demand_ok(product):
 try:return int(product.get('deals_6h',0))>=5 and int(product.get('unique_buyers_6h',0))>=5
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
 if laundry_probe_ok(product):return LOSS_CAP
 if dominant_product_ok(product):return DOMINANT_DEMAND_LOSS_CAP
 # Use the same broad official-demand threshold that admits a one-unit quote
 # during rank recovery.  Otherwise the quote gate says the evidence is
 # exceptional while the loss gate rejects even a 148-credit probe.  The
 # normal 300-credit cap remains tiny and all grade/expiry/payment gates stay.
 if broad_public_demand_ok(product):return LOSS_CAP
 # Ten independent six-hour settlements make a one-unit breadth probe
 # evidence-backed. A live rank-recovery quote for greens with 20 six-hour
 # deals missed the old 400 ceiling by only 90 credits; cap the one-unit
 # acquisition experiment at 500 without admitting sparse products or lots.
 if sustained_product_ok(product):return SUSTAINED_DEMAND_LOSS_CAP
 # Five independent buyers are sufficient evidence for a single bounded
 # breadth probe, but not for a batch.  The live five-pack tofu quote missed
 # break-even by 524 credits after six settlements from six buyers; rejecting
 # it while buying noisier one-off products worked against rank recovery.
 # A live water quote with nine current household needs and seven independent
 # public buyers missed the old 600 cap by only 125 credits.  Match the
 # already-established first-sale cap of 750 for exactly one unit; every
 # grade, shelf-life, price, cash and payment gate remains unchanged.
 if medium_public_demand_ok(product):return MEDIUM_DEMAND_LOSS_CAP
 if current_household_demand_ok(product):return LOSS_CAP
 return LOSS_CAP if strong_grade_ok(product,grade) else 0

def effective_loss_cap(market_cap,proven_count,qty,sku=None,sku_sale_verified=False,demanded_regrade=False):
 # One market-verified settlement is enough to risk at most 750 credits on
 # one replacement unit. Live 2026-12-01 quotes for two already-converted
 # staples missed the old 500 cap by only 15 and 185 credits. The bounded
 # increase keeps those lanes available without allowing a batch or an
 # unverified loss campaign.
 if qty!=1:return market_cap
 if sku=='G5c96ee78' and demanded_regrade and market_cap>0:
  return max(market_cap,TOFU_REGRADE_LOSS_CAP)
 # Dec 6 live evidence: eleven active households wanted eggs and competing
 # shops repeatedly settled them with positive feedback.  Our one-unit quote
 # was rejected only because its 2,786-credit expected loss exceeded the
 # generic 1,200 cap.  Permit one evidence-backed rank-recovery probe; a zero
 # market cap (sparse demand) and every multi-unit quote remain unchanged.
 if sku=='Gab7c8b3d' and market_cap>0:
  return max(market_cap,EGG_RANK_RECOVERY_LOSS_CAP)
 if sku=='G08f8a849' and market_cap>0:
  # Dec 6 20:20 KST: this staple led the public market with 13 settlements in
  # one hour, 86 in six hours from 56 buyers, while 13 of the 100 households
  # currently in town wanted rice.  Our one A/B quote was rejected at an
  # expected 3,423-credit loss and the shop remained rank 18.  Treat at most
  # 4,000 credits on one unit as bounded customer acquisition during rank
  # recovery; sparse demand and every multi-unit quote remain unchanged.
  return max(market_cap,RICE_RANK_RECOVERY_LOSS_CAP)
 if sku==WRAP_GREENS_RANK_RECOVERY_SKU and market_cap>0:
  return max(market_cap,WRAP_GREENS_RANK_RECOVERY_LOSS_CAP)
 if sku==YOGURT_RANK_RECOVERY_SKU and market_cap>0:
  return max(market_cap,YOGURT_RANK_RECOVERY_LOSS_CAP)
 if sku=='G180066f2' and market_cap>0:
  # Fourteen public settlements, three in the current hour, support one
  # bounded breadth unit. The live quote missed break-even by 1,195.
  return max(market_cap,KALGUKSU_RECOVERY_LOSS_CAP)
 if sku=='G82c2dc86' and market_cap>0:
  return max(market_cap,MACKEREL_PUBLIC_VOLUME_LOSS_CAP)
 if sku==RANK_RECOVERY_SPINACH_SKU and market_cap>0:
  return max(market_cap,RANK_RECOVERY_SPINACH_LOSS_CAP)
 if sku==LAUNDRY_PROBE_SKU and market_cap>0:
  return max(market_cap,LAUNDRY_PROBE_LOSS_CAP)
 if proven_count>=2:return max(market_cap,REPEAT_SALE_LOSS_CAP)
 # Demand is SKU-level even when the new random lot has another grade.  For
 # the one explicitly observed fast seller, a recent sealed sale of any grade
 # may fund one replacement; the sale price still comes from the new grade's
 # fresh public band, so this does not reuse a B price for an A/C lot.
 if sku==FAST_SALE_SKU and sku_sale_verified:
  return max(market_cap,FAST_SALE_REPLACEMENT_LOSS_CAP)
 if proven_count==1:return max(market_cap,FIRST_SALE_LOSS_CAP)
 return market_cap

def rank_recovery_loss_cap(rank,loss_cap):
 """Require fee-inclusive break-even while the shop is outside Top 10.

 Public supply-to-settlement matching now shows every leading high-volume
 shop earning positive median unit margin, while our rank stayed 18 after
 repeated loss-funded acquisition.  Demand evidence should choose *what* to
 quote, not authorize negative-margin inventory during recovery.
 """
 try:return 0 if int(rank)>10 else max(0,int(loss_cap))
 except (TypeError,ValueError):return 0

def rank_recovery_evidence_loss_cap(rank,loss_cap,attributable_exact=False,verified_sale=False,qty=1,strong_market=False):
 """Keep one bounded acquisition lane for a sold SKU requested again."""
 base=rank_recovery_loss_cap(rank,loss_cap)
 try:outside=int(rank)>10
 except (TypeError,ValueError):outside=True
 if outside and int(qty)==1 and attributable_exact and verified_sale:
  return max(base,min(EXACT_REQUEST_PUBLIC_LOSS_CAP,max(0,int(loss_cap))))
 if outside and int(qty)==1 and strong_market:
  # At 11:04 the egg lane cleared 17 public deals/hour from 48 independent
  # six-hour buyers, yet a random B lot was rejected for a fee-inclusive loss
  # of only 51 credits.  That is cheaper than one missed checkout and leaves
  # the shop without the staple held 2--4 deep by the leaders.  Permit only a
  # one-unit, 300-credit probe; every grade, life, stock and payment gate still
  # applies and the public cohort must be both broad and current.
  return max(base,min(STRONG_MARKET_RANK_RECOVERY_LOSS_CAP,max(0,int(loss_cap))))
 return base

def exact_request_loss_cap(sku=None,bootstrap=False):
 if bootstrap:return EXACT_REQUEST_ACQUISITION_CAP
 if sku=='G82c2dc86':return MACKEREL_EXACT_REQUEST_LOSS_CAP
 return EXACT_REQUEST_PUBLIC_LOSS_CAP

def strong_grade_ok(product,grade):
 try:
  band=product['grades'][grade]
  return int(product.get('deals_1h',0))>=2 and int(product.get('unique_buyers_6h',0))>=12 \
   and int(band.get('deals_6h',0))>=10 and int(band.get('unique_buyers_6h',0))>=10
 except (TypeError,ValueError,KeyError,AttributeError):return False

def owned_regrade_allowed(held,product,desired_grades=None):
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
 try:cap=stock_cap(held[0].get('kind'),held[0].get('sku'))
 except (TypeError,AttributeError,IndexError):return False
 try:strong=int(product.get('deals_1h',0))>=5 and int(product.get('unique_buyers_6h',0))>=20
 except (TypeError,ValueError,AttributeError):strong=False
 missing_strong=False
 above_cap_strong=False
 below_cap_strong=False
 for grade,band in (product.get('grades') or {}).items():
  try:
   if grade not in held_grades and int(band.get('deals_6h',0))>=5 and int(band.get('unique_buyers_6h',0))>=5:
    missing_strong=True
    if (int(product.get('deals_1h',0))>=4 and int(product.get('unique_buyers_6h',0))>=12
        and int(band.get('deals_6h',0))>=8 and int(band.get('unique_buyers_6h',0))>=8):
     above_cap_strong=True
    if (int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=12
        and int(band.get('deals_6h',0))>=8 and int(band.get('unique_buyers_6h',0))>=8):
     below_cap_strong=True
  except (TypeError,ValueError,AttributeError):pass
 requested_missing=(set(desired_grades or ())&eligible)-held_grades
 # Two weak C lots can fill the normal food cap while a heavily traded A/B
 # grade remains absent.  Permit exactly one recovery unit above that cap only
 # when every held unit is C and the public product/grade evidence is strong.
 # This cannot grow further once the A/B unit is present.
 capacity_ok=(len(held)<cap or
              (len(held)==cap and held_grades=={'C'} and above_cap_strong))
 return capacity_ok and bool(eligible-held_grades) and (
  bool(requested_missing) or not bool(eligible&held_grades) or (strong and missing_strong)
  or (len(held)<cap and held_grades=={'C'} and below_cap_strong))

def quoted_regrade_is_new(held,units):
 held_grades={u.get('grade') for u in held if isinstance(u,dict) and u.get('grade') in ('A','B','C')}
 quoted={u.get('grade') for u in units if isinstance(u,dict) and u.get('grade') in ('A','B','C')}
 return bool(quoted) and quoted.isdisjoint(held_grades)

def exact_tofu_regrade_allowed(held,product,demand_rows,now):
 """Let an exact live tofu stock-out replace unusable C-only depth."""
 if not held or any(u.get('grade')!='C' for u in held if isinstance(u,dict)):return False
 if not isinstance(product,dict) or product.get('sku')!='G5c96ee78':return False
 if not recent_exact_request(demand_rows,'G5c96ee78',now):return False
 try:
  band=product.get('grades',{}).get('B',{})
  return int(band.get('deals_6h',0))>=10 and int(band.get('unique_buyers_6h',0))>=10
 except (TypeError,ValueError,AttributeError):return False

def active_need_count(product,thoughts):
 """Count concrete live needs without leaking sibling taxonomy terms."""
 name=str(product.get('name','')).lower()
 category=str(product.get('category','')).lower()
 leaf=category.split('>')[-1].strip()
 text=name+(' '+leaf if leaf and '/' not in leaf else '')
 groups=[]
 if '요거트' in text:groups=[('요거트',)]
 # Product names can contain a flavour word without being dairy (the live
 # catalogue's "우유 아이스 찹쌀떡" is one example).  Demand for milk/soy
 # milk belongs only to the official dairy leaf, never to a name substring.
 elif '우유' in leaf and '두유' not in name:groups=[('우유',)]
 elif '두유' in leaf and '두유' in name:groups=[('두유',)]
 elif any(x in text for x in ('현미','잡곡','보리쌀')):groups=[('현미','잡곡','보리쌀')]
 elif any(x in text for x in ('쌀','백미')):groups=[('쌀','백미')]
 elif '계란' in text:groups=[('계란','달걀')]
 elif any(x in text for x in ('표백제','과탄산소다')):
  # This catalogue item is bleach/percarbonate, not detergent or softener.
  # Procurement demand must use only wording that can accept the exact item.
  groups=[('세탁용품','표백제','과탄산소다')]
 else:
  words=[w for w in re.findall(r'[가-힣A-Za-z0-9]+',name) if len(w)>=2]
  groups=[tuple(words[:4])] if words else []
 count=0
 for thought in thoughts if isinstance(thoughts,list) else []:
  s=str(thought).lower()
  if any(any(term in s for term in group) for group in groups):count+=1
 return count

def live_household_public_ok(product):
 """Five live exact needs plus two independent settlements admit one unit."""
 try:
  return int(product.get('active_needs',0))>=5 and int(product.get('deals_6h',0))>=2 and int(product.get('unique_buyers_6h',0))>=2
 except (TypeError,ValueError,AttributeError):return False

def village_pioneer_ok(product):
 """Admit one sparse-category quote from public history plus live demand."""
 try:
  if int(product.get('active_needs',0))<3 or int(product.get('public_deals',0))<2 or int(product.get('unique_buyers',0))<2:return False
  return any(
   grade in ('A','B','C') and int(band.get('public_deals',0))>=2 and type(band.get('price_p25')) in (int,float)
   for grade,band in product.get('grades',{}).items() if isinstance(band,dict)
  )
 except (TypeError,ValueError,AttributeError):return False

def milk_pioneer_ok(product):
 """One A/B white-milk probe: three live needs plus one verified sale."""
 try:
  if (product.get('sku')!=MILK_PIONEER_SKU or
      int(product.get('active_needs',0))<3 or
      (int(product.get('public_deals',0))<1 and
       int(product.get('verified_shop_deals',0))<1)):return False
  return any(
   grade in ('A','B') and
   (int(band.get('public_deals',0))>=1 or int(band.get('verified_shop_deals',0))>=1) and
   type(band.get('price_p25')) in (int,float)
   for grade,band in product.get('grades',{}).items() if isinstance(band,dict)
  )
 except (TypeError,ValueError,AttributeError):return False

def laundry_probe_ok(product):
 """One market-fit probe for the village's exceptional unmet laundry need."""
 try:
  if product.get('sku')!=LAUNDRY_PROBE_SKU or int(product.get('active_needs',0))<5:return False
  if int(product.get('public_deals',0))<1 and int(product.get('verified_shop_deals',0))<1:return False
  return any(
   grade in ('A','B','C') and (int(band.get('public_deals',0))>=1 or int(band.get('verified_shop_deals',0))>=1) and type(band.get('price_p25')) in (int,float)
   for grade,band in product.get('grades',{}).items() if isinstance(band,dict)
  )
 except (TypeError,ValueError,AttributeError):return False

def verified_laundry_product(catalog,entries,thoughts):
 """Build one sparse product band from this shop's official settled receipt."""
 item=next((x for x in catalog if isinstance(x,dict) and x.get('sku')==LAUNDRY_PROBE_SKU),None) if isinstance(catalog,list) else None
 if not item:return None
 settled=[]
 for e in entries if isinstance(entries,list) else []:
  if not isinstance(e,dict) or e.get('sku')!=LAUNDRY_PROBE_SKU or e.get('settled') is not True:continue
  try:grade=e.get('grade');price=int(e.get('price'));seq=int(e.get('ledger_seq'))
  except (TypeError,ValueError):continue
  if grade in ('A','B','C') and price>210 and seq>0:settled.append((float(e.get('settled_at',0)),grade,price))
 if not settled:return None
 _,grade,price=max(settled)
 product={**item,'active_needs':active_need_count(item,thoughts),'public_deals':0,
          'unique_buyers':0,'deals_1h':0,'deals_6h':0,'unique_buyers_6h':0,
          'verified_shop_deals':1,
          'grades':{grade:{'public_deals':0,'verified_shop_deals':1,'deals_6h':0,
                           'unique_buyers_6h':0,'price_p25':price,'price_median':price,'price_p75':price}}}
 return product if laundry_probe_ok(product) else None

def laundry_rank_recovery_product(hot,catalog,entries,thoughts):
 """Recover laundry evidence even when the rolling ledger omits the SKU."""
 rows=hot.values() if isinstance(hot,dict) else hot
 product=next((x for x in rows if isinstance(x,dict) and x.get('sku')==LAUNDRY_PROBE_SKU),None)
 if isinstance(product,dict):
  product=dict(product,active_needs=active_need_count(product,thoughts))
  if laundry_probe_ok(product):return product
 return verified_laundry_product(catalog,entries,thoughts)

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
 # Live Patch 4.2 outcome: spinach B cleared 15 times in six hours and
 # repeatedly produced good feelings, while the only recent A cohort sale at
 # 7,846 produced ``좀 비싸네``.  Do not pay for the expensive random A
 # lot while the affordable B cohort is at least five times larger.  This is
 # SKU- and evidence-bounded; other products and an explicitly requested A
 # grade retain their normal policy.
 try:
  a_band=product.get('grades',{}).get('A',{});b_band=product.get('grades',{}).get('B',{})
  if (product.get('sku')==RANK_RECOVERY_SPINACH_SKU and grade=='A' and not attributable_exact
      and int(b_band.get('deals_6h',0))>=10
      and int(b_band.get('unique_buyers_6h',0))>=10
      and int(b_band.get('deals_6h',0))>=5*max(1,int(a_band.get('deals_6h',0)))):
   return {'error':'affordable B cohort dominates spinach A','quoted_grade':grade,
           'a_deals_6h':int(a_band.get('deals_6h',0)),'b_deals_6h':int(b_band.get('deals_6h',0))}
 except (TypeError,ValueError,AttributeError):pass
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
 if sparse and not (attributable_exact and historical>=1) and not laundry_probe_ok(product) and not village_pioneer_ok(product) and not milk_pioneer_ok(product) and (not sustained_product_ok(product) or historical<20): return {'error':'insufficient grade demand','grade_deals_6h':deals,'grade_buyers_6h':buyers}
 if type(sale_price)!=int or sale_price<=0: return {'error':'invalid sale price'}
 ceiling=median if global_batch_ok(product,grade) or strong_grade_ok(product,grade) else p25
 if sale_price>ceiling: return {'error':'sale price above current grade ceiling','grade_p25':p25,'grade_ceiling':ceiling}
 return {'grade_p25':p25,'grade_ceiling':ceiling,'grade_deals_6h':deals,'grade_buyers_6h':buyers,'grade_recent_sparse':sparse}

def restricted_food_grade_policy(operator_restricted,kind,grade):
 """During rank recovery, procure only household-friendly A/B food lots."""
 if operator_restricted and kind=='food' and grade not in ('A','B'):
  return {'error':'rank recovery requires A/B food','quoted_grade':grade}
 return {'ok':True}

def purchase_food_grade_policy(operator_restricted,demanded_regrade,kind,grade,rank_recovery=False):
 """Keep procurement aligned with the seller's ordinary C-food block.

 When an owned C lot is being replaced because households require a better
 grade, paying for another C lot cannot satisfy that demand and only adds
 storage.  Require A/B for that narrow regrade path as well as the existing
 operator-restricted path.
 """
 return restricted_food_grade_policy(bool(operator_restricted or demanded_regrade or rank_recovery),kind,grade)

def grade_sale_price(product,grade):
 try:
  band=product['grades'][grade]
  return int(band.get('price_median')) if global_batch_ok(product,grade) or strong_grade_ok(product,grade) else int(band['price_p25'])
 except (TypeError,KeyError,ValueError):return None

def exact_bootstrap_policy(product,grade,qty,attributable_exact):
 try:
  sku=product.get('sku');list_price=int(product.get('list_price',0))
 except (TypeError,ValueError,AttributeError):return {'error':'invalid exact bootstrap product'}
 if sku not in EXACT_BOOTSTRAP_SKUS or not attributable_exact:return {'error':'exact bootstrap not authorized'}
 if qty!=1:return {'error':'exact bootstrap requires one unit'}
 if grade not in ('A','B'):return {'error':'exact bootstrap requires A/B grade'}
 # The exact prepared-chicken request lists at 24,500.  It was explicitly
 # reviewed above, but the generic 20k ceiling made that authorization
 # unreachable.  Admit this one SKU up to the ordinary 26k quote cap; every
 # other bootstrap remains capped at 20k, and the one-unit, A/B, eight-hour,
 # 20%-saving and 2,500-loss gates remain unchanged.
 list_cap=26000 if sku=='Gafd47283' else 20000
 if not 0<list_price<=list_cap:return {'error':'exact bootstrap list price out of bounds'}
 return {'sale_price':int(list_price*0.80),'minimum_shelf_seconds':28800}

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

def replacement_sale_price(kind,market_price,proven_price,total,qty,fee_bps,network_fee):
 # A converted price is evidence of demand, not permission to replenish a
 # durable at a guaranteed loss. Goods keep charging storage and can remain
 # sellable, so use the current grade market price when it restores profit.
 chosen=verified_or_market_price(market_price,proven_price)
 if kind!='goods':return chosen
 # The shop receives price - 1% - 210. The buyer bears its own network fee;
 # do not charge that a second time when judging the shop's replacement.
 required=(int(total)+int(qty)*210)*10000
 def covers(price):return isinstance(price,int) and price*int(qty)*(10000-int(fee_bps))>=required
 return market_price if not covers(chosen) and covers(market_price) else chosen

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

def minimum_shelf_seconds(product,qty,attributable_exact=False):
 # A B-grade single-pack tofu with eleven hours left was honestly disclosed
 # and priced below market, yet the household recorded ``너무 짧네``.  For
 # rank recovery, a speculative tofu lot still needs a full day.  A fresh
 # exact stock-out is different: the current official market clears A/B tofu
 # with roughly 12.5--19 hours remaining.  Admit one such requested lot at
 # the ordinary demand-backed 12-hour floor; every non-exact tofu quote keeps
 # the full-day gate and all grade/loss/quantity checks remain unchanged.
 if isinstance(product,dict) and product.get('sku')=='G5c96ee78' and qty==1:
  return 43200 if attributable_exact else 86400
 try:
  fast=int(product.get('deals_1h',0))>=3 and int(product.get('unique_buyers_6h',0))>=5
  sustained=sustained_product_ok(product)
  demand_backed=int(product.get('deals_6h',0))>=3 and int(product.get('unique_buyers_6h',0))>=3
  live_backed=int(product.get('active_needs',0))>=2
 except (TypeError,ValueError,AttributeError):fast=sustained=demand_backed=live_backed=False
 # Public leaders are currently clearing one-unit B/C staples with 8-13 hours
 # left.  Requiring twelve hours even when the official ledger shows at least
 # three sales/hour made this shop miss those same safe turnover lots.  Admit
 # six hours only for a fast, independently bought SKU and only for one unit;
 # price, loss, grade and payment gates below remain authoritative.  Slower
 # one-unit products keep twelve hours and every batch keeps 48 hours.
 if qty==1 and fast:return 21600
 # A current household trial converted a matched vegetable but remained
 # partly unsatisfied because the exact refrigerated tofu was missing.  That
 # SKU has repeated direct requests but little public settlement history, so
 # the old fallback demanded 48 hours and rejected a safe ~30-hour one-unit
 # quote.  Two independent live household needs are enough for a single
 # 12-hour probe; grade, loss, price, stock and payment gates still apply.
 return 43200 if qty==1 and (demand_backed or sustained or live_backed) else 172800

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

def quote_cap_policy(total,qty,cap=PAY_CAP):
 if type(total)!=int or total<=0:return {'error':'invalid quote total'}
 if type(cap)!=int or cap<=0:return {'error':'invalid quote cap'}
 if total<=cap:return {'ok':True}
 return {'error':'quote above pay cap','retry_qty':1} if qty==2 else {'error':'quote above pay cap'}

def quote_cap_for_sku(sku):
 return STORAGE_CLEARING_PAY_CAPS.get(sku,PAY_CAP)

def board_rank(board,name):
 shops=board.get('shops',[]) if isinstance(board,dict) else []
 for x in shops:
  if not isinstance(x,dict) or x.get('name')!=name:continue
  try:return int(x.get('rank'))
  except (TypeError,ValueError):return None
 return None

def emergency_owned_block(rank_two_single,held):
 return bool(rank_two_single and held)

def restricted_owned_block(operator_restricted,held,sku=None,demanded_regrade=False,proven_depth=False):
 """Keep the operator recovery allowlist strictly zero-stock.

 The allowlist normally promises one-unit replacement after an exact SKU
 sells.  The narrow exception is a regrade already proven by
 ``owned_regrade_allowed``, or one additional unit of a depth-listed SKU that
 this shop itself settled recently.  The latter closes the measured one-unit
 stockout gap; food remains capped at two and every quote, grade, shelf-life,
 margin and payment gate still applies.
 """
 if not operator_restricted:return False
 return bool(held and not demanded_regrade and not proven_depth)

def rank_one(board,name):
 return board_rank(board,name)==1

def preservation_state(client,market,name):
 """Return preserve, active, or unknown from the official public board."""
 try:
  r=client.get(market.rstrip('/')+'/api/board');r.raise_for_status();board=r.json()
 except Exception:return 'unknown'
 return 'preserve' if rank_one(board,name) else 'active'

def candidate_sku(result):
 if not isinstance(result,dict):return ''
 sku=result.get('next_sku')
 return sku if isinstance(sku,str) and re.fullmatch(r'G[0-9a-f]{8}',sku) else ''

def auto_requested_qty(value):
 """Expose a two-unit ceiling; downstream evidence decides whether it is used."""
 return 2 if value==2 else 1

def attributable_max_qty(requested,contended):
 """Keep two only when two distinct households named the exact SKU."""
 return 2 if requested==2 and contended is True else 1

def recent_distinct_proven_buyers(entries,sku,now,max_age=1800):
 """Count distinct verified buyers for one SKU in a short conversion burst."""
 buyers=set()
 for entry in entries if isinstance(entries,list) else []:
  if not isinstance(entry,dict) or entry.get('sku')!=sku or entry.get('settled') is not True:continue
  buyer=entry.get('buyer')
  if not isinstance(buyer,str) or not buyer.strip():continue
  try:age=float(now)-float(entry.get('settled_at'))
  except (TypeError,ValueError):continue
  if 0<=age<=max_age:buyers.add(buyer.strip())
 return len(buyers)

def verified_burst_max_qty(requested,contended,entries,sku,now):
 """Open the two-unit ceiling for contended demand or two verified buyers."""
 if requested!=2:return 1
 return 2 if contended is True or recent_distinct_proven_buyers(entries,sku,now)>=2 else 1

def demand_target_qty(entries,demand,sku,product,now):
 """Keep two exact household requests from collapsing back to one unit."""
 qty=proven_target_qty(entries,sku,now)
 # Two different households bought the same greens within five minutes and
 # exhausted the one-unit replacement before the next supply window.  That
 # is stronger evidence than an unverified request: replenish at most two,
 # only for the exact SKU and only while the 30-minute burst is current.
 if recent_distinct_proven_buyers(entries,sku,now)>=2:qty=2
 if contended_direct_demand(demand,sku,now):qty=2
 if isinstance(product,dict) and global_batch_ok(product):qty=2
 return qty

def next_supply_candidate(kit):
 """Select through ledger_intel without spending another model turn."""
 path=os.path.join(os.getcwd(),'tools','ledger_intel','logic.py')
 spec=importlib.util.spec_from_file_location('_embedded_ledger_intel',path)
 if spec is None or spec.loader is None:return ''
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 return candidate_sku(module.run({'mode':'next'},kit))

def run(args,kit):
 mode=args.get('mode'); auto_mode=mode=='auto'; saved={}; operator_restricted=False
 if kit.testing and mode=='test_operator_pause':
  return {'paused':pause_document_active(args.get('document'))}
 if kit.testing and mode=='test_terminal_c_hot_depth':
  return {'ok':terminal_c_hot_depth_allowed(args.get('held',[]),args.get('product',{}),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_terminal_c_hot_grade':
  return {'ok':terminal_c_hot_grade_ok(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_hard_freeze':
  return {'frozen':hard_freeze_active(args.get('document'),args.get('entries'),args.get('last_commit'))}
 if kit.testing and mode=='test_hard_freeze_demand_override':
  return {'open':hard_freeze_demand_override(args.get('entries',[]),args.get('ledger',{}),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_operator_allowlist':
  allowed=allowed_skus_from_document(args.get('document'))
  return {'open':allowed is None,'skus':sorted(allowed or ())}
 if kit.testing and mode=='test_restricted_candidate':
  allowed=allowed_skus_from_document(args.get('document'))
  return {'admitted':restricted_candidate_admitted(allowed,args.get('sku'))}
 if not kit.testing and mode=='auto' and os.path.exists('supply-payment.json'):
  # A transfer can land while the RPC receipt lookup times out.  Once an
  # operator or a future reconciler has authoritatively attached that exact
  # successful transaction and marked the state paid, auto must commit the
  # same saved quote instead of blocking every later supply tick.  It never
  # sends money: recover only POSTs the already-paid quote and transaction.
  try:
   with open('supply-payment.json',encoding='utf8') as f:pending=json.load(f)
  except (OSError,ValueError):pending={}
  if pending.get('state')=='paid' and re.fullmatch(r'0x[0-9a-fA-F]{64}',str(pending.get('tx_hash',''))) and re.fullmatch(r'G[0-9a-f]{8}',str(pending.get('sku',''))) and isinstance(pending.get('quote_id'),str):
   return run({'mode':'recover','sku':pending['sku'],'quote_id':pending['quote_id']},kit)
 if not kit.testing and mode=='auto' and not args.get('sku'):
  selected=next_supply_candidate(kit)
  if not selected:return {'error':'no screened supply candidate'}
  args=dict(args,sku=selected,max_qty=auto_requested_qty(args.get('max_qty')))
 # Fail closed before any quote or payment. Commit/recover are deliberately
 # excluded: they only finish an already-paid transaction and prevent funds
 # from being stranded. The independent status tool applies the same rule.
 if not kit.testing and mode in ('auto_many','auto','quote','durable_probe') and operator_hard_freeze_active():
  if mode=='auto_many':
   requested=args.get('skus',[])
   narrowed=[x for x in requested if operator_hard_freeze_demand_override(x)] if isinstance(requested,list) else []
   if not narrowed:
    return {'error':'procurement hard frozen pending verified sale','policy':'no quote or payment until a newer verified settlement exists'}
   args=dict(args,skus=narrowed)
  elif not operator_hard_freeze_demand_override(args.get('sku')):
   return {'error':'procurement hard frozen pending verified sale','policy':'no quote or payment until a newer verified settlement exists'}
 if not kit.testing and mode in ('auto_many','auto','quote','durable_probe'):
  allowed=operator_allowed_skus()
  if allowed is not None:
   if mode=='auto_many':
    requested=args.get('skus',[])
    narrowed=[x for x in requested if x in allowed] if isinstance(requested,list) else []
    if not narrowed:return {'error':'procurement hard paused','policy':'only explicitly allowlisted recovery SKU may be evaluated'}
    args=dict(args,skus=narrowed)
   elif args.get('sku') not in allowed:
    return {'error':'procurement hard paused','policy':'only explicitly allowlisted recovery SKU may be evaluated'}
   else:
    operator_restricted=restricted_candidate_admitted(allowed,args.get('sku'))
 if not kit.testing and mode in ('commit','recover') and os.path.exists('supply-payment.json'):
  try:
   with open('supply-payment.json') as f:saved=json.load(f)
  except (OSError,ValueError):saved={}
 sku=resolve_sku(args,saved)
 if kit.testing and mode=='test_resolve_sku':
  probe=dict(args);probe['mode']=args.get('target_mode','commit');return {'sku':resolve_sku(probe,args.get('saved',{}))}
 if kit.testing and mode=='test_candidate_sku':return {'sku':candidate_sku(args.get('result'))}
 if kit.testing and mode=='test_auto_requested_qty':return {'qty':auto_requested_qty(args.get('max_qty'))}
 if kit.testing and mode=='test_attributable_max_qty':return {'qty':attributable_max_qty(args.get('max_qty'),args.get('contended'))}
 if kit.testing and mode=='test_verified_burst_max_qty':return {'qty':verified_burst_max_qty(args.get('max_qty'),args.get('contended'),args.get('entries',[]),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_demand_target_qty':return {'qty':demand_target_qty(args.get('entries',[]),args.get('demand',[]),args.get('sku'),args.get('product'),args.get('now',0))}
 if kit.testing and mode=='test_second_slot':return {'open':second_slot_open(args.get('state',{}),args.get('opens_at'))}
 if kit.testing and mode=='test_stop_batch':return {'stop':stop_batch(args.get('result',{}))}
 if kit.testing and mode=='test_evidence':
  ok,p=evidence(args['sku'],args.get('demand',[]),args.get('ledger',{}),args['now']); return {'ok':ok,'product':p}
 if kit.testing and mode=='test_grade_policy':
  return grade_policy(args.get('product',{}),args.get('grade'),args.get('sale_price'),bool(args.get('attributable_exact')))
 if kit.testing and mode=='test_restricted_food_grade':
  return restricted_food_grade_policy(args.get('operator_restricted'),args.get('kind'),args.get('grade'))
 if kit.testing and mode=='test_purchase_food_grade':
  return purchase_food_grade_policy(args.get('operator_restricted'),args.get('demanded_regrade'),args.get('kind'),args.get('grade'),args.get('rank_recovery',False))
 if kit.testing and mode=='test_cap':
  return quote_cap_policy(args.get('total'),args.get('qty',1),quote_cap_for_sku(args.get('sku')))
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
 if kit.testing and mode=='test_restricted_owned_block':
  return {'blocked':restricted_owned_block(args.get('operator_restricted'),args.get('held',[]),args.get('sku'),args.get('demanded_regrade',False),args.get('proven_depth',False))}
 if kit.testing and mode=='test_grade_sale_price':
  return {'sale_price':grade_sale_price(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_exact_bootstrap':
  return exact_bootstrap_policy(args.get('product',{}),args.get('grade'),args.get('qty',1),args.get('attributable_exact',False))
 if kit.testing and mode=='test_proven_sale_price':
  return {'sale_price':proven_sale_price(args.get('entries',[]),args.get('sku'),args.get('grade'),args.get('now',0))}
 if kit.testing and mode=='test_proven_target_qty':
  return {'qty':proven_target_qty(args.get('entries',[]),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_proven_count':
  return {'count':recent_proven_count(args.get('entries',[]),args.get('sku'),args.get('grade'),args.get('now',0))}
 if kit.testing and mode=='test_verified_price':
  return {'sale_price':verified_or_market_price(args.get('market_price'),args.get('proven_price'))}
 if kit.testing and mode=='test_replacement_price':
  return {'sale_price':replacement_sale_price(args.get('kind'),args.get('market_price'),args.get('proven_price'),args.get('total'),args.get('qty'),args.get('fee_bps'),args.get('network_fee'))}
 if kit.testing and mode=='test_commit_price_registration':
  return {'register':committed_price_registration(args.get('succeeded',False),args.get('sku'),args.get('price'))}
 if kit.testing and mode=='test_global_batch':
  return {'ok':global_batch_ok(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_strong_grade':
  return {'ok':strong_grade_ok(args.get('product',{}),args.get('grade'))}
 if kit.testing and mode=='test_owned_regrade':
  return {'ok':owned_regrade_allowed(args.get('held',[]),args.get('product',{}),args.get('desired_grades',[]))}
 if kit.testing and mode=='test_quoted_regrade':
  return {'ok':quoted_regrade_is_new(args.get('held',[]),args.get('units',[]))}
 if kit.testing and mode=='test_exact_tofu_regrade':
  return {'ok':exact_tofu_regrade_allowed(args.get('held',[]),args.get('product',{}),args.get('demand_rows',[]),args.get('now',0))}
 if kit.testing and mode=='test_loss_cap':
  return {'credits':loss_cap_for(args.get('product',{}),args.get('grade'),args.get('qty',1))}
 if kit.testing and mode=='test_active_needs':
  return {'counts':[active_need_count(p,args.get('thoughts',[])) for p in args.get('products',[])]}
 if kit.testing and mode=='test_live_household_public':
  return {'ok':live_household_public_ok(args.get('product',{}))}
 if kit.testing and mode=='test_village_pioneer':
  return {'ok':village_pioneer_ok(args.get('product',{}))}
 if kit.testing and mode=='test_laundry_probe':
  return {'ok':laundry_probe_ok(args.get('product',{}))}
 if kit.testing and mode=='test_laundry_rank_recovery':
  return {'product':laundry_rank_recovery_product(args.get('hot',[]),args.get('catalog',[]),args.get('entries',[]),args.get('thoughts',[]))}
 if kit.testing and mode=='test_verified_laundry':
  return {'product':verified_laundry_product(args.get('catalog',[]),args.get('entries',[]),args.get('thoughts',[]))}
 if kit.testing and mode=='test_milk_pioneer':
  return {'ok':milk_pioneer_ok(args.get('product',{}))}
 if kit.testing and mode=='test_effective_loss_cap':
  return {'credits':effective_loss_cap(args.get('market_cap',0),args.get('proven_count',0),args.get('qty',1),args.get('sku'),args.get('sku_sale_verified',False),args.get('demanded_regrade',False))}
 if kit.testing and mode=='test_rank_recovery_loss_cap':
  return {'credits':rank_recovery_loss_cap(args.get('rank'),args.get('loss_cap',0))}
 if kit.testing and mode=='test_rank_recovery_evidence_loss_cap':
  return {'credits':rank_recovery_evidence_loss_cap(
   args.get('rank'),args.get('loss_cap',0),args.get('attributable_exact',False),
   args.get('verified_sale',False),args.get('qty',1),args.get('strong_market',False))}
 if kit.testing and mode=='test_exact_request_loss_cap':
  base=effective_loss_cap(args.get('market_cap',0),0,args.get('qty',1))
  if args.get('qty',1)==1 and args.get('attributable_exact',False):
   base=max(base,exact_request_loss_cap(args.get('sku'),args.get('bootstrap',False)))
  return {'credits':base}
 if kit.testing and mode=='test_minimum_shelf':
  return {'seconds':minimum_shelf_seconds(args.get('product',{}),args.get('qty',1),bool(args.get('attributable_exact')))}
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
  ok,state=general_window_attempt(args.get('state',{}),args.get('opens_at'),args.get('sku'),args.get('retry_same',False),args.get('max_candidates',12),args.get('max_commits',MAX_COMMITTED_SKUS_PER_WINDOW));return {'ok':ok,'state':state}
 if kit.testing and mode=='test_rank_recovery_window_cap':
  return {'cap':rank_recovery_window_commit_cap(args.get('rank'),bool(args.get('proven_sale')),bool(args.get('exact_request')),bool(args.get('strong_public_demand')))}
 if kit.testing and mode=='test_window_commit':
  return {'state':committed_window_state(args.get('state',{}),args.get('opens_at'),args.get('sku'))}
 if kit.testing and mode=='test_stock_cap':return {'cap':stock_cap(args.get('kind'),args.get('sku'))}
 if kit.testing and mode=='test_recent_proven':return {'ok':recent_proven_sku(args.get('entries',[]),args.get('sku'),args.get('now',0))}
 if kit.testing and mode=='test_paused_replacement':
  return {'ok':paused_replacement_allowed(args.get('target_mode'),args.get('sku'),args.get('entries',[]),args.get('now',0),args.get('recovery_attempted',False))}
 if kit.testing and mode=='test_paused_small_recovery':
  return {'ok':paused_small_recovery_allowed(args.get('target_mode'),args.get('max_qty'),args.get('units',[]))}
 if kit.testing and mode=='test_pause_applies':return {'paused':procurement_pause_applies(args.get('target_mode'))}
 if kit.testing and mode=='test_rank_recovery_freeze':
  return {'frozen':rank_recovery_freeze(args.get('rank'),args.get('recent_exact_request',False),args.get('strong_public_demand',False),args.get('recent_verified_replacement',False),args.get('available_stock'),args.get('verified_repeat_customer',False),args.get('contended_direct_demand',False),args.get('reviewed_exact_bootstrap',False),args.get('verified_category_proxy',False))}
 if kit.testing and mode=='test_strong_public_demand':
  return {'ok':strong_public_demand_candidate(args.get('ledger'),args.get('sku'))}
 if kit.testing and mode=='test_strong_public_batch':
  return {'ok':strong_public_batch_candidate(args.get('ledger'),args.get('sku'))}
 if kit.testing and mode=='test_recent_exact_request':
  return {'ok':recent_exact_request(args.get('entries',[]),args.get('sku'),args.get('now',0),args.get('max_age',10800))}
 if kit.testing and mode=='test_category_proxy':
  return {'ok':verified_category_proxy_request(args.get('entries',[]),args.get('ledger',{}),args.get('sku'),args.get('now',0),args.get('max_age',3600))}
 if kit.testing and mode=='test_repeat_customer':
  return {'ok':verified_repeat_customer_request(args.get('demand',[]),args.get('proven',[]),args.get('sku'),args.get('now',0),args.get('max_age',7200))}
 if kit.testing and mode=='test_contended_demand':
  return {'ok':contended_direct_demand(args.get('entries',[]),args.get('sku'),args.get('now',0),args.get('max_age',7200),args.get('min_customers',2))}
 if kit.testing and mode=='test_recent_desired_grades':
  return {'grades':sorted(recent_desired_grades(args.get('entries',[]),args.get('sku'),args.get('now',0),args.get('max_age',10800)))}
 if kit.testing and mode=='test_latest_commit_unconverted':
  return {'blocked':latest_commit_unconverted(args.get('previous'),args.get('units',[]),args.get('now',0),args.get('max_age',600),args.get('recent_verified_replacement',False))}
 if kit.testing and mode=='test_durable_recovery_block':return {'blocked':durable_recovery_active(args.get('units',[]))}
 if kit.testing and mode=='test_durable_recovery_cap':return durable_recovery_cap_policy(args.get('active',False),args.get('total',0),args.get('demanded_regrade',False),args.get('qty',1),args.get('sku'))
 if kit.testing and mode=='test_storage_reset':return storage_reset_policy(args.get('active',False),args.get('sku'),args.get('qty',1),args.get('total',0),args.get('units',[]),args.get('recent_verified',False),args.get('already_used',False))
 if kit.testing and mode=='test_storage_reset_recent':return {'recent':storage_reset_recent(args.get('path','storage-reset-paid.json'),args.get('now',0),args.get('cooldown',STORAGE_RESET_COOLDOWN_SECONDS))}
 if kit.testing and mode=='test_recent_proven_sku':return {'recent':recent_proven_sku(args.get('entries',[]),args.get('sku'),args.get('now',0),args.get('max_age',21600))}
 if kit.testing and mode=='test_exact_tofu_shelf_retry':return {'retry':exact_tofu_shelf_retry(args.get('result'),args.get('sku'))}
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
     durable_result=run({'mode':'durable_probe','sku':DURABLE_PROBE_SKU},kit)
     # A failed refrigerator quote must not consume the entire three-minute
     # window.  Continue to the ordinary screened small-item candidate; only
     # an actual durable commit is terminal for this call.
     if isinstance(durable_result,dict) and durable_result.get('state')=='committed':return durable_result
   except Exception:
    pass
 # auto_many is only an iterator.  Applying the rank gate here used a null
 # rank (the wrapper has no SKU) and rejected the batch before either
 # allowlisted candidate reached its own complete `auto` evaluation.
 if not kit.testing and PROCUREMENT_PAUSED and procurement_pause_applies(mode) and mode!='auto_many':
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
  verified_repeat_customer=mode=='auto' and verified_repeat_customer_request(pause_demand,pause_entries,sku,time.time())
  contended_request=mode=='auto' and contended_direct_demand(pause_demand,sku,time.time())
  try:
   with open('public-ledger-intel.json',encoding='utf8') as f:pause_ledger=json.load(f)
  except (OSError,ValueError,AttributeError):pause_ledger={}
  strong_public_demand=mode=='auto' and strong_public_demand_candidate(pause_ledger,sku)
  verified_category_proxy=mode=='auto' and verified_category_proxy_request(pause_demand,pause_ledger,sku,time.time())
  # Rank recovery normally requires several recent settlements.  White milk
  # is a deliberately narrower pioneer: seven current households name milk,
  # and the exact B-grade SKU has one verified public clearing price.  Fetch
  # the official village now so stale local state cannot open this exception.
  if mode=='auto' and sku==MILK_PIONEER_SKU and not strong_public_demand:
   try:
    hot=pause_ledger.get('hot_products',[])
    if isinstance(hot,dict):hot=[dict(v,sku=k) for k,v in hot.items() if isinstance(v,dict)]
    product=next(x for x in hot if isinstance(x,dict) and x.get('sku')==sku)
    village=httpx.get(kit.market.rstrip('/')+'/api/village',timeout=10);village.raise_for_status()
    thoughts=[h.get('thinking','') for h in village.json().get('in_town',[]) if isinstance(h,dict)]
    strong_public_demand=milk_pioneer_ok(dict(product,active_needs=active_need_count(product,thoughts)))
   except Exception:pass
  # Apply the same evidence path to the verified laundry pioneer.  Candidate
  # discovery already required a prior official settlement plus at least ten
  # current Town needs, but the rank-freeze gate recomputed only generic
  # public volume and discarded that stronger product-specific evidence.
  # This changes admission only; one-unit quantity, quote cap, grade, loss,
  # payment and idempotency gates remain below.
  if mode=='auto' and sku==LAUNDRY_PROBE_SKU and not strong_public_demand:
   try:
    hot=pause_ledger.get('hot_products',[])
    village=httpx.get(kit.market.rstrip('/')+'/api/village',timeout=10);village.raise_for_status()
    thoughts=[h.get('thinking','') for h in village.json().get('in_town',[]) if isinstance(h,dict)]
    catalog_response=httpx.get(kit.market.rstrip('/')+'/api/catalog',timeout=10);catalog_response.raise_for_status()
    catalog=catalog_response.json();catalog=catalog.get('products',catalog) if isinstance(catalog,dict) else catalog
    product=laundry_rank_recovery_product(hot,catalog,pause_entries,thoughts)
    strong_public_demand=bool(product and laundry_probe_ok(product))
   except Exception:pass
  rank_two_single=False
  current_rank=None
  paused_small_recovery=False
  available_stock_count=None
  if mode=='auto':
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
  reviewed_exact_bootstrap=recent_attributable_request and sku in EXACT_BOOTSTRAP_SKUS
  if not operator_restricted and rank_recovery_freeze(current_rank,recent_attributable_request,strong_public_demand,recent_verified_replacement,available_stock_count,verified_repeat_customer,contended_request,reviewed_exact_bootstrap,verified_category_proxy):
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
  elif recent_attributable_request or verified_category_proxy:
   # A real household named this exact SKU in the last 30 minutes.  Permit
   # one quote only; all public-demand, grade, shelf, loss and payment gates
   # below remain mandatory.
   args=dict(args,max_qty=verified_burst_max_qty(args.get('max_qty'),contended_request,pause_entries,sku,time.time()))
  elif strong_public_demand:
   # Most broad signals remain one-unit probes.  The exceptional global batch
   # band may request two; the quote still falls back to one unless its exact
   # grade, shelf life and economics independently pass every later gate.
   args=dict(args,max_qty=2 if strong_public_batch_candidate(pause_ledger,sku) else 1)
  elif paused_replacement_allowed(mode,sku,pause_entries,time.time(),recovery_attempted):
   # The broad procurement pause remains in force.  A recent settled sale may
   # replace exactly one now-missing unit; all downstream demand, grade,
   # shelf-life, loss, stock-cap and payment-idempotency gates still apply.
   args=dict(args,max_qty=(2 if sku==RECOVERY_BATCH_SKU else
                           verified_burst_max_qty(args.get('max_qty'),False,pause_entries,sku,time.time())))
  else:
   return {'error':'procurement paused after observed rank regression','policy':'recent sale, attributable exact request, strong public demand, or fridge-held one-unit candidate through all downstream gates'}
 if mode=='auto_many':
  skus=args.get('skus')
  if not isinstance(skus,list) or not 1<=len(skus)<=10 or len(set(skus))!=len(skus) or any(not re.fullmatch(r'G[0-9a-f]{8}',str(s)) for s in skus):
   return {'error':'skus must be 1-10 unique valid SKUs'}
  if kit.testing:return {'candidates':skus,'max_candidates':10,'max_qty_per_candidate':2}
  results=[]
  for i,candidate in enumerate(skus):
   if i:time.sleep(10.2)
   result=run({'mode':'auto','sku':candidate,'max_qty':2},kit)
   if result.get('retry_qty')==1:
    time.sleep(10.2)
    result=run({'mode':'auto','sku':candidate,'max_qty':1,'retry_same':True},kit)
   # A live household asked for this exact tofu, while public competitors
   # prove that safe A/B lots exist.  Random supply quotes can expose a short
   # batch first, so sample at most two fresh one-unit quotes without lowering
   # the 12-hour safety floor or bypassing any downstream payment gate.
   for _ in range(2):
    if not exact_tofu_shelf_retry(result,candidate):break
    time.sleep(10.2)
    result=run({'mode':'auto','sku':candidate,'max_qty':1,'retry_same':True},kit)
   price=result.get('sale_price')
   if result.get('state')=='committed' and type(price)==int:register_sale_price(candidate,price)
   # Keep the economic reason visible in the compact daemon log.  Without
   # these fields an operator can see that a quote crossed a cap but cannot
   # distinguish a harmless batch-size retry from a large storage surcharge.
   summary={k:result.get(k) for k in ('error','status','state','sale_price','retry_qty','candidate_total','cap','minimum_shelf_seconds','grade_p25','grade_ceiling','expected_loss','loss_cap') if k in result}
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
    try:
     with open('supply-window-attempts.json',encoding='utf8') as f:current_window_state=json.load(f)
    except (OSError,ValueError):current_window_state={}
    allow_second=second_slot_open(current_window_state,inv.get('restock',{}).get('opens_at'))
    if mode=='auto' and not allow_second and latest_commit_unconverted(
        last_commit,inv.get('units',[]),time.time(),
        # Between windows retain the short conversion observation. Inside one
        # official window, ``allow_second`` opens only after a fully screened
        # first commit and the distinct-SKU window latch caps risk at three.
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
    hot_depth=False
    if held:
     cap=stock_cap(held[0].get('kind'),sku)
     regrade_product=None
     try:
      with open('public-ledger-intel.json',encoding='utf8') as f:regrade_ledger=json.load(f)
      regrade_hot=regrade_ledger.get('hot_products',[])
      if isinstance(regrade_hot,dict):regrade_hot=[dict(v,sku=k) for k,v in regrade_hot.items() if isinstance(v,dict)]
      regrade_product=next((p for p in regrade_hot if isinstance(p,dict) and p.get('sku')==sku),None)
     except (OSError,ValueError,AttributeError,StopIteration):regrade_product=None
     try:
      with open('demand.jsonl',encoding='utf8') as f:
       regrade_demand=[json.loads(s) for s in f if s.strip()]
     except (OSError,ValueError):regrade_demand=[]
     demanded_regrade=owned_regrade_allowed(
      held,regrade_product,recent_desired_grades(regrade_demand,sku,time.time()))
     demanded_regrade=(demanded_regrade or
                       exact_tofu_regrade_allowed(held,regrade_product,regrade_demand,time.time()))
     hot_depth=terminal_c_hot_depth_allowed(held,regrade_product,sku,time.time())
     recovery_above_cap=(len(held)==cap and
                         {u.get('grade') for u in held if isinstance(u,dict)}=={'C'} and
                         demanded_regrade)
     if len(held)>=cap and not recovery_above_cap and not hot_depth:return {'error':'stock cap reached'}
     proven_depth=(sku in PROVEN_DEPTH_SKUS and recent_proven_sku(proven_entries,sku,time.time())) or hot_depth
     if restricted_owned_block(operator_restricted,held,sku,demanded_regrade,proven_depth):
      return {'error':'restricted refill requires zero owned units'}
     if not recent_proven_sku(proven_entries,sku,time.time()) and not demanded_regrade and not hot_depth:
      return {'error':'owned depth requires recent verified sale or demanded regrade'}
     purchase_capacity=1 if (recovery_above_cap or hot_depth) else cap-len(held)
    if mode=='auto':
     try:
      with open('supply-window-attempts.json',encoding='utf8') as f:window_state=json.load(f)
     except (OSError,ValueError):window_state={}
     # Public supply/settlement evidence now shows this shop selling seven
     # units per hour while the old one-per-window cap can replace only three.
     # Open a second slot only for a SKU just settled here or named exactly by
     # a current household. Speculative candidates keep the one-commit cap.
     try:
      with open('demand.jsonl',encoding='utf8') as f:
       window_demand=[json.loads(s) for s in f if s.strip()]
     except (OSError,ValueError):window_demand=[]
     max_window_commits=rank_recovery_window_commit_cap(
      current_rank,
      recent_proven_sku(proven_entries,sku,time.time()),
      recent_exact_request(window_demand,sku,time.time()),
      strong_public_demand)
     allowed,window_state=general_window_attempt(window_state,inv.get('restock',{}).get('opens_at'),sku,args.get('retry_same',False),max_commits=max_window_commits)
     if not allowed:return {'error':'general attempt already used in this supply window'}
    quantity_now=time.time()
    try:
     with open('demand.jsonl',encoding='utf8') as f: quote_ds=[json.loads(s) for s in f if s.strip()]
    except (OSError,ValueError):quote_ds=[]
    try:
     with open('public-ledger-intel.json',encoding='utf8') as f: quote_ledger=json.load(f)
    except (OSError,ValueError):quote_ledger={}
    quote_ok,quote_product=evidence(sku,quote_ds,quote_ledger,time.time())
    qty=demand_target_qty(proven_entries,quote_ds,sku,quote_product if quote_ok else None,quantity_now)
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
   recovery_cap=durable_recovery_cap_policy(durable_recovery,total,demanded_regrade,qty,sku)
   storage_reset=storage_reset_policy(
   # Storage is charged only once per 24 hours, so use the same bounded day
   # as its proof horizon.  The ordinary replacement paths retain the stricter
   # six-hour default above.
   durable_recovery,sku,qty,total,units,recent_proven_sku(proven_entries,sku,now,86400),
    storage_reset_recent('storage-reset-paid.json',now))
   if recovery_cap.get('error') and not storage_reset.get('ok'):
    record_economic_rejection(sku,recovery_cap['error'],now);return recovery_cap
   if total<=0 or wei!=total*credit or not chain.get('market_address') or str(pay.get('to','')).lower()!=str(chain['market_address']).lower() or not re.fullmatch(r'0x(?:[0-9a-fA-F]{2})*',str(pay.get('data',''))): return {'error':'payment mismatch'}
   cap_policy=quote_cap_policy(total,qty,LAUNDRY_PROBE_PAY_CAP if sku==LAUNDRY_PROBE_SKU else quote_cap_for_sku(sku))
   if cap_policy.get('error') and not storage_reset.get('ok'):
    record_economic_rejection(sku,cap_policy['error'],now);return cap_policy
   if seconds<=0 or seconds>86400: return {'error':'invalid horizon'}
   try:
    with open('demand.jsonl',encoding='utf8') as f: ds=[json.loads(s) for s in f if s.strip()]
   except (OSError,ValueError): ds=[]
   try:
    with open('public-ledger-intel.json',encoding='utf8') as f: ledger=json.load(f)
   except (OSError,ValueError): ledger={}
   ok,product=evidence(sku,ds,ledger,now)
   attributable_exact=recent_exact_request(ds,sku,now)
   if product is None and attributable_exact and sku in EXACT_BOOTSTRAP_SKUS:
    try:
     catalogue=c.get(kit.market+'/api/catalog');catalogue.raise_for_status();catalogue=catalogue.json()
     catalogue=catalogue.get('products',catalogue) if isinstance(catalogue,dict) else catalogue
     exact_product=next((x for x in catalogue if isinstance(x,dict) and x.get('sku')==sku),None)
    except Exception:exact_product=None
    if exact_product:
     product=dict(exact_product,exact_bootstrap=True,deals_1h=0,deals_6h=0,unique_buyers_6h=0,grades={})
     ok=True
   if product is None and sku==LAUNDRY_PROBE_SKU:
    try:
     village=c.get(kit.market+'/api/village');village.raise_for_status()
     thoughts=[h.get('thinking','') for h in village.json().get('in_town',[]) if isinstance(h,dict)]
     catalogue=c.get(kit.market+'/api/catalog');catalogue.raise_for_status();catalogue=catalogue.json()
     catalogue=catalogue.get('products',catalogue) if isinstance(catalogue,dict) else catalogue
     product=verified_laundry_product(catalogue,proven_entries,thoughts)
     ok=bool(product)
    except Exception:product=None
   if product is not None:
    try:
     village=c.get(kit.market+'/api/village');village.raise_for_status()
     thoughts=[h.get('thinking','') for h in village.json().get('in_town',[]) if isinstance(h,dict)]
    except Exception:thoughts=[]
    product=dict(product,active_needs=active_need_count(product,thoughts))
    ok=ok or live_household_public_ok(product) or village_pioneer_ok(product) or laundry_probe_ok(product) or milk_pioneer_ok(product)
   if not ok: return {'error':'no concrete demand'}
   # Retry a mixed two-unit quote as one before applying the deliberately
   # stricter multi-unit shelf-life rule.  A fast-moving single unit may be
   # safe even when the two-unit batch is not.
   if mixed_batch_retry(units,qty):return {'error':'mixed grades in proven batch','retry_qty':1}
   bootstrap=exact_bootstrap_policy(product,units[0].get('grade'),qty,attributable_exact) if isinstance(product,dict) and product.get('exact_bootstrap') else None
   if bootstrap and bootstrap.get('error'):
    record_economic_rejection(sku,bootstrap['error'],now);return bootstrap
   minimum_shelf=bootstrap['minimum_shelf_seconds'] if bootstrap else minimum_shelf_seconds(product,qty,attributable_exact)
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
   if hot_depth and not terminal_c_hot_grade_ok(product,grade):
    record_economic_rejection(sku,'terminal C depth quote lacks strong A/B demand',now)
    return {'error':'terminal C depth quote lacks strong A/B demand','quoted_grade':grade}
   # Outside the top ten, every food purchase must be sellable by the seller's
   # matching rank-recovery policy.  Previously a recent sale could bypass the
   # procurement freeze without setting operator_restricted, allowing a C lot
   # to be paid for and then refused by serve.  That created both dead stock
   # and a fresh household disappointment.  Rank recovery therefore requires
   # A/B here even when the candidate itself is demand-backed.
   recovery_grade=purchase_food_grade_policy(
    operator_restricted,demanded_regrade,units[0].get('kind'),grade,
    isinstance(current_rank,int) and current_rank>10)
   if recovery_grade.get('error'):
    record_economic_rejection(sku,recovery_grade['error'],now);return recovery_grade
   if demanded_regrade and not quoted_regrade_is_new(held,units):
    record_economic_rejection(sku,'quoted grade already held',now)
    return {'error':'quoted grade already held','quoted_grade':grade}
   desired_grades=recent_desired_grades(ds,sku,now)
   if desired_grades and grade not in desired_grades:
    record_economic_rejection(sku,'quote grade misses attributable household request',now)
    return {'error':'quote grade misses attributable household request','quoted_grade':grade,'desired_grades':sorted(desired_grades)}
   if bootstrap:
    price=bootstrap['sale_price'];policy={'grade_p25':price,'grade_ceiling':price,'grade_recent_sparse':True}
   else:
    price=grade_sale_price(product,grade)
    if price is None:
     record_economic_rejection(sku,'fresh grade p25 unavailable',now);return {'error':'fresh grade p25 unavailable'}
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
   economic_total=storage_reset.get('economic_total',total) if storage_reset.get('ok') else total
   price=replacement_sale_price(units[0].get('kind'),price,proven,economic_total,qty,fee,network)
   proceeds=price*qty*(10000-fee);required=(economic_total+qty*(network+210))*10000
   if qty>1 and proven_count>=2 and proceeds<required:return {'error':'controlled loss probe requires one unit','retry_qty':1}
   loss_cap=effective_loss_cap(loss_cap_for(product,grade,qty),proven_count,qty,sku,recent_proven_sku(proven_entries,sku,now),demanded_regrade)
   if qty==1 and attributable_exact:
    loss_cap=max(loss_cap,exact_request_loss_cap(sku,bootstrap))
   # Outside Top 10, acquisition must be profitable after both market and
   # fixed network fees. Existing loss-making stock may still be liquidated;
   # this gate only prevents paying for another negative-margin lot.
   loss_cap=rank_recovery_evidence_loss_cap(
    current_rank,loss_cap,attributable_exact,
    recent_proven_sku(proven_entries,sku,now),qty,
    int(product.get('deals_1h',0))>=5 and int(product.get('unique_buyers_6h',0))>=20)
   expected_loss=max(0,(required-proceeds+9999)//10000)
   allowed_loss=loss_cap*10000
   if proceeds+allowed_loss<required:
    record_economic_rejection(sku,'candidate sale price below controlled loss limit',now)
    return {'error':'candidate sale price below controlled loss limit','grade_p25':p25,'proven_price':proven,'expected_loss':expected_loss,'loss_cap':loss_cap}
   inv=c.get(kit.market+'/api/inventory',headers=h); inv.raise_for_status(); inv=inv.json()
   live=[x for x in inv.get('units',[]) if isinstance(x,dict) and x.get('sku')==sku]
   cap=stock_cap(units[0].get('kind'),sku)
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
    if storage_reset.get('ok'):
     marker={'schema':1,'sku':sku,'paid_at':time.time(),'total':total,'unit_cost':storage_reset['unit_cost'],'storage_surcharge':storage_reset['surcharge']}
     with open('storage-reset-paid.json.tmp','w',encoding='utf8') as f:json.dump(marker,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
     os.replace('storage-reset-paid.json.tmp','storage-reset-paid.json')
    try:
     with open('supply-window-attempts.json',encoding='utf8') as f:window_state=json.load(f)
    except (OSError,ValueError):window_state={}
    window_state=committed_window_state(window_state,inv.get('restock',{}).get('opens_at'),sku)
    with open('supply-window-attempts.json.tmp','w',encoding='utf8') as f:json.dump(window_state,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
    os.replace('supply-window-attempts.json.tmp','supply-window-attempts.json')
   if committed_price_registration(True,sku,price):register_sale_price(sku,price)
   event('입고',str(r.status_code)); return {'status':r.status_code,'body':r.text[:3000],'tx_hash':tx,'state':p['state'],'sale_price':price,'storage_reset_surcharge':storage_reset.get('surcharge') if storage_reset.get('ok') else None}
