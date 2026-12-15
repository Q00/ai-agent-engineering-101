import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def find(o,keys):
 if isinstance(o,dict):
  for k in keys:
   v=N(o.get(k))
   if v is not None:return v
  for v in o.values():
   z=find(v,keys)
   if z is not None:return z
 elif isinstance(o,list):
  for v in o:
   z=find(v,keys)
   if z is not None:return z
 return None
def run(a,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw.get('chain')); iv=D(raw.get('inventory')); fo=D(raw.get('forum')); rs=D(raw.get('restock')); rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(D(rpc).get('result'))
 except Exception as e: errs.append('rpc:'+str(e))
 if bal is None: errs.append('balance_wei:unverified')
 vals={k:find(iv,[k]) for k in ['gas_reserve_wei','pending_outgoing_wei','buyer_bps','buyer_fixed','storage_per_day_bps','goods_hold_seconds','storage_due_credits','forum_due_credits','capital_credits','acquired_units','spent_credits']}
 if vals['forum_due_credits'] is None: vals['forum_due_credits']=find(fo,['forum_due_credits','due_credits'])
 for k,v in vals.items():
  if v is None or (k=='goods_hold_seconds' and v<1): errs.append('unverified:'+k)
 nxt=find(rs,['next_supply_at','opens_at'])
 if nxt is None: errs.append('next_supply_at:unverified')
 units=[]
 for x in iv.get('units',[]):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else D(rows).get('items',[]); cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':vals['gas_reserve_wei'],'pending_outgoing_wei':vals['pending_outgoing_wei']},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':vals['buyer_bps'],'buyer_fixed':vals['buyer_fixed']},'storage_due_credits':vals['storage_due_credits'],'forum_due_credits':vals['forum_due_credits'],'rules':{'storage_per_day_bps':vals['storage_per_day_bps'],'goods_hold_seconds':vals['goods_hold_seconds']},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':vals['capital_credits'],'acquired_units':vals['acquired_units'],'spent_credits':vals['spent_credits']},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}