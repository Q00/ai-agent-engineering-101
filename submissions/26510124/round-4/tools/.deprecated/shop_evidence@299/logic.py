import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def integer(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def first(o,ks):
 o=d(o)
 for k in ks:
  v=integer(o.get(k))
  if v is not None:return v
 return None
def arr(x,ks):
 if isinstance(x,list): return x
 x=d(x)
 for k in ks:
  if isinstance(x.get(k),list):return x[k]
 return []
def read(p):
 try:return json.loads(Path(p).read_text())
 except:return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for n,p,secure in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if secure else {}
   r=httpx.get(kit.market+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append('http:'+n)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); win=d(raw.get('restock')); rpc={}; bal=None; gas=None
 try:
  u=ch.get('rpc'); q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); bal=integer(rpc.get('result'))
  q=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15); q.raise_for_status(); gp=integer(q.json().get('result')); gas=gp*300000 if gp is not None else None
 except Exception as e: errors.append('chain_reconciliation:'+str(e))
 local={}; unresolved=[]
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=read(root/fn)
  if v is not None: local[fn]=v
 complete=(bal is not None and first(ch,['credit_wei','creditWei']) is not None and not local and not errors)
 if local or not complete: unresolved.append({'id':'reconciliation','kind':'tool_failure'})
 catalog=[]
 for x in arr(raw.get('catalog'),['items','catalog','results']):
  if isinstance(x,dict) and x.get('sku') is not None:
   catalog.append({'sku':str(x['sku']),'kind':x.get('kind'),'name':x.get('name'),'list_price':integer(x.get('list_price'))})
  if len(catalog)>=96: break
 units=[]
 for x in arr(raw.get('inventory'),['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=d(x.get('cert')); units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':integer(x.get('storage_cost')) or 0,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 fee=first(ch,['network_fee_credits','networkFeeCredits']); sp=inv.get('storage_per_day'); hold=inv.get('goods_lose_a_grade_every_hours')
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':first(ch,['credit_wei','creditWei']),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':first(ch,['market_fee_bps','marketFeeBps']),'seller_fixed':fee//2 if fee is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':integer(inv.get('storage_due_with_next_lot')),'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(float(sp)*10000) if isinstance(sp,(int,float)) else None,'goods_hold_seconds':int(float(hold)*3600) if isinstance(hold,(int,float)) else None},'next_supply_at':first(win,['opens_at','opensAt']),'catalog':catalog,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':integer(inv.get('start')),'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errors,'supply_window':{'round':win.get('round'),'open':win.get('open'),'opens_at':win.get('opens_at'),'closes_at':win.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':local,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for f in ['evidence.json','observed.json']:(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(catalog)}