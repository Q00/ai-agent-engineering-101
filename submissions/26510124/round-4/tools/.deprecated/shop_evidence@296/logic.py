import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def F(o,ks):
 o=D(o)
 for k in ks:
  v=N(o.get(k))
  if v is not None:return v
 return None
def A(x,ks):
 if isinstance(x,list): return x
 x=D(x)
 for k in ks:
  if isinstance(x.get(k),list): return x[k]
 return []
def R(p):
 try:return json.loads(Path(p).read_text())
 except:return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   q=httpx.get(kit.market+path,headers=h,timeout=15); q.raise_for_status(); raw[name]=q.json()
  except Exception as e:
   raw[name]={'error':str(e)}; errors.append('http:'+name)
 chain=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock'))
 rpc={}; balance=None; gas=None
 try:
  url=chain.get('rpc'); q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); balance=N(rpc.get('result'))
  g=httpx.post(url,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15); g.raise_for_status(); gp=N(g.json().get('result')); gas=gp*300000 if gp is not None else None
 except Exception: errors.append('chain_reconciliation:unverified')
 local={}
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=R(root/fn)
  if v is not None: local[fn]=v
 complete=(balance is not None and F(chain,['credit_wei','creditWei']) is not None and not local and not errors)
 if local: errors.append('local_history_requires_reconciliation')
 if errors and 'reconciliation_incomplete' not in errors: errors.append('reconciliation_incomplete')
 units=[]
 for x in A(inv,['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=D(x.get('cert')); units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')) or 0,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 cat={str(x['sku']):x for x in A(raw.get('catalog'),['items','catalog','results'])[:96] if isinstance(x,dict) and x.get('sku') is not None}
 fee=F(chain,['network_fee_credits','networkFeeCredits'])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':F(chain,['credit_wei','creditWei']),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':F(chain,['market_fee_bps','marketFeeBps']),'seller_fixed':fee//2 if fee is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':N(inv.get('storage_due_with_next_lot')),'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(float(inv['storage_per_day'])*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(float(inv['goods_lose_a_grade_every_hours'])*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':F(rest,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':[{'id':x,'kind':'tool_failure'} for x in errors]},'launch':{'capital_credits':N(inv.get('start')),'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errors,'supply_window':{'round':rest.get('round'),'open':rest.get('open'),'opens_at':rest.get('opens_at'),'closes_at':rest.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':local,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for fn in ['evidence.json','observed.json']:(root/fn).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(errors),'units':len(units),'catalog':len(cat)}