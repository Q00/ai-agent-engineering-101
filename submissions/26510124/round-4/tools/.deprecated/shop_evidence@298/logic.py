import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def P(o,ks):
 o=D(o)
 for k in ks:
  v=I(o.get(k))
  if v is not None:return v
 return None
def L(x,ks):
 if isinstance(x,list): return x
 x=D(x)
 for k in ks:
  if isinstance(x.get(k),list): return x[k]
 return []
def load(p):
 try:return json.loads(Path(p).read_text())
 except:return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)}; errors.append('http:'+name)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); win=D(raw.get('restock')); balance=None; gas=None; rpc={}
 try:
  u=ch.get('rpc'); r=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); r.raise_for_status(); rpc=r.json(); balance=I(rpc.get('result'))
  g=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15); g.raise_for_status(); gp=I(g.json().get('result')); gas=gp*300000 if gp is not None else None
 except Exception as e: errors.append('chain_reconciliation:'+str(e))
 files={}; unresolved=[]
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=load(root/fn)
  if v is not None: files[fn]=v
 complete=(balance is not None and P(ch,['credit_wei','creditWei']) is not None and not files and not errors)
 if files: unresolved.append({'id':'local-history','kind':'tool_failure'})
 if not complete and not files: unresolved.append({'id':'reconciliation-incomplete','kind':'tool_failure'})
 units=[]
 for x in L(inv,['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert')); units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')) or 0,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 cat=[]
 for x in L(raw.get('catalog'),['items','catalog','results']):
  if isinstance(x,dict) and x.get('sku') is not None: cat.append({'sku':str(x['sku']),'kind':x.get('kind'),'name':x.get('name'),'list_price':I(x.get('list_price'))})
  if len(cat)>=96: break
 fee=P(ch,['network_fee_credits','networkFeeCredits'])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':P(ch,['credit_wei','creditWei']),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':P(ch,['market_fee_bps','marketFeeBps']),'seller_fixed':fee//2 if fee is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':I(inv.get('storage_due_with_next_lot')),'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(float(inv['storage_per_day'])*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(float(inv['goods_lose_a_grade_every_hours'])*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':P(win,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':I(inv.get('start')),'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errors,'supply_window':{'round':win.get('round'),'open':win.get('open'),'opens_at':win.get('opens_at'),'closes_at':win.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for fn in ['evidence.json','observed.json']:(root/fn).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}