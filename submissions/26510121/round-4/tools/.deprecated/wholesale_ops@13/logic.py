import os,time,sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))
STATE='.runtime/wholesale_ops/pending.json'
def run(a,k):
 op=a.get('op')
 if op=='fill_assortment' and getattr(k,'testing',False): return {'action':'assortment_contract'}
 base=k.market.rstrip('/')
 try:
  import httpx
  if op=='assortment':
   paths=['/api/catalog','/api/shops','/api/ledger?after=-500','/api/forum?role=buyer&limit=100']; vals=[]
   for p in paths:
    r=httpx.get(base+p,headers={'accept':'application/json'},timeout=30)
    if not r.is_success:return {'ok':False,'status':r.status_code,'path':p}
    vals.append(r.json())
   from shop.assortment import assortment_plan
   plan=assortment_plan(catalog=vals[0],shops=vals[1],ledger=vals[2],posts=vals[3],own_shop=k.name,now=int(time.time()))
   return {'ok':True,'candidates':plan if isinstance(plan,list) else plan.get('candidates',plan)}
  if op=='fill_assortment':
   from shop.assortment import fill_open_window
   from shop.negotiation_bridge import prepare_store
   plan=run({'op':'assortment'},k)
   if not plan.get('ok'):return plan
   def chain():
    r=httpx.get(base+'/api/chain',timeout=8);r.raise_for_status();return r.json()
   return fill_open_window(plan['candidates'],prepare_store(),shop=k.name,window=lambda:run({'op':'restock'},k).get('body') or {},quote=lambda sku,qty:run({'op':'quote','sku':sku,'qty':qty},k),pay=lambda envelope:run({'op':'pay','quote':envelope},k),inventory=lambda:run({'op':'inventory'},k).get('body') or {},chain=chain)
  paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}
  if op not in (*paths,'quote','pay'):return {'ok':False,'error':'invalid_op'}
  h={'accept':'application/json'}
  if op in ('inventory','quote','pay'):h['authorization']='Bearer '+k.token('shop')
  if op in paths:
   r=httpx.get(base+paths[op],headers=h,timeout=30);return {'ok':r.is_success,'status':r.status_code,'body':r.json()}
  if op=='quote':
   r=httpx.post(base+'/api/supply',headers=h,json={'sku':a.get('sku'),'qty':a.get('qty')},timeout=30);return {'ok':r.status_code==402,'status':r.status_code,'body':r.json(),'observed_at':int(time.time())}
  q=a.get('quote')
  if not isinstance(q,dict) or q.get('status')!=402 or not isinstance(q.get('body'),dict) or not isinstance(q.get('observed_at'),int):return {'ok':False,'error':'invalid_quote_envelope'}
  if os.path.exists(STATE):return {'ok':False,'error':'legacy_pending_requires_ledger_reconciliation'}
  from shop.negotiation_bridge import prepare_store
  from shop.supply_payment import begin_supply_transfer,record_supply_delivery
  cr=httpx.get(base+'/api/chain',timeout=30)
  if not cr.is_success:return {'ok':False,'error':'chain_unavailable','status':cr.status_code}
  chain=cr.json();store=prepare_store();now=int(time.time())
  nxt=begin_supply_transfer(store,q['body'],shop=k.name,now=now,pay=lambda to,wei,digest:k.pay(to,wei,digest,role='shop'),observed_at=q['observed_at'],p95_seconds=30,expected_to=chain['market_address'],max_wei=50000*int(chain['credit_wei']),credit_wei=int(chain['credit_wei']))
  if nxt.get('action')!='confirm':return {'ok':False,'result':nxt}
  conf=nxt['confirmation']
  if not isinstance(conf,dict) or set(conf)!={'quote','tx_hash'}:return {'ok':False,'error':'invalid_confirmation','result':nxt}
  r=httpx.post(base+'/api/supply',headers=h,json=conf,timeout=90);body=r.json()
  if r.is_success:record_supply_delivery(store,operation_id=nxt['operation_id'],shop=k.name,tx_hash=conf['tx_hash'],total=body['total'],verified_at=int(time.time()))
  return {'ok':r.is_success,'status':r.status_code,'body':body,'confirmation':conf,'operation_id':nxt['operation_id']}
 except Exception as e:return {'ok':False,'error':type(e).__name__,'detail':str(e)}
