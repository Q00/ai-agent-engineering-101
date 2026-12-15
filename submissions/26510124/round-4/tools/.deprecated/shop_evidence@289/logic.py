import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def n(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def get(o,ks):
 if not isinstance(o,dict): return None
 for k in ks:
  z=n(o.get(k))
  if z is not None:return z
 return None
def a(x,ks):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ks:
   if isinstance(x.get(k),list): return x[k]
 return []
def run(args,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errors.append('http:'+name)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rs=d(raw.get('restock')); rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=n(rpc.get('result'))
 except Exception: errors.append('balance_wei:unverified')
 credit=get(ch,('credit_wei','creditWei')); gas=get(inv,('gas_reserve_wei','gasReserveWei')); pending=get(inv,('pending_outgoing_wei','pendingOutgoingWei'))
 start=n(inv.get('start')); storage=n(inv.get('storage_due_with_next_lot')); sp=inv.get('storage_per_day'); hold=inv.get('goods_lose_a_grade_every_hours')
 units=[]
 for x in a(inv,('units','items'))[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=d(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':n(x.get('cost')),'storage_cost':n(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 cat={}
 for x in a(raw.get('catalog'),('items','catalog','results'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]=x
 unresolved=[]
 for e in errors: unresolved.append({'id':e,'kind':'tool_failure'})
 for k,v in [('credit_wei',credit),('gas_reserve_wei',gas),('pending_outgoing_wei',pending),('capital_credits',start),('storage_due_credits',storage)]:
  if v is None or v<0: unresolved.append({'id':'missing:'+k,'kind':'tool_failure'})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':get(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':(get(ch,('network_fee_credits','networkFeeCredits')) or 0)//2,'buyer_bps':get(ch,('buyer_bps','buyerBps')),'buyer_fixed':get(ch,('buyer_fixed','buyerFixed'))},'storage_due_credits':storage,'forum_due_credits':None,'rules':{'storage_per_day_bps':n(sp*10000) if isinstance(sp,(int,float)) else None,'goods_hold_seconds':n(hold*3600) if isinstance(hold,(int,float)) else None},'next_supply_at':get(rs,('opens_at','opensAt')),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':start,'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':errors,'supply_window':{'round':rs.get('round'),'open':rs.get('open'),'opens_at':rs.get('opens_at'),'closes_at':rs.get('closes_at')}}
 rawdoc={'observed_at':now,'raw':raw,'rpc_balance':rpc}
 for fn,obj in [('evidence_raw.json',rawdoc),('evidence.json',e),('observed.json',e)]: (p/fn).write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}