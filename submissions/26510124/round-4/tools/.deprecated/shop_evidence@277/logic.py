import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def deep(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x:
    z=N(x[k])
    if z is not None:return z
  for v in x.values():
   z=deep(v,keys)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=deep(v,keys)
   if z is not None:return z
 return None
def direct_or_deep(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x:
    z=N(x[k])
    if z is not None:return z
 return deep(x,keys)
def arr(x,keys):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for name,path,private in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as ex: raw[name]={'error':str(ex)};errors.append('http:'+name)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); ib=D(inv.get('balance')); ist=D(inv.get('start')); ir=D(inv.get('restock'))
 rpc={}; balance_wei=None
 try:
  q=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance_wei=N(rpc.get('result'))
 except Exception: errors.append('balance_wei:unverified')
 def req(k,v,pos=False):
  if v is None or (pos and v<1):errors.append('unverified:'+k)
  return v
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',direct_or_deep(ch,{'credit_wei','creditWei'}),True),'balance_wei':balance_wei,'gas_reserve_wei':req('gas_reserve_wei',direct_or_deep(ib or inv,{'gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'})),'pending_outgoing_wei':req('pending_outgoing_wei',direct_or_deep(ib or inv,{'pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'}))},'fees':{'seller_bps':direct_or_deep(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':direct_or_deep(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':req('buyer_bps',direct_or_deep(ch,{'buyer_bps','buyerBps'})),'buyer_fixed':req('buyer_fixed',direct_or_deep(ch,{'buyer_fixed','buyerFixed'}))},'storage_due_credits':req('storage_due_credits',direct_or_deep(ir or inv,{'storage_due_credits','storageDueCredits','storage_due','storageDue'})),'forum_due_credits':req('forum_due_credits',deep(raw.get('forum'),{'forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'})),'rules':{'storage_per_day_bps':req('storage_per_day_bps',direct_or_deep(ir or rest,{'storage_per_day_bps','storagePerDayBps'})),'goods_hold_seconds':req('goods_hold_seconds',direct_or_deep(ir or rest,{'goods_hold_seconds','goodsHoldSeconds'}),True)},'next_supply_at':direct_or_deep(rest,{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':{},'units':[],'sales':[],'demand_signals':arr(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',direct_or_deep(ist or inv,{'capital_credits','capitalCredits','initial_capital','received_capital'})),'acquired_units':req('acquired_units',direct_or_deep(ist or inv,{'acquired_units','acquiredUnits','lifetime_acquired_units'})),'spent_credits':req('spent_credits',direct_or_deep(ist or inv,{'spent_credits','spentCredits','lifetime_spent_credits'}))},'operations_metrics':{}}
 for x in arr(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in arr(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 if e['next_supply_at'] is None or e['next_supply_at']<=now: errors.append('next_supply_at:stale_or_unverified');e['next_supply_at']=None
 e['service']['unresolved']=sorted(set(errors));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}