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
 t=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,s in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if s else {};q=httpx.get(kit.market+p,headers=h,timeout=15);q.raise_for_status();raw[n]=q.json()
  except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n+':'+str(e))
 ch=D(raw['chain']);iv=D(raw['inventory']);rw=D(raw['restock']);rpc={};bal=None;gas=None;gas_price=None
 try:
  u=ch['rpc'];q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'));q=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);q.raise_for_status();gas_price=N(q.json().get('result'));gas=gas_price*300000 if gas_price is not None else None
  if bal is None or gas is None:err.append('chain_reconciliation:invalid_rpc_result')
 except Exception as e:err.append('chain_reconciliation:'+str(e))
 files={}
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=R(root/fn)
  if v is not None:files[fn]=v
 # Missing local files cannot prove complete historical reconciliation.
 unresolved=[{'id':'reconciliation','kind':'tool_failure'}]
 cat={};catalog_raw=raw.get('catalog');items=A(catalog_raw,['items','catalog','results'])
 if not isinstance(catalog_raw,list) and not any(isinstance(D(catalog_raw).get(k),list) for k in ['items','catalog','results']):err.append('catalog:invalid_shape')
 for x in items:
  if isinstance(x,dict) and x.get('sku') is not None:
   sku=str(x['sku']);cat[sku]={'kind':x.get('kind'),'name':x.get('name'),'list_price':N(x.get('list_price'))}
 units=[]
 for x in A(raw.get('inventory'),['units','items']):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':t,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 fee=F(ch,['network_fee_credits','networkFeeCredits']);sp=iv.get('storage_per_day');hold=iv.get('goods_lose_a_grade_every_hours');opens=F(rw,['opens_at','opensAt']);closes=F(rw,['closes_at','closesAt']);next_supply=opens
 if rw.get('open') is True and opens is not None and closes is not None and opens<=t<closes:next_supply=t
 e={'round':4,'observed_at':t,'source':kit.market,'money':{'credit_wei':F(ch,['credit_wei','creditWei']),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':None},'fees':{'seller_bps':F(ch,['market_fee_bps','marketFeeBps']),'seller_fixed':fee//2 if fee is not None and fee%2==0 else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':N(iv.get('storage_due_with_next_lot')),'forum_due_credits':None,'rules':{'storage_per_day_bps':int(float(sp)*10000) if isinstance(sp,(int,float)) and not isinstance(sp,bool) else None,'goods_hold_seconds':int(float(hold)*3600) if isinstance(hold,(int,float)) and not isinstance(hold,bool) else None},'next_supply_at':next_supply,'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':t,'unresolved':unresolved},'launch':{'capital_credits':N(iv.get('start')),'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':err,'supply_window':{'round':rw.get('round'),'open':rw.get('open'),'opens_at':opens,'closes_at':closes}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'raw':raw,'rpc_balance':rpc,'gas_reserve_inputs':{'gas_price_wei':gas_price,'gas_limit':300000},'reconciliation':{'files':files,'complete':False}},ensure_ascii=False,separators=(',',':')))
 for f in ['evidence.json','observed.json']:(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok' if not err else 'incomplete','observed_at':t,'errors':err,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}