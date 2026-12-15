import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def scalar(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x:
    z=N(x[k])
    if z is not None:return z
  for v in x.values():
   z=scalar(v,keys)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=scalar(v,keys)
   if z is not None:return z
 return None
def arrays(x,keys):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,private in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as ex:raw[n]={'error':str(ex)};err.append('http:'+n)
 ch=D(raw.get('chain'));inv=raw.get('inventory');invD=D(inv);bal=invD.get('balance');start=invD.get('start');ir=invD.get('restock');rw=D(raw.get('restock'));rpc={};bw=None
 try:
  q=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bw=N(rpc.get('result'))
 except Exception:err.append('balance_wei:unverified')
 def req(k,v,pos=False):
  if v is None or (pos and v<1):err.append('unverified:'+k)
  return v
 def from_any(x,keys):
  z=N(x)
  return z if z is not None else scalar(x,keys)
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',scalar(ch,{'credit_wei','creditWei'}),True),'balance_wei':bw,'gas_reserve_wei':req('gas_reserve_wei',scalar(bal or inv,{'gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'})),'pending_outgoing_wei':req('pending_outgoing_wei',scalar(bal or inv,{'pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'}))},'fees':{'seller_bps':scalar(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':scalar(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':req('buyer_bps',scalar(ch,{'buyer_bps','buyerBps'})),'buyer_fixed':req('buyer_fixed',scalar(ch,{'buyer_fixed','buyerFixed'}))},'storage_due_credits':req('storage_due_credits',from_any(ir,{'storage_due_credits','storageDueCredits','storage_due','storageDue'})),'forum_due_credits':req('forum_due_credits',scalar(raw.get('forum'),{'forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'})),'rules':{'storage_per_day_bps':req('storage_per_day_bps',scalar(ir or rw,{'storage_per_day_bps','storagePerDayBps'})),'goods_hold_seconds':req('goods_hold_seconds',scalar(ir or rw,{'goods_hold_seconds','goodsHoldSeconds'}),True)},'next_supply_at':scalar(rw,{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':{},'units':[],'sales':[],'demand_signals':arrays(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',from_any(start,{'capital_credits','capitalCredits','initial_capital','received_capital'})),'acquired_units':req('acquired_units',from_any(start,{'acquired_units','acquiredUnits','lifetime_acquired_units'})),'spent_credits':req('spent_credits',from_any(start,{'spent_credits','spentCredits','lifetime_spent_credits'}))},'operations_metrics':{}}
 for x in arrays(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in arrays(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e['service']['unresolved']=sorted(set(err));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}