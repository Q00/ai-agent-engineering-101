import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def direct(o,keys):
 o=D(o)
 for k in keys:
  if k in o:
   v=o[k]
   if isinstance(v,dict):
    for q in ('credits','credit','amount','value','total','wei','seconds','bps','units'):
     n=I(v.get(q))
     if n is not None:return n
   else:
    n=I(v)
    if n is not None:return n
 return None
def find(o,keys):
 n=direct(o,keys)
 if n is not None:return n
 if isinstance(o,dict):
  for v in o.values():
   if isinstance(v,dict):
    n=find(v,keys)
    if n is not None:return n
 return None
def arr(o):
 if isinstance(o,list):return o
 if isinstance(o,dict):
  for k in ('items','signals','units','data','results','catalog','demand'):
   if isinstance(o.get(k),list):return o[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as ex:
   raw[name]={'error':str(ex)};errs.append('http:'+name)
 chain=D(raw.get('chain'));inv=D(raw.get('inventory'));balance_obj=D(inv.get('balance'));start_obj=D(inv.get('start'));restock_obj=D(inv.get('restock'));rpc={};balance_wei=None
 try:
  q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance_wei=I(rpc.get('result'))
 except Exception:errs.append('balance_wei:unverified')
 def req(k,v,pos=False):
  if v is None or (pos and v<1):errs.append('unverified:'+k)
  return v
 credit=req('credit_wei',direct(chain,('credit_wei','creditWei')),True)
 gas=req('gas_reserve_wei',direct(balance_obj,('gas_reserve_wei','gasReserveWei')) or direct(inv,('gas_reserve_wei','gasReserveWei')))
 pending=req('pending_outgoing_wei',direct(balance_obj,('pending_outgoing_wei','pendingOutgoingWei')) or direct(inv,('pending_outgoing_wei','pendingOutgoingWei')))
 buyer_bps=req('buyer_bps',direct(chain,('buyer_bps','buyerBps')));buyer_fixed=req('buyer_fixed',direct(chain,('buyer_fixed','buyerFixed')))
 storage_due=req('storage_due_credits',direct(inv,('storage_due_credits','storageDueCredits')))
 forum_due=req('forum_due_credits',direct(raw.get('forum'),('forum_due_credits','forumDueCredits')))
 storage=req('storage_per_day_bps',direct(restock_obj,('storage_per_day_bps','storagePerDayBps')) or direct(inv,('storage_per_day_bps','storagePerDayBps')))
 hold=req('goods_hold_seconds',direct(restock_obj,('goods_hold_seconds','goodsHoldSeconds')) or direct(inv,('goods_hold_seconds','goodsHoldSeconds')),True)
 capital=req('capital_credits',direct(start_obj,('capital_credits','initial_capital','received_capital','capital')))
 acquired=req('acquired_units',direct(start_obj,('acquired_units','lifetime_acquired_units','acquired')))
 spent=req('spent_credits',direct(start_obj,('spent_credits','lifetime_spent_credits','spent')))
 nxt=I(restock_obj.get('opens_at',restock_obj.get('opensAt',restock_obj.get('next_supply_at'))))
 if nxt is None or nxt<=now:errs.append('next_supply_at:stale_or_unverified');nxt=None
 catalog={}
 for x in arr(raw.get('catalog')):
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv.get('units')):
  if isinstance(u,dict) and u.get('unit') is not None:
   cert=D(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
 evidence={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':credit,'balance_wei':balance_wei,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(chain.get('market_fee_bps')),'seller_fixed':I(chain.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':arr(raw.get('demand')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for name in ('evidence.json','observed.json'):(root/name).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}