import json,time,httpx,datetime
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except Exception:return None
def ts(x):
 n=I(x)
 if n is not None:return n
 if isinstance(x,str):
  try:return int(datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp())
  except Exception:return None
 return None
def arr(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('units','items','data','signals','catalog','products','goods'):
   if isinstance(x.get(k),list): return x[k]
 return []
def pick(x,keys):
 x=D(x)
 for k in keys:
  if k in x:
   v=x[k]
   if isinstance(v,dict):
    for q in ('credits','credit','amount','value','total','count','wei','seconds','bps'):
     n=I(v.get(q))
     if n is not None:return n
   else:
    n=I(v)
    if n is not None:return n
 return None
def run(args,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};errs.append('http:'+n)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); balance=D(inv.get('balance')); start=D(inv.get('start')); rules=D(inv.get('restock')); rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=I(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 def req(k,v,pos=False):
  if v is None or (pos and v<1): errs.append('unverified:'+k)
  return v
 gas=req('gas_reserve_wei',pick(inv,('gas_reserve_wei','gasReserveWei'))); pend=req('pending_outgoing_wei',pick(inv,('pending_outgoing_wei','pendingOutgoingWei')))
 bb=req('buyer_bps',pick(ch,('buyer_bps','buyerBps','buyer_fee_bps'))); bf=req('buyer_fixed',pick(ch,('buyer_fixed','buyerFixed','buyer_fee_credits')))
 storage=req('storage_per_day_bps',pick(rules,('storage_per_day_bps','storagePerDayBps','storage_bps'))); hold=req('goods_hold_seconds',pick(rules,('goods_hold_seconds','goodsHoldSeconds','hold_seconds')),True)
 sd=req('storage_due_credits',pick(inv,('storage_due_credits','storageDueCredits','storage_due'))); fd=req('forum_due_credits',pick(raw.get('forum'),('forum_due_credits','forumDueCredits','forum_due')))
 acquired=req('acquired_units',pick(start,('acquired_units','units','acquired'))); spent=req('spent_credits',pick(start,('spent_credits','spent','total_spent')))
 nxt=ts(rest.get('opens_at',rest.get('opensAt',rest.get('next_supply_at'))))
 if nxt is None or nxt<=now: errs.append('next_supply_at:stale_or_unverified');nxt=None
 cat={}
 for x in arr(raw.get('catalog')):
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv.get('units')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':I(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pend},'fees':{'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':pick(balance,('credits','credit','amount','value')),'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for n in ('evidence.json','observed.json'):(p/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
