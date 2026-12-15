import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except Exception: return None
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
 except Exception:return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
 raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,private in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':str(e)}; errors.append('http:'+name)
 c=O(raw.get('chain')); inv=O(raw.get('inventory')); rs=O(raw.get('restock'))
 rpc={}; bal=None; gasreserve=None
 try:
  u=c.get('rpc'); q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); bal=I(rpc.get('result'))
  g=httpx.post(u,json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15); g.raise_for_status(); gp=I(g.json().get('result')); gasreserve=gp*300000 if gp is not None else None
 except Exception: errors.append('chain_reconciliation:unverified')
 files=[]
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  v=load(root/fn)
  if v is not None: files.append(fn)
 complete=(len(files)==0 and bal is not None and F(c,['credit_wei','creditWei']) is not None)
 if files: errors.append('local_history_requires_reconciliation')
 if not complete: errors.append('reconciliation_incomplete')
 units=[]
 for x in L(inv,['units','items'])[:60]:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=O(x.get('cert')); units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 cat={str(x['sku']):x for x in L(raw.get('catalog'),['items','catalog','results'])[:96] if isinstance(x,dict) and x.get('sku') is not None}
 unresolved=[{'id':e,'kind':'tool_failure'} for e in errors]
 credit=F(c,['credit_wei','creditWei']); marketfee=F(c,['market_fee_bps','marketFeeBps']); netfee=F(c,['network_fee_credits','networkFeeCredits'])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gasreserve,'pending_outgoing_wei':None},'fees':{'seller_bps':marketfee,'seller_fixed':netfee//2 if netfee is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':F(inv,['storage_due_with_next_lot','storageDueWithNextLot']),'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(float(inv['storage_per_day'])*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(float(inv['goods_lose_a_grade_every_hours'])*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':F(rs,['opens_at','opensAt']),'catalog':cat,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':I(inv.get('start')) if complete else None,'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errors,'supply_window':{'round':rs.get('round'),'open':rs.get('open'),'opens_at':rs.get('opens_at'),'closes_at':rs.get('closes_at')}}
 rawdoc={'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete,'basis':'no local intent files and verified chain balance/credit only' if complete else 'incomplete; counters remain unknown'}}
 (root/'evidence_raw.json').write_text(json.dumps(rawdoc,ensure_ascii=False,separators=(',',':')))
 for n in ['evidence.json','observed.json']:(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(cat)}