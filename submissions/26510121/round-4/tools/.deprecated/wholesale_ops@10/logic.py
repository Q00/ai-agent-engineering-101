import os,time,sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path.cwd()))
STATE='.runtime/wholesale_ops/pending.json'
def run(a,k):
 op=a.get('op'); paths={'catalog':'/api/catalog','demand':'/api/demand','restock':'/api/restock','prices':'/api/supply-prices','inventory':'/api/inventory'}; base=k.market.rstrip('/')
 try:
  if op not in (*paths,'quote','pay'): return {'ok':False,'error':'invalid_op'}
  if op=='pay':
   q=a.get('quote')
   if not isinstance(q,dict) or q.get('status')!=402 or not isinstance(q.get('body'),dict) or not isinstance(q.get('observed_at'),int): return {'ok':False,'error':'invalid_quote_envelope'}
   if os.path.exists(STATE): return {'ok':False,'error':'legacy_pending_requires_ledger_reconciliation'}
  import httpx
  h={'accept':'application/json'}
  if op in ('inventory','quote','pay'): h['authorization']='Bearer '+k.token('shop')
  if op in paths:
   r=httpx.get(base+paths[op],headers=h,timeout=30); return {'ok':r.is_success,'status':r.status_code,'body':r.json()}
  if op=='quote':
   r=httpx.post(base+'/api/supply',headers=h,json={'sku':a.get('sku'),'qty':a.get('qty')},timeout=30); return {'ok':r.status_code==402,'status':r.status_code,'body':r.json(),'observed_at':int(time.time())}
  from shop.negotiation_bridge import prepare_store
  from shop.supply_payment import begin_supply_transfer,record_supply_delivery
  cr=httpx.get(base+'/api/chain',timeout=30)
  if not cr.is_success: return {'ok':False,'error':'chain_unavailable','status':cr.status_code}
  chain=cr.json(); store=prepare_store(); now=int(time.time())
  nxt=begin_supply_transfer(store,q['body'],shop=k.name,now=now,pay=lambda to,wei,digest:k.pay(to,wei,digest,role='shop'),observed_at=q['observed_at'],p95_seconds=30,expected_to=chain['market_address'],max_wei=50000*int(chain['credit_wei']),credit_wei=int(chain['credit_wei']))
  if nxt.get('action')!='confirm': return {'ok':False,'result':nxt}
  conf=nxt['confirmation']
  if not isinstance(conf,dict) or set(conf)!={'quote','tx_hash'}: return {'ok':False,'error':'invalid_confirmation','result':nxt}
  r=httpx.post(base+'/api/supply',headers=h,json=conf,timeout=90); body=r.json()
  if r.is_success: record_supply_delivery(store,operation_id=nxt['operation_id'],shop=k.name,tx_hash=conf['tx_hash'],total=body['total'],verified_at=int(time.time()))
  return {'ok':r.is_success,'status':r.status_code,'body':body,'confirmation':conf,'operation_id':nxt['operation_id']}
 except Exception as e: return {'ok':False,'error':type(e).__name__,'detail':str(e)}
