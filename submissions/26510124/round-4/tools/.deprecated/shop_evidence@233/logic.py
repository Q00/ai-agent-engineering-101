import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def n(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def first(*xs):
 for x in xs:
  v=n(x)
  if v is not None:return v
 return None
def run(a,k):
 t=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={};err=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for key,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();raw[key]=r.json()
  except Exception as e: raw[key]={'error':str(e)};err.append('http:'+key)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); start=d(inv.get('start')); rest=d(inv.get('restock')); fees=d(inv.get('fees')); rules=d(inv.get('rules')); charges=d(inv.get('charges'))
 rpc={}; bal=None
 try:
  r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();bal=n(rpc.get('result'))
 except Exception as e: err.append('balance_wei:unverified')
 def f(label,*vals):
  v=first(*vals)
  if v is None: err.append('unverified:'+label)
  return v
 gas=f('gas_reserve_wei',inv.get('gas_reserve_wei'),d(inv.get('account')).get('gas_reserve_wei'))
 pending=f('pending_outgoing_wei',inv.get('pending_outgoing_wei'),d(inv.get('account')).get('pending_outgoing_wei'))
 bb=f('buyer_bps',inv.get('buyer_bps'),fees.get('buyer_bps'))
 bf=f('buyer_fixed',inv.get('buyer_fixed'),fees.get('buyer_fixed'))
 sp=f('storage_per_day_bps',inv.get('storage_per_day_bps'),rest.get('storage_per_day_bps'),rules.get('storage_per_day_bps'))
 hold=f('goods_hold_seconds',inv.get('goods_hold_seconds'),rest.get('goods_hold_seconds'),rules.get('goods_hold_seconds'))
 sd=f('storage_due_credits',inv.get('storage_due_credits'),charges.get('storage_due_credits'))
 fd=f('forum_due_credits',inv.get('forum_due_credits'),charges.get('forum_due_credits'),d(raw.get('forum')).get('due_credits'))
 cap=f('capital_credits',inv.get('capital_credits'),start.get('capital_credits'))
 acq=f('acquired_units',inv.get('acquired_units'),start.get('acquired_units'),rest.get('acquired_units'))
 spent=f('spent_credits',inv.get('spent_credits'),start.get('spent_credits'),rest.get('spent_credits'))
 nxt=first(d(raw.get('restock')).get('opens_at'),rest.get('opens_at'))
 if nxt is None or nxt<=t: err.append('next_supply_at:stale_or_unverified')
 units=[]
 for u in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=d(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':n(u.get('cost')),'storage_cost':n(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else d(rows).get('items',[]);cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else d(dm).get('signals',[])
 e={'round':4,'observed_at':t,'source':k.market,'money':{'credit_wei':n(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':n(ch.get('market_fee_bps')),'seller_fixed':n(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':t,'unresolved':sorted(set(err))},'launch':{'capital_credits':cap,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':k.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for z in ('evidence.json','observed.json'):(root/z).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
