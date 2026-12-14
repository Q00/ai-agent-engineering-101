import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x); return v if v>=0 else None
 except: return None
def W(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from W(v)
 elif isinstance(x,list):
  for v in x: yield from W(v)
def F(x,names):
 for d in W(x):
  for n in names:
   if n in d:
    v=d[n]
    if isinstance(v,dict):
     for k in ('credits','amount','value','wei','count','seconds','bps'):
      z=I(v.get(k))
      if z is not None:return z
    else:
     z=I(v)
     if z is not None:return z
 return None
def A(x,keys):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list): return x[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append('http:'+n)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); bal=I(rpc.get('result'))
 except: errors.append('balance_wei:unverified')
 def need(label,names,pos=False):
  v=F(raw,names)
  if v is None or (pos and v<1): errors.append('unverified:'+label)
  return v
 # These are only accepted when present in official responses.
 gas=need('gas_reserve_wei',['gas_reserve_wei','gas_reserve','reserved_gas_wei'])
 bb=need('buyer_bps',['buyer_bps','buyer_fee_bps']); bf=need('buyer_fixed',['buyer_fixed','buyer_fee_credits','buyer_fixed_credits'])
 storage=need('storage_per_day_bps',['storage_per_day_bps','storage_bps','storage_rate_bps']); hold=need('goods_hold_seconds',['goods_hold_seconds','hold_seconds','reservation_seconds'],True)
 sd=need('storage_due_credits',['storage_due_credits','storage_due','unpaid_storage_credits']); fd=need('forum_due_credits',['forum_due_credits','forum_due','unpaid_forum_credits'])
 intent=root/'intents.json'; refunds=root/'refunds.json'
 pending=0 if not intent.exists() and not refunds.exists() else None
 if pending is None: errors.append('pending_outgoing_wei:reconcile_required')
 capital=I(inv.get('balance')); acquired=F(inv,['acquired_units','lifetime_acquired_units','total_acquired_units']); spent=F(inv,['spent_credits','lifetime_spent_credits','total_spent_credits'])
 if acquired is None: errors.append('unverified:acquired_units')
 if spent is None: errors.append('unverified:spent_credits')
 op=F(rest,['opens_at']); nxt=op if op is not None and op>now else None
 if nxt is None: errors.append('next_supply_at:stale_or_unverified')
 cat={}
 for x in A(raw.get('catalog'),('items','catalog','products','goods','data'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in A(inv.get('units'),('units','items','data')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert')); units.append({'id':u['unit'],'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':I(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':A(raw.get('demand'),('signals','items','data')),'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
