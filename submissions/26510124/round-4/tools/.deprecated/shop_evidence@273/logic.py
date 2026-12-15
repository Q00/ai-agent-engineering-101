import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 if x is None or isinstance(x,bool): return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def walk(x,names):
 if isinstance(x,dict):
  for k,v in x.items():
   if k in names:
    z=N(v)
    if z is not None:return z
   z=walk(v,names)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=walk(v,names)
   if z is not None:return z
 return None
def L(x,keys):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in keys:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 t=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as x:raw[n]={'error':str(x)};err.append('http:'+n)
 ch=raw.get('chain');inv=D(raw.get('inventory'));bal=inv.get('balance');st=inv.get('start');rs=raw.get('restock');rpc={};bw=None
 try:
  q=httpx.post(D(ch).get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bw=N(rpc.get('result'))
 except:err.append('balance_wei:unverified')
 def req(k,x,pos=False):
  if x is None or(pos and x<1):err.append('unverified:'+k)
  return x
 e={'round':4,'observed_at':t,'source':kit.market,'money':{'credit_wei':req('credit_wei',walk(ch,{'credit_wei','creditWei'}),1),'balance_wei':bw,'gas_reserve_wei':req('gas_reserve_wei',walk(bal,{'gas_reserve_wei','gasReserveWei'})),'pending_outgoing_wei':req('pending_outgoing_wei',walk(bal,{'pending_outgoing_wei','pendingOutgoingWei'}))},'fees':{'seller_bps':walk(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':walk(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':req('buyer_bps',walk(ch,{'buyer_bps','buyerBps'})),'buyer_fixed':req('buyer_fixed',walk(ch,{'buyer_fixed','buyerFixed'}))},'storage_due_credits':req('storage_due_credits',walk(bal,{'storage_due_credits','storageDueCredits'})),'forum_due_credits':req('forum_due_credits',walk(raw.get('forum'),{'forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'})),'rules':{'storage_per_day_bps':req('storage_per_day_bps',walk(rs,{'storage_per_day_bps','storagePerDayBps'})),'goods_hold_seconds':req('goods_hold_seconds',walk(rs,{'goods_hold_seconds','goodsHoldSeconds'}),True)},'next_supply_at':walk(rs,{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':{},'units':[],'sales':[],'demand_signals':L(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':t,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',walk(st,{'capital_credits','capitalCredits','initial_capital','received_capital'})),'acquired_units':req('acquired_units',walk(st,{'acquired_units','acquiredUnits','lifetime_acquired_units'})),'spent_credits':req('spent_credits',walk(st,{'spent_credits','spentCredits','lifetime_spent_credits'}))},'operations_metrics':{}}
 if e['next_supply_at'] is None or e['next_supply_at']<=t:e['next_supply_at']=None;err.append('next_supply_at:stale_or_unverified')
 for x in L(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in L(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e['service']['unresolved']=sorted(set(err));(p/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}