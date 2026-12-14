import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except Exception:return None
def arr(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('units','items','data','signals','catalog','products','goods'):
   if isinstance(x.get(k),list): return x[k]
 return []
def val(obj,names):
 obj=D(obj)
 for k in names:
  if k in obj:
   v=obj[k]
   if isinstance(v,dict):
    for q in ('credits','credit','amount','value','wei','total','count','seconds','bps'):
     z=N(v.get(q))
     if z is not None:return z
   else:
    z=N(v)
    if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)}; errs.append('http:'+name)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rw=D(raw.get('restock')); ir=D(inv.get('restock'))
 rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); bal=N(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 def req(label,v,positive=False):
  if v is None or (positive and v<1): errs.append('unverified:'+label)
  return v
 gas=req('gas_reserve_wei',val(inv,['gas_reserve_wei','gasReserveWei']))
 pending=req('pending_outgoing_wei',val(inv,['pending_outgoing_wei','pendingOutgoingWei']))
 buyer_bps=req('buyer_bps',val(ch,['buyer_bps','buyerBps']))
 buyer_fixed=req('buyer_fixed',val(ch,['buyer_fixed','buyerFixed','buyer_fee_credits']))
 storage_rate=req('storage_per_day_bps',val(ir,['storage_per_day_bps','storagePerDayBps','storage_bps']))
 hold=req('goods_hold_seconds',val(ir,['goods_hold_seconds','goodsHoldSeconds','hold_seconds']),True)
 storage_due=req('storage_due_credits',val(ir,['storage_due_credits','storageDueCredits','storage_due']))
 forum_due=req('forum_due_credits',val(D(raw.get('forum')),['forum_due_credits','forumDueCredits','forum_due']))
 acquired=req('acquired_units',val(inv,['acquired_units','lifetime_acquired_units','total_acquired_units']))
 spent=req('spent_credits',val(inv,['spent_credits','lifetime_spent_credits','total_spent_credits']))
 nxt=val(rw,['opens_at','opensAt','next_supply_at','nextSupplyAt'])
 if nxt is None or nxt<=now: errs.append('next_supply_at:stale_or_unverified'); nxt=None
 cat={}
 for x in arr(raw.get('catalog')):
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert')); units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_rate,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':req('capital_credits',val(inv,['capital_credits','initial_capital','received_capital','start'])),'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf-8')
 for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
