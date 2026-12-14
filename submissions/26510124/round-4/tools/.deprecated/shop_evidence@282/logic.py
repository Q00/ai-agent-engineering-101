import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def integer(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def deep(x,names):
 if isinstance(x,dict):
  for k,v in x.items():
   if k in names:
    z=integer(v)
    if z is not None:return z
  for v in x.values():
   z=deep(v,names)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=deep(v,names)
   if z is not None:return z
 return None
def listof(x,names):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for n in names:
   if isinstance(x.get(n),list):return x[n]
 return []
def run(args,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,private in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':str(e)};errors.append('http:'+name)
 chain=d(raw.get('chain')); inv=raw.get('inventory'); rpc={}; bal=None
 try:
  url=chain.get('rpc')
  if not url: raise ValueError('missing rpc')
  q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=integer(rpc.get('result'))
 except Exception as e: errors.append('balance_wei:unverified')
 def need(label,obj,names,positive=False):
  z=deep(obj,set(names))
  if z is None or (positive and z<1):errors.append('unverified:'+label)
  return z
 units=[]
 for u in listof(inv,('units','items','data','results')):
  if not isinstance(u,dict) or u.get('unit') is None:continue
  cert=d(u.get('cert')); units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':integer(u.get('cost')),'storage_cost':integer(u.get('storage_cost',0)),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
 catalog={}
 for x in listof(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':need('credit_wei',chain,('credit_wei','creditWei'),True),'balance_wei':bal,'gas_reserve_wei':need('gas_reserve_wei',inv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve')),'pending_outgoing_wei':need('pending_outgoing_wei',inv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'))},'fees':{'seller_bps':deep(chain,{'market_fee_bps','marketFeeBps'}),'seller_fixed':deep(chain,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':need('buyer_bps',chain,('buyer_bps','buyerBps')),'buyer_fixed':need('buyer_fixed',chain,('buyer_fixed','buyerFixed'))},'storage_due_credits':need('storage_due_credits',inv,('storage_due_credits','storageDueCredits','storage_due','storageDue')),'forum_due_credits':need('forum_due_credits',raw.get('forum'),('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits')),'rules':{'storage_per_day_bps':need('storage_per_day_bps',inv,('storage_per_day_bps','storagePerDayBps')),'goods_hold_seconds':need('goods_hold_seconds',inv,('goods_hold_seconds','goodsHoldSeconds'),True)},'next_supply_at':deep(raw.get('restock'),{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':catalog,'units':units,'sales':[],'demand_signals':listof(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':need('capital_credits',inv,('capital_credits','capitalCredits','initial_capital','received_capital')),'acquired_units':need('acquired_units',inv,('acquired_units','acquiredUnits','lifetime_acquired_units')),'spent_credits':need('spent_credits',inv,('spent_credits','spentCredits','lifetime_spent_credits'))},'operations_metrics':{}}
 payload={'observed_at':now,'raw':raw,'normalized_sources':{'inventory_balance':d(inv).get('balance'),'inventory_start':d(inv).get('start'),'inventory_restock':d(inv).get('restock'),'restock_window':raw.get('restock')},'rpc_balance':rpc}
 (p/'evidence_raw.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf8')
 for fn in ('evidence.json','observed.json'):(p/fn).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}