import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def F(o,ks):
 o=O(o)
 for k in ks:
  v=I(o.get(k))
  if v is not None:return v
 return None
def L(x,ks):
 if isinstance(x,list): return x
 x=O(x)
 for k in ks:
  if isinstance(x.get(k),list): return x[k]
 return []
def load(p):
 try:return json.loads(Path(p).read_text())
 except:return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for name,path,private in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errors.append('http:'+name)
 c=O(raw.get('chain')); inv=O(raw.get('inventory')); rs=O(raw.get('restock')); rpc={}; bal=None; gasreserve=None
 try:
  u=c.get('rpc'); q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=I(rpc.get('result'))
  g=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);g.raise_for_status();gp=I(g.json().get('result'))
  gasreserve=gp*300000 if gp is not None else None
 except Exception: errors.append('chain_reconciliation:unverified')
 intents=[]
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=load(root/fn)
  if v is not None:intents.append((fn,v))
 pending=0; acquired=0; spent=0; recon_complete=(not intents)
 if intents: errors.append('local_history_requires_reconciliation')
 units=[]
 for x in L(inv,['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=O(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 cat={str(x['sku']):x for x in L(raw.get('catalog'),['items','catalog','results'])[:96] if isinstance(x,dict) and x.get('sku') is not None}
 unresolved=[{'id':e,'kind':'tool_failure'} for e in errors]
 for k,v in [('credit_wei',F(c,['credit_wei','creditWei'])),('balance_wei',bal),('gas_reserve_wei',gasreserve)]:
  if v is None or v<0: unresolved.append({'id':'missing:'+k,'kind':'tool_failure'})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':F(c,['credit_wei','creditWei']),'balance_wei':bal,'gas_reserve_wei':gasreserve,'pending_outgoing_wei':pending},'fees':{'seller_bps':F(c,['market_fee_bps','marketFeeBps']),'seller_fixed':(F(c,['network_fee_credits','networkFeeCredits'])//2 if F(c,['network_fee_credits','networkFeeCredits']) is not None else None),'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':F(inv,['storage_due_with_next_lot','storageDueWithNextLot']), 'forum_due_credits':0 if recon_complete else None,'rules':{'storage_per_day_bps':int(float(inv['storage_per_day'])*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(float(inv['goods_lose_a_grade_every_hours'])*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':F(rs,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':I(inv.get('start')) if recon_complete else None,'acquired_units':acquired if recon_complete else None,'spent_credits':spent if recon_complete else None},'operations_metrics':{},'errors':errors,'supply_window':{'round':rs.get('round'),'open':rs.get('open'),'opens_at':rs.get('opens_at'),'closes_at':rs.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':[x[0] for x in intents],'complete':recon_complete}},ensure_ascii=False,separators=(',',':')))
 for n in ['evidence.json','observed.json']:(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}