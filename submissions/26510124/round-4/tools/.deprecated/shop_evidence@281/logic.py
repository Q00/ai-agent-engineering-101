import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def find(x,names):
 if isinstance(x,dict):
  for k,v in x.items():
   if k in names:
    z=I(v)
    if z is not None:return z
  for v in x.values():
   z=find(v,names)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=find(v,names)
   if z is not None:return z
 return None
def arr(x,names):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in names:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};errors.append('http:'+n)
 ch=D(raw.get('chain'));inv=raw.get('inventory');rpc={};bal=None
 try:
  q=httpx.post(D(ch).get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=I(rpc.get('result'))
 except Exception: errors.append('balance_wei:unverified')
 def req(label,obj,names,positive=False):
  z=find(obj,set(names))
  if z is None or (positive and z<1): errors.append('unverified:'+label)
  return z
 def units_of(x):
  out=[]
  for u in arr(x,('units','items','data','results')):
   if isinstance(u,dict) and u.get('unit') is not None:
    c=D(u.get('cert'));out.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost',0)),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
  return out
 cat={}
 for x in arr(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',ch,('credit_wei','creditWei'),True),'balance_wei':bal,'gas_reserve_wei':req('gas_reserve_wei',inv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve')),'pending_outgoing_wei':req('pending_outgoing_wei',inv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'))},'fees':{'seller_bps':find(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':find(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':req('buyer_bps',ch,('buyer_bps','buyerBps')),'buyer_fixed':req('buyer_fixed',ch,('buyer_fixed','buyerFixed'))},'storage_due_credits':req('storage_due_credits',inv,('storage_due_credits','storageDueCredits','storage_due','storageDue')),'forum_due_credits':req('forum_due_credits',raw.get('forum'),('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits')),'rules':{'storage_per_day_bps':req('storage_per_day_bps',inv,('storage_per_day_bps','storagePerDayBps')),'goods_hold_seconds':req('goods_hold_seconds',inv,('goods_hold_seconds','goodsHoldSeconds'),True)},'next_supply_at':find(raw.get('restock'),{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':cat,'units':units_of(inv),'sales':[],'demand_signals':arr(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':req('capital_credits',inv,('capital_credits','capitalCredits','initial_capital','received_capital')),'acquired_units':req('acquired_units',inv,('acquired_units','acquiredUnits','lifetime_acquired_units')),'spent_credits':req('spent_credits',inv,('spent_credits','spentCredits','lifetime_spent_credits'))},'operations_metrics':{}}
 src={'inventory_balance':D(inv).get('balance'),'inventory_start':D(inv).get('start'),'inventory_restock':D(inv).get('restock'),'restock_window':raw.get('restock')};payload={'observed_at':now,'raw':raw,'normalized_sources':src,'rpc_balance':rpc}
 (p/'evidence_raw.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}