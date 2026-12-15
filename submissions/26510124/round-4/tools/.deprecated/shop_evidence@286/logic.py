import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def pick(o,ks):
 o=d(o)
 for k in ks:
  v=num(o.get(k))
  if v is not None:return v
 return None
def arr(x,ks):
 if isinstance(x,list):return x
 x=d(x)
 for k in ks:
  if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};errs.append('http:'+n)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=num(rpc.get('result'))
 except Exception as e: errs.append('balance_wei:unverified')
 def req(name,v,positive=False):
  if v is None or (positive and v<1):errs.append('unverified:'+name)
  return v
 units=[]
 for x in arr(inv,('units','items'))[:60]:
  if not isinstance(x,dict) or x.get('unit') is None:continue
  cert=d(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':num(x.get('cost')),'storage_cost':num(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 catalog={}
 for x in arr(raw.get('catalog'),('items','catalog','results'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x.get(k) for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds')}
 rest=d(raw.get('restock'))
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',pick(ch,('credit_wei','creditWei')),True),'balance_wei':bal,'gas_reserve_wei':req('gas_reserve_wei',pick(inv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'))),'pending_outgoing_wei':req('pending_outgoing_wei',pick(inv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing')))},'fees':{'seller_bps':pick(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':pick(ch,('network_fee_credits','networkFeeCredits')),'buyer_bps':req('buyer_bps',pick(ch,('buyer_bps','buyerBps'))),'buyer_fixed':req('buyer_fixed',pick(ch,('buyer_fixed','buyerFixed')))},'storage_due_credits':req('storage_due_credits',pick(inv,('storage_due_credits','storageDueCredits','storage_due','storageDue'))),'forum_due_credits':req('forum_due_credits',pick(d(raw.get('forum')),('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'))),'rules':{'storage_per_day_bps':req('storage_per_day_bps',pick(inv,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':req('goods_hold_seconds',pick(inv,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':pick(rest,('opens_at','opensAt','next_supply_at','nextSupplyAt')),'catalog':catalog,'units':units,'sales':[],'demand_signals':arr(raw.get('demand'),('items','signals','results'))[:64],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':req('capital_credits',pick(inv,('capital_credits','capitalCredits','initial_capital','received_capital'))),'acquired_units':req('acquired_units',pick(inv,('acquired_units','acquiredUnits','lifetime_acquired_units'))),'spent_credits':req('spent_credits',pick(inv,('spent_credits','spentCredits','lifetime_spent_credits')))},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 (p/'observed.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 (p/'evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}