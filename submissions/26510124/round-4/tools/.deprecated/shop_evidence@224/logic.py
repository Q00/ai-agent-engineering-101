import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def find(x,ks):
 if isinstance(x,dict):
  for k in ks:
   v=I(x.get(k))
   if v is not None:return v
  for v in x.values():
   z=find(v,ks)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=find(v,ks)
   if z is not None:return z
 return None
def run(a,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));st=D(iv.get('start'));bal=D(iv.get('balance'));ir=D(iv.get('restock'));rw=D(raw.get('restock'));fo=D(raw.get('forum'));rpc={};bw=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bw=I(D(rpc).get('result'))
 except Exception as e:err.append('rpc:'+str(e))
 if bw is None:err.append('balance_wei:unverified')
 def g(keys,*os):
  for o in os:
   v=find(o,keys)
   if v is not None:return v
  return None
 v={k:g(keys,iv,bal,st,ir) for k,keys in {'gas_reserve_wei':['gas_reserve_wei','gas_reserve'],'pending_outgoing_wei':['pending_outgoing_wei','pending_outgoing'],'buyer_bps':['buyer_bps'],'buyer_fixed':['buyer_fixed'],'storage_per_day_bps':['storage_per_day_bps','storage_bps'],'goods_hold_seconds':['goods_hold_seconds','hold_seconds'],'storage_due_credits':['storage_due_credits','storage_due','storage_charges'],'capital_credits':['capital_credits','initial_capital'],'acquired_units':['acquired_units','confirmed_units','lifetime_acquired'],'spent_credits':['spent_credits','confirmed_spent','lifetime_spent']}.items()};v['forum_due_credits']=g(['forum_due_credits','due_credits','forum_due'],fo)
 for k,x in v.items():
  if x is None or k=='goods_hold_seconds' and x<1:err.append('unverified:'+k)
 nxt=g(['next_supply_at','opens_at','open_at'],rw,ir)
 if nxt is None:err.append('next_supply_at:unverified')
 units=[]
 for x in iv.get('units',[]):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 cd=raw.get('catalog');rows=cd if isinstance(cd,list) else D(cd).get('items',[]);cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':I(ch.get('credit_wei')),'balance_wei':bw,'gas_reserve_wei':v['gas_reserve_wei'],'pending_outgoing_wei':v['pending_outgoing_wei']},'fees':{'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':v['buyer_bps'],'buyer_fixed':v['buyer_fixed']},'storage_due_credits':v['storage_due_credits'],'forum_due_credits':v['forum_due_credits'],'rules':{'storage_per_day_bps':v['storage_per_day_bps'],'goods_hold_seconds':v['goods_hold_seconds']},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':{'capital_credits':v['capital_credits'],'acquired_units':v['acquired_units'],'spent_credits':v['spent_credits']},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}