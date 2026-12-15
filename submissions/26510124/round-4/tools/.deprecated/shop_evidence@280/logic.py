import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def pick(x,ks):
 if not isinstance(x,dict): return None
 for k in ks:
  if k in x:
   z=I(x[k])
   if z is not None:return z
 return None
def arr(x,ks):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ks:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));win=D(raw.get('restock'));rpc={};bal=None
 try:
  q=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=I(rpc.get('result'))
 except Exception:err.append('balance_wei:unverified')
 def req(n,x,ks,pos=False):
  z=pick(x,ks)
  if z is None or (pos and z<1):err.append('unverified:'+n)
  return z
 cat={}
 for x in arr(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost',0)),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',ch,('credit_wei','creditWei'),True),'balance_wei':bal,'gas_reserve_wei':req('gas_reserve_wei',inv,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve')),'pending_outgoing_wei':req('pending_outgoing_wei',inv,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'))},'fees':{'seller_bps':pick(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':pick(ch,('network_fee_credits','networkFeeCredits')),'buyer_bps':req('buyer_bps',ch,('buyer_bps','buyerBps')),'buyer_fixed':req('buyer_fixed',ch,('buyer_fixed','buyerFixed'))},'storage_due_credits':req('storage_due_credits',inv,('storage_due_credits','storageDueCredits','storage_due','storageDue')),'forum_due_credits':req('forum_due_credits',raw.get('forum'),('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits')),'rules':{'storage_per_day_bps':req('storage_per_day_bps',inv,('storage_per_day_bps','storagePerDayBps')),'goods_hold_seconds':req('goods_hold_seconds',inv,('goods_hold_seconds','goodsHoldSeconds'),True)},'next_supply_at':I(win.get('opens_at')),'catalog':cat,'units':units,'sales':[],'demand_signals':arr(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':{'capital_credits':req('capital_credits',inv,('capital_credits','capitalCredits','initial_capital','received_capital')),'acquired_units':req('acquired_units',inv,('acquired_units','acquiredUnits','lifetime_acquired_units')),'spent_credits':req('spent_credits',inv,('spent_credits','spentCredits','lifetime_spent_credits'))},'operations_metrics':{}}
 src={'inventory_balance':inv.get('balance'),'inventory_start':inv.get('start'),'inventory_restock':inv.get('restock'),'restock_window':win};payload={'observed_at':now,'raw':raw,'normalized_sources':src,'rpc_balance':rpc}
 (p/'evidence_raw.json').write_text(json.dumps(payload,ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}