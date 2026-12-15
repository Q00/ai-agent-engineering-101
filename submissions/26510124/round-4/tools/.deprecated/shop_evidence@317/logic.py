import json,time,hashlib
from pathlib import Path
import httpx

def run(args,kit):
 d=Path('state/shop'); now=int(time.time())
 def load(n,default):
  p=d/n
  return json.loads(p.read_text()) if p.exists() else default
 try:
  old=load('evidence.json',{}); raw=load('evidence_raw.json',{}); obs=load('observed.json',{}); bal=load('balance.json',{}); reservations=load('reservations.json',{})
  if not all(isinstance(x,dict) for x in (old,raw,obs,bal,reservations)): raise ValueError('invalid local file')
 except Exception as ex: return {'status':'incomplete','errors':['local evidence: '+str(ex)]}
 errors=[]; rr=raw.setdefault('raw',{})
 for k,v in (obs.get('raw_responses') or {}).items(): rr[k]=v
 chain=rr.get('chain') or {}; rpc=chain.get('rpc'); observed=obs.get('observed_at')
 e=dict(old); e.update(round=4,source=kit.market,observed_at=observed)
 if not isinstance(observed,(int,float)) or now-observed>300: errors.append('market observation stale or missing')
 errors.extend('market: '+str(x) for x in obs.get('errors',[]))
 raw['observed_at']=observed; raw['rpc_wallet']=kit.address('shop')
 for k in ('units','next_supply_at'):
  if k in obs: e[k]=obs[k]
 # Keep only catalog entries tied to held stock, actual demand, settled sales, or prior evaluated estimates.
 relevant=set()
 for container in (e.get('units',[]), e.get('demand_signals',[]), e.get('sales',[])):
  if isinstance(container,list):
   for item in container:
    if isinstance(item,dict) and isinstance(item.get('sku'),str): relevant.add(item['sku'])
 catalogs=[old.get('catalog'),obs.get('catalog')]; compact={}
 for catalog in catalogs:
  if isinstance(catalog,dict):
   for sku,item in catalog.items():
    if isinstance(item,dict) and ('expected_net_profit_credits' in item or 'unit_cost_credits' in item): relevant.add(sku)
 for catalog in catalogs:
  if isinstance(catalog,dict):
   for sku in relevant:
    item=catalog.get(sku)
    if isinstance(item,dict):
     allowed=('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price')
     compact.setdefault(sku,{}).update({k:item[k] for k in allowed if k in item})
 e['catalog']=compact
 e['money']=dict(old.get('money') or {})
 if bal.get('shop_addr','').lower()==kit.address('shop').lower() and now-bal.get('at',0)<=300 and isinstance(bal.get('balance_wei'),int) and bal.get('credit_wei')==chain.get('credit_wei'):
  e['money']['balance_wei']=bal['balance_wei']; e['money']['credit_wei']=bal['credit_wei']; raw['balance_observation']=bal
 else: errors.append('balance missing or stale')
 if not isinstance(e['money'].get('pending_outgoing_wei'),int): e['money']['pending_outgoing_wei']=None
 if isinstance(chain.get('market_fee_bps'),int) and isinstance(chain.get('network_fee_credits'),int) and chain['network_fee_credits']%2==0: e['fees']={'seller_bps':chain['market_fee_bps'],'seller_fixed':chain['network_fee_credits']//2}
 else: errors.append('clearing fee missing')
 inv=rr.get('inventory') or {}
 if isinstance(inv.get('start'),int): e.setdefault('launch',{})['capital_credits']=inv['start']
 if isinstance(inv.get('storage_due_with_next_lot'),int): e['storage_due_credits']=inv['storage_due_with_next_lot']
 if isinstance(inv.get('storage_per_day'),(int,float)): e.setdefault('rules',{})['storage_per_day_bps']=round(inv['storage_per_day']*10000)
 if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)): e.setdefault('rules',{})['goods_hold_seconds']=round(inv['goods_lose_a_grade_every_hours']*3600)
 def call(method,params):
  if rpc!='https://rpc-testnet.maroo.io': raise ValueError('unapproved RPC')
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':method,'params':params},timeout=12); r.raise_for_status(); v=r.json()
  if not isinstance(v,dict) or v.get('error') or v.get('result') is None: raise ValueError('invalid RPC response')
  return v
 for tag in ('latest','pending'):
  raw.pop('rpc_nonce_'+tag,None)
  try:
   v=call('eth_getTransactionCount',[kit.address('shop'),tag]); int(v['result'],16); raw['rpc_nonce_'+tag]=v
  except Exception as ex: errors.append('nonce '+tag+': '+str(ex))
 checks=[]; incidents=[]
 for unit,r in reservations.items():
  if not isinstance(r,dict): incidents.append({'id':str(unit),'kind':'tool_failure'}); continue
  if r.get('state') not in ('reserved','uncertain','paid'): continue
  jwt=r.get('checkout_jwt'); cid=(r.get('payload') or {}).get('id') or str(unit)
  item={'id':cid,'unit':unit,'checkout_sha256':hashlib.sha256(jwt.encode()).hexdigest() if isinstance(jwt,str) else None,'status':'unverified'}; tx=r.get('tx_hash')
  if tx:
   try:
    tr=call('eth_getTransactionByHash',[tx])['result']; receipt=call('eth_getTransactionReceipt',[tx])['result']; item.update(transaction=tr,receipt=receipt)
    price=r['price']; wei=(price-price*chain['market_fee_bps']//10000-chain['network_fee_credits']//2)*chain['credit_wei']
    item['chain_match']=int(receipt['status'],16)==1 and tr['to'].lower()==kit.address('shop').lower() and int(tr['value'],16)==wei and tr.get('input','').lower()=='0x'+item['checkout_sha256']
    item['status']='payment_match_order_and_settlement_unverified' if item['chain_match'] else 'payment_mismatch'
   except Exception as ex: item['error']=str(ex)
  else: item['error']='no payment transaction hash'
  checks.append(item); incidents.append({'id':cid,'kind':'paid_unsettled' if item.get('chain_match') else 'uncertain_payment'})
 for x in (old.get('service') or {}).get('unresolved') or []:
  if isinstance(x,dict) and x.get('id') not in {i['id'] for i in incidents}: incidents.append(x)
 if not incidents: incidents=[{'id':'reconciliation','kind':'tool_failure'}]
 e['service']={'checked_at':now,'unresolved':incidents}; errors.append('reconciliation: financial history and obligations require verified evidence'); e['errors']=errors
 raw['reservation_reconciliation']={'checked_at':now,'checks':checks,'complete':False}
 d.mkdir(parents=True,exist_ok=True)
 for name,obj in [('evidence.json',e),('evidence_raw.json',raw)]: (d/name).write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete','errors':errors,'observed_at':observed,'catalog_entries':len(compact),'reservations':checks,'forum_due_credits':e.get('forum_due_credits'),'nonce_latest':raw.get('rpc_nonce_latest'),'nonce_pending':raw.get('rpc_nonce_pending')}
