import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def n(x,positive=False):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if (v>=1 if positive else v>=0) else None
 except: return None
def at(o,path):
 for k in path:
  if not isinstance(o,dict): return None
  o=o.get(k)
 return o

def run(args,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rs=d(raw.get('restock')); rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=n(d(rpc).get('result'))
 except Exception as e: errs.append('rpc:'+str(e))
 if bal is None: errs.append('balance_wei:unverified')
 # Explicit card fields only, including inventory balance/start and documented restock object.
 def first(*vals):
  for v in vals:
   z=n(v)
   if z is not None:return z
  return None
 account=d(inv.get('account')); ri=d(inv.get('restock'))
 gas=first(inv.get('gas_reserve_wei'),account.get('gas_reserve_wei')); pending=first(inv.get('pending_outgoing_wei'),account.get('pending_outgoing_wei'))
 bb=first(inv.get('buyer_bps'),account.get('buyer_bps')); bf=first(inv.get('buyer_fixed'),account.get('buyer_fixed'))
 storage=first(inv.get('storage_due_credits'),ri.get('storage_due_credits')); forum=first(d(raw.get('forum')).get('due_credits'))
 sb=first(inv.get('storage_per_day_bps'),ri.get('storage_per_day_bps')); hold=first(inv.get('goods_hold_seconds'),ri.get('goods_hold_seconds'))
 capital=first(inv.get('capital_credits'),inv.get('start')); acquired=first(inv.get('acquired_units'),ri.get('acquired_units')); spent=first(inv.get('spent_credits'),ri.get('spent_credits'))
 for k,v in [('gas_reserve_wei',gas),('pending_outgoing_wei',pending),('buyer_bps',bb),('buyer_fixed',bf),('storage_per_day_bps',sb),('goods_hold_seconds',hold),('capital_credits',capital),('acquired_units',acquired),('spent_credits',spent),('storage_due_credits',storage),('forum_due_credits',forum)]:
  if v is None: errs.append('unverified:'+k)
 nxt=first(rs.get('opens_at'))
 if nxt is None: errs.append('next_supply_at:unverified')
 units=[]
 for u in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if not isinstance(u,dict) or u.get('unit') is None: continue
  c=d(u.get('cert')); units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':u.get('cost'),'storage_cost':u.get('storage_cost'),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog') if isinstance(raw.get('catalog'),list) else d(raw.get('catalog')).get('items',[]); cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else d(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':n(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':n(ch.get('market_fee_bps')),'seller_fixed':n(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sb,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf-8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
