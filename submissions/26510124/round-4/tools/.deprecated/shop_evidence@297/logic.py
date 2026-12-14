import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def n(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def pick(o,ks):
 o=d(o)
 for k in ks:
  v=n(o.get(k))
  if v is not None:return v
 return None
def arr(x,ks):
 if isinstance(x,list): return x
 x=d(x)
 for k in ks:
  if isinstance(x.get(k),list): return x[k]
 return []
def load(p):
 try:return json.loads(Path(p).read_text())
 except:return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)}; errors.append('http:'+name)
 chain=d(raw.get('chain')); inv=d(raw.get('inventory')); rest=d(raw.get('restock'))
 balance=None; gas=None; rpc={}
 try:
  url=chain.get('rpc'); r=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); r.raise_for_status(); rpc=r.json(); balance=n(rpc.get('result'))
  g=httpx.post(url,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15); g.raise_for_status(); gp=n(g.json().get('result')); gas=gp*300000 if gp is not None else None
 except Exception as e: errors.append('chain_reconciliation:'+str(e))
 files={}; unresolved=[]
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=load(root/fn)
  if v is not None: files[fn]=v
 if files: unresolved.append({'id':'local-history','kind':'tool_failure'})
 complete=(balance is not None and pick(chain,['credit_wei','creditWei']) is not None and not files and not errors)
 if not complete and not unresolved: unresolved.append({'id':'reconciliation-incomplete','kind':'tool_failure'})
 units=[]
 for x in arr(inv,['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=d(x.get('cert')); units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':n(x.get('cost')),'storage_cost':n(x.get('storage_cost')) or 0,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 cat={str(x['sku']):x for x in arr(raw.get('catalog'),['items','catalog','results']) if isinstance(x,dict) and x.get('sku') is not None}
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':pick(chain,['credit_wei','creditWei']),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':pick(chain,['market_fee_bps','marketFeeBps']),'seller_fixed':(pick(chain,['network_fee_credits','networkFeeCredits']) or 0)//2 if pick(chain,['network_fee_credits','networkFeeCredits']) is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':n(inv.get('storage_due_with_next_lot')),'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(float(inv['storage_per_day'])*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(float(inv['goods_lose_a_grade_every_hours'])*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':pick(rest,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':n(inv.get('start')),'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errors,'supply_window':{'round':rest.get('round'),'open':rest.get('open'),'opens_at':rest.get('opens_at'),'closes_at':rest.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for fn in ['evidence.json','observed.json']:(root/fn).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}