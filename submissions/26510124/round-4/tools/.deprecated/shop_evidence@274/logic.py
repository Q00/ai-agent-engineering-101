import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 if x is None or isinstance(x,bool): return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def find(x,names):
 if isinstance(x,dict):
  for k,v in x.items():
   if k in names:
    z=I(v)
    if z is not None:return z
   z=find(v,names)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=find(v,names)
   if z is not None:return z
 return None
def arr(x,keys):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 calls=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,private in calls:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as ex:raw[name]={'error':str(ex)};errors.append('http:'+name)
 ch=raw.get('chain');inv=D(raw.get('inventory'));bal=inv.get('balance');start=inv.get('start');rest=raw.get('restock');rpc={};balance_wei=None
 try:
  q=httpx.post(D(ch).get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance_wei=I(rpc.get('result'))
 except Exception:errors.append('balance_wei:unverified')
 def req(k,v,positive=False):
  if v is None or (positive and v<1):errors.append('unverified:'+k)
  return v
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',find(ch,{'credit_wei','creditWei'}),True),'balance_wei':balance_wei,'gas_reserve_wei':req('gas_reserve_wei',find(bal,{'gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'})),'pending_outgoing_wei':req('pending_outgoing_wei',find(bal,{'pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'}))},'fees':{'seller_bps':find(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':find(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':req('buyer_bps',find(ch,{'buyer_bps','buyerBps'})),'buyer_fixed':req('buyer_fixed',find(ch,{'buyer_fixed','buyerFixed'}))},'storage_due_credits':req('storage_due_credits',find(bal,{'storage_due_credits','storageDueCredits','storage_due'})),'forum_due_credits':req('forum_due_credits',find(raw.get('forum'),{'forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'})),'rules':{'storage_per_day_bps':req('storage_per_day_bps',find(rest,{'storage_per_day_bps','storagePerDayBps'})),'goods_hold_seconds':req('goods_hold_seconds',find(rest,{'goods_hold_seconds','goodsHoldSeconds'}),True)},'next_supply_at':find(rest,{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':{},'units':[],'sales':[],'demand_signals':arr(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',find(start,{'capital_credits','capitalCredits','initial_capital','received_capital'})),'acquired_units':req('acquired_units',find(start,{'acquired_units','acquiredUnits','lifetime_acquired_units'})),'spent_credits':req('spent_credits',find(start,{'spent_credits','spentCredits','lifetime_spent_credits'}))},'operations_metrics':{}}
 if e['next_supply_at'] is None or e['next_supply_at']<=now:e['next_supply_at']=None;errors.append('next_supply_at:stale_or_unverified')
 for x in arr(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in arr(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e['service']['unresolved']=sorted(set(errors));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}