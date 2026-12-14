import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x); return v if v>=0 else None
 except: return None
def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def find(x,names):
 for d in walk(x):
  for n in names:
   if n in d:
    v=d[n]
    if isinstance(v,dict):
     for k in ('credits','credit','amount','value','wei','count','seconds','bps','total'):
      z=I(v.get(k))
      if z is not None:return z
    else:
     z=I(v)
     if z is not None:return z
 return None
def arr(x,keys):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list): return x[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for n,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e:
   raw[n]={'error':str(e)}; errors.append('http:'+n)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); rpc={}; balance=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); balance=I(rpc.get('result'))
 except: errors.append('balance_wei:unverified')
 def need(label,names,positive=False):
  v=find(raw,names)
  if v is None or (positive and v<1): errors.append('unverified:'+label)
  return v
 gas=need('gas_reserve_wei',['gas_reserve_wei','gasReserveWei','reserved_gas_wei','gas_reserve'])
 pending=need('pending_outgoing_wei',['pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','outgoing_pending_wei'])
 bb=need('buyer_bps',['buyer_bps','buyerBps','buyer_fee_bps','buyer_fee_percent'])
 bf=need('buyer_fixed',['buyer_fixed','buyerFixed','buyer_fee_credits','buyer_fixed_credits'])
 storage=need('storage_per_day_bps',['storage_per_day_bps','storagePerDayBps','storage_bps','storage_rate_bps'])
 hold=need('goods_hold_seconds',['goods_hold_seconds','goodsHoldSeconds','hold_seconds','reservation_seconds'],True)
 sd=need('storage_due_credits',['storage_due_credits','storageDueCredits','storage_due','unpaid_storage_credits'])
 fd=need('forum_due_credits',['forum_due_credits','forumDueCredits','forum_due','unpaid_forum_credits'])
 capital=find(inv,['capital_credits','initial_capital','received_capital','balance'])
 acquired=find(inv,['acquired_units','lifetime_acquired_units','total_acquired_units','launch_acquired_units'])
 spent=find(inv,['spent_credits','lifetime_spent_credits','total_spent_credits','launch_spent_credits'])
 for label,v in [('acquired_units',acquired),('spent_credits',spent)]:
  if v is None: errors.append('unverified:'+label)
 op=find(rest,['opens_at','opensAt','next_supply_at','nextSupplyAt']); nxt=op if op is not None and op>now else None
 if nxt is None: errors.append('next_supply_at:stale_or_unverified')
 cat={}
 for x in arr(raw.get('catalog'),('items','catalog','products','goods','data'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv.get('units'),('units','items','data')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert')); units.append({'id':u['unit'],'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':I(ch.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand'),('signals','items','data')),'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
