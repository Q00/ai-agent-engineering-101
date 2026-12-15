import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def find(x,keys):
 if isinstance(x,dict):
  for k,v in x.items():
   if k in keys:
    z=I(v)
    if z is not None:return z
  for v in x.values():
   z=find(v,keys)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=find(v,keys)
   if z is not None:return z
 return None
def arr(x,keys):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as ex: raw[n]={'error':str(ex)};errs.append('http:'+n)
 ch=D(raw.get('chain'));inv=raw.get('inventory');rst=raw.get('restock');forum=raw.get('forum');nowwin=find(rst,{'opens_at','opensAt','next_supply_at','nextSupplyAt'})
 rpc={};bw=None
 try:
  q=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bw=I(rpc.get('result'))
 except Exception as ex: errs.append('balance_wei:unverified')
 def val(name,x,keys,pos=False):
  z=find(x,keys)
  if z is None or (pos and z<1):errs.append('unverified:'+name)
  return z
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':val('credit_wei',ch,{'credit_wei','creditWei'},True),'balance_wei':bw,'gas_reserve_wei':val('gas_reserve_wei',inv,{'gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'}),'pending_outgoing_wei':val('pending_outgoing_wei',inv,{'pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'})},'fees':{'seller_bps':find(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':find(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':val('buyer_bps',ch,{'buyer_bps','buyerBps'}),'buyer_fixed':val('buyer_fixed',ch,{'buyer_fixed','buyerFixed'})},'storage_due_credits':val('storage_due_credits',inv,{'storage_due_credits','storageDueCredits','storage_due','storageDue'}),'forum_due_credits':val('forum_due_credits',forum,{'forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'}),'rules':{'storage_per_day_bps':val('storage_per_day_bps',inv,{'storage_per_day_bps','storagePerDayBps'}),'goods_hold_seconds':val('goods_hold_seconds',inv,{'goods_hold_seconds','goodsHoldSeconds'},True)},'next_supply_at':nowwin,'catalog':{},'units':[],'sales':[],'demand_signals':arr(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':val('capital_credits',inv,{'capital_credits','capitalCredits','initial_capital','received_capital'}),'acquired_units':val('acquired_units',inv,{'acquired_units','acquiredUnits','lifetime_acquired_units'}),'spent_credits':val('spent_credits',inv,{'spent_credits','spentCredits','lifetime_spent_credits'})},'operations_metrics':{}}
 for x in arr(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in arr(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e['service']['unresolved']=sorted(set(errs));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}