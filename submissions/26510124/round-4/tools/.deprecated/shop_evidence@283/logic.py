import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if isinstance(x,bool) or x is None:return None
  return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def find(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x:
    z=N(x[k])
    if z is not None:return z
  for v in x.values():
   z=find(v,keys)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=find(v,keys)
   if z is not None:return z
 return None
def rows(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('items','units','data','results','catalog','signals'):
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for name,path,private in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw['chain']); inv=raw['inventory']; rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 def req(label,obj,keys,pos=False):
  z=find(obj,set(keys))
  if z is None or (pos and z<1):errs.append('unverified:'+label)
  return z
 units=[]
 for u in rows(inv):
  if not isinstance(u,dict) or u.get('unit') is None:continue
  c=D(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost',0)),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 cat={}
 for x in rows(raw['catalog']):
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',ch,('credit_wei','creditWei'),True),'balance_wei':bal,'gas_reserve_wei':req('gas_reserve_wei',inv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve')),'pending_outgoing_wei':req('pending_outgoing_wei',inv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'))},'fees':{'seller_bps':find(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':find(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':req('buyer_bps',ch,('buyer_bps','buyerBps')),'buyer_fixed':req('buyer_fixed',ch,('buyer_fixed','buyerFixed'))},'storage_due_credits':req('storage_due_credits',inv,('storage_due_credits','storageDueCredits','storage_due','storageDue')),'forum_due_credits':req('forum_due_credits',raw['forum'],('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits')),'rules':{'storage_per_day_bps':req('storage_per_day_bps',inv,('storage_per_day_bps','storagePerDayBps')),'goods_hold_seconds':req('goods_hold_seconds',inv,('goods_hold_seconds','goodsHoldSeconds'),True)},'next_supply_at':find(raw['restock'],{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':cat,'units':units,'sales':[],'demand_signals':rows(raw['demand']),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':req('capital_credits',inv,('capital_credits','capitalCredits','initial_capital','received_capital')),'acquired_units':req('acquired_units',inv,('acquired_units','acquiredUnits','lifetime_acquired_units')),'spent_credits':req('spent_credits',inv,('spent_credits','spentCredits','lifetime_spent_credits'))},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}