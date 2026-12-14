import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def find(o,names):
 if isinstance(o,dict):
  for k in names:
   if k in o:
    v=o[k]; n=I(v)
    if n is not None:return n
    if isinstance(v,dict):
     for q in ('credits','credit','amount','value','total','wei','seconds','bps'):
      n=I(v.get(q))
      if n is not None:return n
  for v in o.values():
   n=find(v,names)
   if n is not None:return n
 return None
def arr(o):
 if isinstance(o,list): return o
 if isinstance(o,dict):
  for k in ('items','signals','units','data','results'):
   if isinstance(o.get(k),list): return o[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; bad=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=headers,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as ex:
   raw[name]={'error':str(ex)}; bad.append('http:'+name)
 chain=D(raw.get('chain')); inv=D(raw.get('inventory')); start=D(inv.get('start')); rest=D(raw.get('restock')); rpc={}; balance=None
 try:
  q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); balance=I(rpc.get('result'))
 except Exception: bad.append('balance_wei:unverified')
 def req(name,val,positive=False):
  if val is None or (positive and val<1): bad.append('unverified:'+name)
  return val
 credit=req('credit_wei',find(chain,('credit_wei','creditWei')),True)
 gas=req('gas_reserve_wei',find(inv,('gas_reserve_wei','gasReserveWei')))
 pending=req('pending_outgoing_wei',find(inv,('pending_outgoing_wei','pendingOutgoingWei')))
 buyer_bps=req('buyer_bps',find(chain,('buyer_bps','buyerBps')))
 buyer_fixed=req('buyer_fixed',find(chain,('buyer_fixed','buyerFixed')))
 storage=req('storage_per_day_bps',find(inv,('storage_per_day_bps','storagePerDayBps')))
 hold=req('goods_hold_seconds',find(inv,('goods_hold_seconds','goodsHoldSeconds')),True)
 storage_due=req('storage_due_credits',find(inv,('storage_due_credits','storageDueCredits')))
 forum_due=req('forum_due_credits',find(raw.get('forum'),('forum_due_credits','forumDueCredits')))
 capital=req('capital_credits',find(start,('capital_credits','initial_capital','received_capital','capital')))
 acquired=req('acquired_units',find(start,('acquired_units','lifetime_acquired_units','acquired')))
 spent=req('spent_credits',find(start,('spent_credits','lifetime_spent_credits','spent')))
 nxt=rest.get('opens_at',rest.get('opensAt',rest.get('next_supply_at')))
 nxt=I(nxt)
 if nxt is None or nxt<=now: bad.append('next_supply_at:stale_or_unverified'); nxt=None
 catalog={}
 for x in arr(raw.get('catalog')):
  if isinstance(x,dict) and x.get('sku') is not None:
   catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv.get('units')):
  if isinstance(u,dict) and u.get('unit') is not None:
   cert=D(u.get('cert')); units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
 evidence={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(chain.get('market_fee_bps')),'seller_fixed':I(chain.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':arr(raw.get('demand')),'service':{'checked_at':now,'unresolved':sorted(set(bad))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for filename in ('evidence.json','observed.json'):
  (root/filename).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}