import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 if x is None or isinstance(x,bool): return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def field(o,names):
 o=D(o)
 for n in names:
  if n in o:
   v=o[n]
   if isinstance(v,(int,float,str)) and I(v) is not None:return I(v)
   if isinstance(v,dict):
    for q in ('credits','credit','amount','value','wei','seconds','bps'):
     if q in v and I(v[q]) is not None:return I(v[q])
 return None
def listval(o):
 if isinstance(o,list):return o
 o=D(o)
 for k in ('units','items','data','results','signals','catalog','demand'):
  if isinstance(o.get(k),list):return o[k]
 return []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as ex:
   raw[name]={'error':str(ex)};errors.append('http:'+name)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); bal=D(inv.get('balance')); start=D(inv.get('start')); rest=D(raw.get('restock')); rpc={}; balance_wei=None
 try:
  if not ch.get('rpc'): raise ValueError('missing rpc')
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance_wei=I(rpc.get('result'))
 except Exception: errors.append('balance_wei:unverified')
 def req(name,v,positive=False):
  if v is None or (positive and v<1):errors.append('unverified:'+name)
  return v
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',field(ch,('credit_wei','creditWei')),True),'balance_wei':balance_wei,'gas_reserve_wei':req('gas_reserve_wei',field(bal,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'))),'pending_outgoing_wei':req('pending_outgoing_wei',field(bal,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing')))},'fees':{'seller_bps':field(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':field(ch,('network_fee_credits','networkFeeCredits')),'buyer_bps':req('buyer_bps',field(ch,('buyer_bps','buyerBps'))),'buyer_fixed':req('buyer_fixed',field(ch,('buyer_fixed','buyerFixed')))},'storage_due_credits':req('storage_due_credits',field(bal,('storage_due_credits','storageDueCredits'))),'forum_due_credits':req('forum_due_credits',field(raw.get('forum'),('forum_due_credits','forumDueCredits'))),'rules':{'storage_per_day_bps':req('storage_per_day_bps',field(rest,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':req('goods_hold_seconds',field(rest,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':field(rest,('opens_at','opensAt','next_supply_at','nextSupplyAt')),'catalog':{},'units':[],'sales':[],'demand_signals':listval(raw.get('demand')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',field(start,('capital_credits','capitalCredits','initial_capital','received_capital'))),'acquired_units':req('acquired_units',field(start,('acquired_units','acquiredUnits','lifetime_acquired_units'))),'spent_credits':req('spent_credits',field(start,('spent_credits','spentCredits','lifetime_spent_credits')))},'operations_metrics':{}}
 if e['next_supply_at'] is None or e['next_supply_at']<=now:e['next_supply_at']=None;errors.append('next_supply_at:stale_or_unverified')
 for x in listval(raw.get('catalog')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in listval(inv.get('units')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e['service']['unresolved']=sorted(set(errors));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}