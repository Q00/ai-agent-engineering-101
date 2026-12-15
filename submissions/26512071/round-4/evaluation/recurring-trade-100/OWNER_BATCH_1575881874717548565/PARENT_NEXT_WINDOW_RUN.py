"""One bounded, parent-authorized window attempt. No SKU/quantity/price policy; the market model decides.
--check is read-only. --run requires the fixed accepted control document and an already-open official window.
Closed window (/api/restock open:false, or quote 429 supply_closed) is a NORMAL deferral: no retry, no hiding.
Network/RPC/DB entry points are module attributes so the whole orchestration is exercised offline by tests.
"""
from pathlib import Path
import sys,os,json,time,hashlib,sqlite3,urllib.request,urllib.parse
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE))
import batch_cli as cli
import batch_capture as capture
import decision_transport_launch as transport
WORK=HERE
CONTROL=HERE/'PARENT_NEXT_WINDOW_CONTROL.json'
OUT=HERE/'MAIN_NEXT_WINDOW_RESULT.json'
CLAIM=HERE/'PARENT_NEXT_WINDOW_CLAIM.json'
OWNER=HERE/'PARENT_HOLD_OWNER_AMENDMENT.json'
TEMPLATE=HERE/'HOLD_EXECUTION_APPROVAL_TEMPLATE.false.json'
ANCHOR=ROOT/'.kit/recurring_trade_100_v1.sqlite3.init.json'
MARKET='https://market.ourolabs.ai'
CARD_URL='https://lauderdale-encoding-dimensions-including.trycloudflare.com/.well-known/agent-card.json'
INIT_ID='220c8154419839e0ba505ae653543794'
OWNER_ID='1575912758547845241'
PORT=18840
MIN_OPEN_S,MIN_EXEC_S=30,15  # r37 owner chat "30초로 낮춰" (was 90,15)
# AUTOBUY_RESUME_20261202 (owner chat 2026-12-02): official maroo.pay gas ~= estimate*1.2 x 9e12 wei ~= 1021 credits;
# the old 100-credit reserve made every signing exceed its reservation. Reserve 1200 credits (still inside lifetime100).
GAS_RESERVE_CREDITS=1200
# The sale may be open while buying (ROLLING_SALE_20261202): every unit on the public card must be an offer of the
# CURRENT Parent sale activation (v1 single unit or v2 offers list) - i.e. registered for sale, never an unregistered
# held unit. (MAC is verified by the sale runtime; here the card is only cross-checked against the admitted document.)
SALE_ACTIVATION=HERE/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json'
# r47 owner chat "생필품 매입(B)": public-ledger sell-through summary as one extra, honestly labelled demand post
SELLTHROUGH=HERE/'market_sellthrough.py'
SELLTHROUGH_SHA='3ee5bce12e732de29cb1416a67302f1c5f29df9a02e6b85416082ecaf8ea8e92'
def sellthrough_post(catalog):
 if sha(SELLTHROUGH)!=SELLTHROUGH_SHA:raise RuntimeError('sellthrough_source_pin_mismatch')
 import importlib.util as iu
 spec=iu.spec_from_file_location('market_sellthrough_r47',str(SELLTHROUGH));m=iu.module_from_spec(spec);spec.loader.exec_module(m)
 return m.window_post(catalog)
def card_problem(card):
 pr=card.get('products')if isinstance(card,dict)else None
 if card.get('maintenance')is True and pr==[]:return None
 try:a=json.loads(SALE_ACTIVATION.read_bytes())
 except(OSError,ValueError):a={}
 offers=a.get('offers')if a.get('schema')=='sale-service-activation-v2' else([a]if a.get('unit')else[])
 ok={(o.get('sku'),o.get('unit'))for o in offers if isinstance(o,dict)}
 if(card.get('maintenance')is False and isinstance(pr,list)and pr
    and all(isinstance(x,dict)and(x.get('sku'),x.get('unit'))in ok for x in pr)):return None
 return 'public_card_not_closed_hold_or_known_sale'
def http_json(url,timeout=20):
 with urllib.request.urlopen(url,timeout=timeout)as r:return json.load(r)
def read_public(path):return http_json(MARKET+path)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def db_status(db=None):
 """Read-only (mode=ro) all-in liability from owner_batch.ledger_status on the SAME lifetime100 DB."""
 import owner_batch as ob
 con=sqlite3.connect(Path(db or transport.DB_PATH).as_uri()+'?mode=ro',uri=True)
 try:
  if con.execute('select init_id from authority').fetchall()!=[(INIT_ID,)]:raise RuntimeError('authority_init_mismatch')
  return ob.ledger_status(con)
 finally:con.close()
def save(x):
 OUT.write_text(json.dumps(x,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
 print(json.dumps(x,ensure_ascii=False,default=str))
def window_state():
 w=read_public('/api/restock')
 if not(isinstance(w,dict)and type(w.get('open'))is bool and all(type(w.get(k))in(int,float)for k in('now','closes_at'))):
  raise RuntimeError(f'restock_shape:{str(w)[:200]}')
 return w
# r34 (owner chat 2026-12-06 "2번이랑 3번 같이 해"): never auto-buy these hash-pinned anchor-journal SKUs again
# (Kleenex 24 rolls, pork rib 500g, plus the third anchor journal SKU) - their checkout journals are protected.
EXCLUDED_SKUS=frozenset({'Ge7c7a1f6','Gfb75cab6','Gee21123c'})
LISTED_SLOTS=20  # r38 owner chat "진열 중인 상품 위주로 사게 해": card holds at most 20 SKUs
def listed_skus():
 try:
  a=json.loads((Path(__file__).resolve().parent/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json').read_bytes())
  return {o['sku']for o in a.get('offers')or[]if isinstance(o,dict)and isinstance(o.get('sku'),str)}
 except(OSError,ValueError):return set()
MAX_STOCK_UNITS=2  # r40 owner chat "둘 다 막아": no buy of a SKU with more than 2 units in stock
def listed_prices():
 try:
  a=json.loads((Path(__file__).resolve().parent/'SALE_NATIVE_OPUS_20261201'/'service_state'/'SALE_SERVICE_ACTIVATION.json').read_bytes())
  return {o['sku']:o['price']for o in a.get('offers')or[]if isinstance(o,dict)and isinstance(o.get('sku'),str)and type(o.get('price'))is int}
 except(OSError,ValueError):return {}
def last_paid_costs():
 out={}
 con=sqlite3.connect(transport.DB_PATH.as_uri()+'?mode=ro',uri=True)
 try:rows=con.execute('select sku,facts from batch_hold_receipts order by id').fetchall()
 finally:con.close()
 for sku,f in rows:
  try:
   j=json.loads(f);c=j.get('cost');k=len(((j.get('confirm_body')or{}).get('units'))or[])or 1
   c=-(-c//k)if type(c)is int else None  # per-unit share of a lot total (fees included)
  except(ValueError,TypeError,AttributeError):c=None
  if type(c)is int:out[sku]=c
 return out
def stock_counts():
 code,inv=cli._rpc('GET','inventory')
 if code!=200 or not isinstance(inv,dict)or not isinstance(inv.get('units'),list):raise RuntimeError('inventory_unavailable')
 out={}
 for u in inv['units']:
  if isinstance(u,dict)and u.get('grade')in('A','B','C')and isinstance(u.get('sku'),str):out[u['sku']]=out.get(u['sku'],0)+1
 return out
def catalog_rows(raw):
 rows=raw if isinstance(raw,list)else(raw.get('catalog')if isinstance(raw,dict)else None)
 if not(isinstance(rows,list)and rows and all(isinstance(x,dict)and isinstance(x.get('sku'),str)for x in rows)):
  raise RuntimeError('catalog_shape')
 return rows
def buyer_rows(raw):
 rows=raw if isinstance(raw,list)else(raw.get('posts')if isinstance(raw,dict)else None)
 if not(isinstance(rows,list)and all(isinstance(x,dict)and type(x.get('id'))is int for x in rows)):
  raise RuntimeError('forum_shape')
 return[x for x in rows if x.get('role')=='buyer']
def pin_problems(control):
 p=[]
 if control.get('accepted')is not True:p.append('control_not_accepted')
 if control.get('owner_message_id')!=OWNER_ID:p.append('control_owner_mismatch')
 if control.get('source_manifest_sha256')!=transport.source_manifest_sha():p.append('source_manifest_stale')
 if control.get('script_sha256')!=sha(__file__):p.append('script_sha_stale')
 return p
def run(execute):
 status=db_status()
 if status['unresolved']!=0:
  save({'state':'UNKNOWN_allstop_no_quote','ledger':status,'new_quotes':0,'new_payments':0});return
 card=http_json(CARD_URL,timeout=15)
 if card_problem(card):raise RuntimeError(card_problem(card))
 if not execute:
  print(json.dumps({'check_only':True,'ledger':status,'public_closed':True,'source_manifest':transport.source_manifest_sha()}));return
 control=json.loads(CONTROL.read_bytes())
 pins=pin_problems(control)
 if pins:
  save({'state':'pin_mismatch_reapproval_required_no_quote','problems':pins,'new_quotes':0,'new_payments':0});return
 window=window_state()
 if not window['open']:
  save({'state':'deferred_closed_window_no_quote','window':window,'new_quotes':0,'new_payments':0});return
 if window['closes_at']-window['now']<MIN_OPEN_S:
  save({'state':'deferred_insufficient_window_time_no_quote','window':window,'new_quotes':0,'new_payments':0});return
 # At most one decision/execute per accepted control: exclusive claim taken only for an open official window.
 fd=os.open(str(CLAIM),os.O_WRONLY|os.O_CREAT|os.O_EXCL)
 try:os.write(fd,json.dumps({'pid':os.getpid(),'created':time.time(),'window':window,'control_sha256':sha(CONTROL)}).encode())
 finally:os.close(fd)
 catalog=[x for x in catalog_rows(read_public('/api/catalog'))if x['sku']not in EXCLUDED_SKUS]  # r34 owner exclusion
 if not catalog:raise RuntimeError('catalog_empty_after_owner_exclusion')
 listed=listed_skus()  # r38 listed-only narrowing disabled by r41 (owner "좀더 적극적으로 사라"); r40 caps still apply
 if False and len(listed)>=LISTED_SLOTS:
  catalog=[x for x in catalog if x['sku']in listed]
  if not catalog:
   save({'state':'no_valid_market_decision_no_quote','reason':'r38_slots_full_no_listed_sku_in_catalog','window':window,'new_quotes':0,'new_payments':0});return
 try:stock=stock_counts()  # r40: stock cap + listed-price cap, before any decision/quote
 except Exception as e:
  save({'state':'no_valid_market_decision_no_quote','reason':'r40_inventory_unavailable:'+type(e).__name__,'window':window,'new_quotes':0,'new_payments':0});return
 prices,costs=listed_prices(),last_paid_costs()
 r40_dropped={x['sku']:('stock>%d'%MAX_STOCK_UNITS if stock.get(x['sku'],0)>MAX_STOCK_UNITS else 'last_cost>=listed')
              for x in catalog if stock.get(x['sku'],0)>MAX_STOCK_UNITS or(x['sku']in prices and x['sku']in costs and costs[x['sku']]>=prices[x['sku']])}
 catalog=[x for x in catalog if x['sku']not in r40_dropped]
 (WORK/'R40_FILTER.json').write_text(json.dumps({'dropped':r40_dropped,'kept':[x['sku']for x in catalog]},ensure_ascii=False),encoding='utf-8')
 if not catalog:
  save({'state':'no_valid_market_decision_no_quote','reason':'r40_all_skus_blocked','r40_dropped':r40_dropped,'window':window,'new_quotes':0,'new_payments':0});return
 prior=[x for x in buyer_rows(json.loads((transport.SNAP/'demand_observations.json').read_bytes()))if x['id']>0]  # r47: drop old summaries
 after=max((x['id']for x in prior),default=0)
 fresh=buyer_rows(read_public('/api/forum?'+urllib.parse.urlencode({'since':after,'limit':100,'role':'buyer'})))
 posts=sorted({x['id']:x for x in prior+fresh}.values(),key=lambda x:x['id'],reverse=True)[:100]
 try:st_post=sellthrough_post(transport.owner_buyable(catalog));st_err=None
 except Exception as e:st_post,st_err=None,type(e).__name__+':'+str(e)[:160]
 (WORK/'R47_SELLTHROUGH.json').write_text(json.dumps({'at':time.time(),'post':st_post,'error':st_err},ensure_ascii=False),encoding='utf-8')
 if st_post:posts=posts+[st_post]
 stamp=time.time_ns();cp=WORK/f'WINDOW_catalog_{stamp}.json';dp=WORK/f'WINDOW_buyers_{stamp}.json'
 cp.write_text(json.dumps({'collected_at':time.time(),'catalog':catalog},ensure_ascii=False),encoding='utf-8')
 dp.write_text(json.dumps({'collected_at':time.time(),'count':len(posts),'posts':posts,'coverage':'latest source page; older snapshots preserved'},ensure_ascii=False),encoding='utf-8')
 saved=(cli.CATALOG_SOURCE,cli.BUYER_POSTS_SOURCE,cli.KNOWN_READY_SKUS,cli.bc.probe_db_status)
 original=cli.bc.probe_db_status
 def facts(path):
  s=original(path)
  s.update(owner_acquisition_mode='hold_pending_registration',owner_risk_accepted=True,
    owner_message_id=OWNER_ID,owner_amendment_sha256=sha(OWNER),
    publication_allowed=False,owner_quantity_limit_relaxed=True,
    owner_objective='Buy as many finite demand-grounded units as justified within the existing remaining lifetime100 cap. Hold until separately registered. Market AI chooses SKU, quantity and expected resale. Never invent demand.')
  return s
 cli.CATALOG_SOURCE,cli.BUYER_POSTS_SOURCE,cli.KNOWN_READY_SKUS,cli.bc.probe_db_status=cp,dp,[],facts
 try:
  prepared=cli.cmd_prepare_decision()
  if prepared.get('prepared')is not True:
   save({'state':'prepare_failed_no_quote','prepared':prepared,'new_quotes':0,'new_payments':0});return
  if prepared.get('source_manifest_sha256')!=control['source_manifest_sha256']:
   save({'state':'snapshot_source_pin_mismatch_no_quote','new_quotes':0,'new_payments':0});return
  decision=cli.cmd_decide(PORT)
 finally:
  cli.CATALOG_SOURCE,cli.BUYER_POSTS_SOURCE,cli.KNOWN_READY_SKUS,cli.bc.probe_db_status=saved
 if not decision.get('decision_available'):
  save({'state':'no_valid_market_decision_no_quote','decision_result':decision,'new_quotes':0,'new_payments':0});return
 nonce=decision['nonce']
 sealed=capture.verify_sealed_capture(transport.CAPTURES/(nonce+'.json'),transport.server_key(),now=time.time(),snapshot_dir=transport.SNAP)
 if decision.get('capture_sha256')!=capture.sha256(capture.canon(sealed)):raise RuntimeError('capture_sha_mismatch')
 d=json.loads(capture.decision_text(sealed['body']))
 if(d.get('demand_kind')=='market_sellthrough')!=str(d.get('demand_source_id')).startswith('-'):  # r47 kind <=> source
  save({'state':'demand_kind_source_mismatch_no_quote','market_decision':d,'new_quotes':0,'new_payments':0});return
 qty=d.get('proposed_purchase_qty')
 if type(qty)is not int or qty<1:
  save({'state':'model_quantity_invalid_no_quote','market_decision':d,'new_quotes':0,'new_payments':0});return
 status=db_status()
 import owner_batch as ob
 max_gas_wei=GAS_RESERVE_CREDITS*ob.CREDIT_WEI
 pay_limit=(int(status['remaining_wei'])-max_gas_wei)//ob.CREDIT_WEI
 if status['unresolved']!=0:
  save({'state':'UNKNOWN_allstop_no_quote','ledger':status,'new_quotes':0,'new_payments':0});return
 if pay_limit<1:
  save({'state':'remaining_budget_exhausted_no_quote','ledger':status,'new_quotes':0,'new_payments':0});return
 window=window_state()
 if not window['open']or window['closes_at']-window['now']<MIN_EXEC_S:
  save({'state':'window_ended_before_execution_no_quote','decision_result':decision,'window':window,'new_quotes':0,'new_payments':0});return
 if pin_problems(control):raise RuntimeError('pin_changed_during_run')
 approval=json.loads(TEMPLATE.read_bytes())
 approval.update(execute_accepted=True,quote_accepted=True,pay_accepted=True,
   source_manifest_sha256=transport.source_manifest_sha(),capture_sha256=decision['capture_sha256'],
   server_nonce=nonce,lease_id=d['lease_id'],max_units=qty,
   pay_limit_credits=pay_limit,gas_reserve_credits=GAS_RESERVE_CREDITS,max_gas_wei=max_gas_wei,
   hold_risk_acknowledged=True,acquisition_mode='hold_pending_registration',
   owner_hold_amendment_sha256=sha(OWNER))
 approval['install_batch_amendment']={'accepted':True,'anchor':json.loads(ANCHOR.read_bytes()),'owner_message_id':OWNER_ID}
 approval['install_hold'].update(accepted=True,source_sha256=ob.source_sha256_now())   # == ob.HOLD_SOURCES (incl. gas_receipts.py)
 previous=transport.EXECUTE_APPROVAL.read_bytes()if transport.EXECUTE_APPROVAL.exists()else None
 if previous is not None:(WORK/f'WINDOW_previous_approval_{stamp}.json').write_bytes(previous)
 transport.EXECUTE_APPROVAL.write_text(json.dumps(approval,indent=2),encoding='utf-8')
 try:
  problems=capture.execute_approval_problems(transport.EXECUTE_APPROVAL,sealed,transport.source_manifest_sha())
  if problems:
   save({'state':'approval_invalid_no_quote','problems':problems,'new_quotes':0,'new_payments':0});return
  result=cli.cmd_execute(nonce,PORT)
 finally:
  # One-shot: the filled approval never outlives this attempt (server already consumed or refused it).
  (WORK/f'WINDOW_used_approval_{stamp}.json').write_bytes(transport.EXECUTE_APPROVAL.read_bytes())
  if previous is None:transport.EXECUTE_APPROVAL.unlink()
  else:transport.EXECUTE_APPROVAL.write_bytes(previous)
 con=sqlite3.connect(transport.DB_PATH.as_uri()+'?mode=ro',uri=True)
 try:rows=con.execute('select sku,quote_id,tx_hash,state,ready from batch_hold_receipts order by unit_id').fetchall()
 finally:con.close()
 after_status=db_status()
 detail=str(result.get('detail',''))
 state=('UNKNOWN_allstop' if after_status['unresolved'] else
        'deferred_supply_closed_429_no_retry' if 'supply_closed' in detail or ':429' in detail else
        'execution_returned_verify_receipts')
 save({'state':state,'nonce':nonce,'market_decision':d,'execution':result,'held_receipt_readback':rows,'ledger_after':after_status})
if __name__=='__main__':
 try:
  if sys.argv[1:]==['--check']:run(False)
  elif sys.argv[1:]==['--run']:run(True)
  else:raise ValueError('use --check or --run')
 except Exception as e:
  save({'state':'halted_no_automatic_retry','error_class':type(e).__name__,'error':str(e)[:500]});raise
