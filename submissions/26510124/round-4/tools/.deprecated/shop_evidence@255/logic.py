import json,time,httpx,datetime
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except Exception:return None
def T(x):
 n=N(x)
 if n is not None:return n
 if isinstance(x,str):
  try:return int(datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp())
  except Exception:return None
 return None
def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values():yield from walk(v)
 elif isinstance(x,list):
  for v in x:yield from walk(v)
def find(x,names,timeval=False):
 for z in walk(x):
  for k in names:
   if k in z:
    v=z[k]
    if isinstance(v,dict):
     for q in ('credits','credit','amount','value','wei','total','count','seconds','bps'):
      n=N(v.get(q))
      if n is not None:return n
    else:
     n=T(v) if timeval else N(v)
     if n is not None:return n
 return None
def arr(x,keys):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e:raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw.get('chain'));inv=raw.get('inventory');rest=raw.get('restock');rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'))
 except Exception:errs.append('balance_wei:unverified')
 def req(label,v,pos=False):
  if v is None or(pos and v<1):errs.append('unverified:'+label)
  return v
 gas=req('gas_reserve_wei',find(inv,['gas_reserve_wei','gasReserveWei','reserved_gas_wei']))
 pending=req('pending_outgoing_wei',find(inv,['pending_outgoing_wei','pendingOutgoingWei','outgoing_pending_wei']))
 bb=req('buyer_bps',find(ch,['buyer_bps','buyerBps','buyer_fee_bps']));bf=req('buyer_fixed',find(ch,['buyer_fixed','buyerFixed','buyer_fee_credits','buyer_fixed_credits']))
 sr=req('storage_per_day_bps',find(inv,['storage_per_day_bps','storagePerDayBps','storage_bps']));hold=req('goods_hold_seconds',find(inv,['goods_hold_seconds','goodsHoldSeconds','hold_seconds','reservation_seconds']),True)
 sd=req('storage_due_credits',find(inv,['storage_due_credits','storageDueCredits','storage_due','unpaid_storage_credits']));fd=req('forum_due_credits',find(raw.get('forum'),['forum_due_credits','forumDueCredits','forum_due','unpaid_forum_credits']))
 ac=req('acquired_units',find(inv,['acquired_units','lifetime_acquired_units','total_acquired_units']));sp=req('spent_credits',find(inv,['spent_credits','lifetime_spent_credits','total_spent_credits']))
 nxt=find(rest,['opens_at','opensAt','next_supply_at','nextSupplyAt'],True)
 if nxt is None or nxt<=now:errs.append('next_supply_at:stale_or_unverified');nxt=None
 cat={}
 for x in arr(raw.get('catalog'),('items','catalog','products','goods','data')):
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv,('units','items','data')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':sr,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand'),('signals','items','data')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':find(inv,['capital_credits','initial_capital','received_capital','start']),'acquired_units':ac,'spent_credits':sp},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf-8')
 for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
