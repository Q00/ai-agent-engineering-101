import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def find(objs,names):
 for o in objs:
  for d in walk(o):
   for n in names:
    if n in d:
     v=d[n]
     if isinstance(v,dict):
      for q in ('credits','amount','value','wei','count'):
       z=N(v.get(q))
       if z is not None:return z
     else:
      z=N(v)
      if z is not None:return z
 return None
def catalog_items(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','goods','data'):
   if k in x:
    y=catalog_items(x[k])
    if y:return y
  return [x] if x.get('sku') is not None else []
 return []
def run(a,k):
 t=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};bad=[]
 for key,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();raw[key]=r.json()
  except Exception as e: raw[key]={'error':str(e)};bad.append('http:'+key)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rpc={};balance=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance=N(rpc.get('result'))
 except Exception: bad.append('balance_wei:unverified')
 def req(label,objs,names):
  v=find(objs,names)
  if v is None: bad.append('unverified:'+label)
  return v
 gas=req('gas_reserve_wei',[iv],['gas_reserve_wei','gas_reserve']);pending=req('pending_outgoing_wei',[iv],['pending_outgoing_wei','pending_outgoing']);bb=req('buyer_bps',[iv],['buyer_bps']);bf=req('buyer_fixed',[iv],['buyer_fixed']);sp=req('storage_per_day_bps',[iv,raw.get('restock')],['storage_per_day_bps','storage_bps']);hold=req('goods_hold_seconds',[iv,raw.get('restock')],['goods_hold_seconds','hold_seconds']);storage=req('storage_due_credits',[iv],['storage_due_credits','storage_due']);forum_due=req('forum_due_credits',[iv,raw.get('forum')],['forum_due_credits','forum_due']);capital=req('capital_credits',[iv],['capital_credits','initial_capital']);acq=req('acquired_units',[iv],['acquired_units','lifetime_acquired_units']);spent=req('spent_credits',[iv],['spent_credits','lifetime_spent_credits'])
 nxt=find([raw.get('restock')],['next_supply_at','opens_at'])
 if nxt is None or nxt<=t: bad.append('next_supply_at:stale_or_unverified')
 cat={}
 for x in catalog_items(raw.get('catalog'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 dm=raw.get('demand');signals=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':t,'source':k.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':t,'unresolved':sorted(set(bad))},'launch':{'capital_credits':capital,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':k.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for z in ('evidence.json','observed.json'):(root/z).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
