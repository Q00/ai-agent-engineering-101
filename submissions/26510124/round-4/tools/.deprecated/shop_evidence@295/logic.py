import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def first(o,ks):
 o=d(o)
 for k in ks:
  v=num(o.get(k))
  if v is not None:return v
 return None
def arr(x,ks):
 if isinstance(x,list): return x
 x=d(x)
 for k in ks:
  if isinstance(x.get(k),list): return x[k]
 return []
def read(p):
 try:return json.loads(Path(p).read_text())
 except:return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};errs.append('http:'+n)
 c=d(raw.get('chain')); inv=d(raw.get('inventory')); rs=d(raw.get('restock')); rpc={}; bal=None; gas=None
 try:
  u=c.get('rpc'); q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=num(rpc.get('result'))
  g=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);g.raise_for_status();gp=num(g.json().get('result'));gas=gp*300000 if gp is not None else None
 except Exception as e: errs.append('chain_reconciliation:unverified')
 files={};
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=read(root/fn)
  if v is not None: files[fn]=v
 complete=bal is not None and first(c,['credit_wei','creditWei']) is not None and not files and not errs
 if files: errs.append('local_history_requires_reconciliation')
 if errs: errs.append('reconciliation_incomplete')
 units=[]
 for x in arr(inv,['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=d(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':num(x.get('cost')),'storage_cost':num(x.get('storage_cost')) or 0,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 cat={str(x['sku']):x for x in arr(raw.get('catalog'),['items','catalog','results'])[:96] if isinstance(x,dict) and x.get('sku') is not None}
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':first(c,['credit_wei','creditWei']),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':first(c,['market_fee_bps','marketFeeBps']),'seller_fixed':(first(c,['network_fee_credits','networkFeeCredits'])//2 if first(c,['network_fee_credits','networkFeeCredits']) is not None else None),'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':num(inv.get('storage_due_with_next_lot')) if num(inv.get('storage_due_with_next_lot')) is not None else None,'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(float(inv['storage_per_day'])*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(float(inv['goods_lose_a_grade_every_hours'])*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':first(rs,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':[{'id':x,'kind':'tool_failure'} for x in errs]},'launch':{'capital_credits':num(inv.get('start')) if complete else None,'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errs,'supply_window':{'round':rs.get('round'),'open':rs.get('open'),'opens_at':rs.get('opens_at'),'closes_at':rs.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for n in ['evidence.json','observed.json']:(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errs,'unresolved':len(errs),'units':len(units),'catalog':len(cat)}