import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def find(o,keys):
 if isinstance(o,dict):
  for k in keys:
   v=N(o.get(k))
   if v is not None:return v
  for v in o.values():
   z=find(v,keys)
   if z is not None:return z
 return None
def arr(x,keys):
 if isinstance(x,list):return x
 x=D(x)
 for k in keys:
  if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 t=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};bad=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};bad.append('http:'+n)
 ch=D(raw.get('chain'));iv=raw.get('inventory');rs=D(raw.get('restock'));fo=raw.get('forum');rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'))
 except: bad.append('balance_wei:unverified')
 def req(k,v,positive=False):
  if v is None or (positive and v<1) or (not positive and v<0):bad.append('unverified:'+k)
  return v
 units=[]
 for x in arr(iv,('units','items'))[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':t,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 cat={}
 for x in arr(raw.get('catalog'),('items','catalog','results'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x.get(k) for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds')}
 e={'round':4,'observed_at':t,'source':kit.market,'money':{'credit_wei':req('credit_wei',find(ch,('credit_wei','creditWei')),True),'balance_wei':bal,'gas_reserve_wei':req('gas_reserve_wei',find(iv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'))),'pending_outgoing_wei':req('pending_outgoing_wei',find(iv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing')))},'fees':{'seller_bps':find(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':find(ch,('network_fee_credits','networkFeeCredits')),'buyer_bps':req('buyer_bps',find(ch,('buyer_bps','buyerBps'))),'buyer_fixed':req('buyer_fixed',find(ch,('buyer_fixed','buyerFixed')))},'storage_due_credits':req('storage_due_credits',find(iv,('storage_due_credits','storageDueCredits','storage_due','storageDue'))),'forum_due_credits':req('forum_due_credits',find(fo,('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'))),'rules':{'storage_per_day_bps':req('storage_per_day_bps',find(iv,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':req('goods_hold_seconds',find(iv,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':req('next_supply_at',find(rs,('opens_at','opensAt','next_supply_at','nextSupplyAt')),True),'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand'),('items','signals','results'))[:64],'service':{'checked_at':t,'unresolved':sorted(set(bad))},'launch':{'capital_credits':req('capital_credits',find(iv,('capital_credits','capitalCredits','initial_capital','received_capital','start','balance'))),'acquired_units':req('acquired_units',find(iv,('acquired_units','acquiredUnits','lifetime_acquired_units'))),'spent_credits':req('spent_credits',find(iv,('spent_credits','spentCredits','lifetime_spent_credits')))},'operations_metrics':{},'restock_window':{'round':find(rs,('round',)),'open':D(rs).get('open'),'opens_at':find(rs,('opens_at','opensAt')),'closes_at':find(rs,('closes_at','closesAt'))}}
 rawdoc={'observed_at':t,'raw':raw,'rpc_balance':rpc}
 (p/'evidence_raw.json').write_text(json.dumps(rawdoc,ensure_ascii=False),encoding='utf8');(p/'observed.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8');(p/'evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}