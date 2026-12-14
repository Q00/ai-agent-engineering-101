import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def pick(o,names):
 if not isinstance(o,dict): return None
 for n in names:
  if n in o:
   z=num(o[n])
   if z is not None:return z
 return None
def arr(o,names=()):
 if isinstance(o,list): return o
 if isinstance(o,dict):
  for n in names:
   if isinstance(o.get(n),list): return o[n]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,priv in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if priv else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)}; errs.append('http:'+name)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rest=d(raw.get('restock')); forum=raw.get('forum')
 rpc={}; bal=None
 try:
  url=ch.get('rpc')
  q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=num(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 units=[]
 for u in arr(inv,('units','items')):
  if not isinstance(u,dict) or u.get('unit') is None: continue
  cert=d(u.get('cert')); units.append({'id':str(u.get('unit')),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':num(u.get('cost')),'storage_cost':num(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
 cat={}
 for x in arr(raw.get('catalog'),('items','catalog','results')):
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x.get(k) for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds')}
 def required(label,value,positive=False):
  if value is None or (positive and value<1): errs.append('unverified:'+label)
  return value
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':required('credit_wei',pick(ch,('credit_wei','creditWei')),True),'balance_wei':bal,'gas_reserve_wei':required('gas_reserve_wei',pick(inv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'))),'pending_outgoing_wei':required('pending_outgoing_wei',pick(inv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing')))},'fees':{'seller_bps':pick(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':pick(ch,('network_fee_credits','networkFeeCredits')),'buyer_bps':required('buyer_bps',pick(ch,('buyer_bps','buyerBps'))),'buyer_fixed':required('buyer_fixed',pick(ch,('buyer_fixed','buyerFixed')))},'storage_due_credits':required('storage_due_credits',pick(inv,('storage_due_credits','storageDueCredits','storage_due','storageDue'))),'forum_due_credits':required('forum_due_credits',pick(d(forum),('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'))),'rules':{'storage_per_day_bps':required('storage_per_day_bps',pick(inv,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':required('goods_hold_seconds',pick(inv,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':pick(rest,('opens_at','opensAt','next_supply_at','nextSupplyAt')),'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand'),('items','signals','results')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':required('capital_credits',pick(inv,('capital_credits','capitalCredits','initial_capital','received_capital'))),'acquired_units':required('acquired_units',pick(inv,('acquired_units','acquiredUnits','lifetime_acquired_units'))),'spent_credits':required('spent_credits',pick(inv,('spent_credits','spentCredits','lifetime_spent_credits')))},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'): (root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}