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
 if isinstance(x,list):return x
 x=D(x)
 for k in ks:
  if isinstance(x.get(k),list):return x[k]
 return []
def R(p):
 try:return json.loads(Path(p).read_text())
 except:return None

def run(args,kit):
 t=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,s in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if s else {};q=httpx.get(kit.market+p,headers=h,timeout=15);q.raise_for_status();raw[n]=q.json()
  except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw['chain']);iv=D(raw['inventory']);rw=D(raw['restock']);rpc={};bal=None;gas=None
 try:
  u=ch['rpc'];q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'));q=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);q.raise_for_status();gas=N(q.json().get('result'));gas=gas*300000 if gas is not None else None
 except Exception as e:err.append('chain_reconciliation:'+str(e))
 files={};paid=0;acq=0;pending=0
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=R(root/fn)
  if v is not None:files[fn]=v
 complete=not err and bal is not None and F(ch,['credit_wei','creditWei']) is not None and not files
 unresolved=[] if complete else [{'id':'reconciliation','kind':'tool_failure'}]
 if complete: launch={'capital_credits':N(iv.get('start')),'acquired_units':0,'spent_credits':0}; forum=0
 else: launch={'capital_credits':N(iv.get('start')),'acquired_units':None,'spent_credits':None};forum=None
 cat=[]
 for x in A(raw['catalog'],['items','catalog','results'])[:96]:
  if isinstance(x,dict) and x.get('sku') is not None:cat.append({'sku':str(x['sku']),'kind':x.get('kind'),'name':x.get('name'),'list_price':N(x.get('list_price'))})
 units=[]
 for x in A(raw['inventory'],['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':t,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')) or 0,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 fee=F(ch,['network_fee_credits','networkFeeCredits']);sp=iv.get('storage_per_day');hold=iv.get('goods_lose_a_grade_every_hours')
 e={'round':4,'observed_at':t,'source':kit.market,'money':{'credit_wei':F(ch,['credit_wei','creditWei']),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':F(ch,['market_fee_bps','marketFeeBps']),'seller_fixed':fee//2 if fee is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':N(iv.get('storage_due_with_next_lot')),'forum_due_credits':forum,'rules':{'storage_per_day_bps':int(float(sp)*10000) if isinstance(sp,(int,float)) else None,'goods_hold_seconds':int(float(hold)*3600) if isinstance(hold,(int,float)) else None},'next_supply_at':F(rw,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':t,'unresolved':unresolved},'launch':launch,'operations_metrics':{},'errors':err,'supply_window':{'round':rw.get('round'),'open':rw.get('open'),'opens_at':rw.get('opens_at'),'closes_at':rw.get('closes_at')}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for f in ['evidence.json','observed.json']:(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':t,'errors':err,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}