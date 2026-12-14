import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def ls(x): return x if isinstance(x,list) else []
def pos(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,p,a in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(kit.market+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};errors.append('http:'+n)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rs=d(raw.get('restock')); forum=raw.get('forum')
 rpc={}; bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=pos(rpc.get('result'))
 except Exception as e: errors.append('rpc:'+str(e))
 if bal is None: errors.append('balance_wei:unverified')
 ri=d(inv.get('restock')); mi=d(inv.get('money')); fi=d(inv.get('fees')); chfee=d(ch.get('fees'))
 def val(*xs): return pos(first(*xs))
 money={'credit_wei':val(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':val(inv.get('gas_reserve_wei'),mi.get('gas_reserve_wei'),ri.get('gas_reserve_wei')),'pending_outgoing_wei':val(inv.get('pending_outgoing_wei'),mi.get('pending_outgoing_wei'),ri.get('pending_outgoing_wei'))}
 fees={'seller_bps':val(ch.get('market_fee_bps'),ch.get('seller_bps')),'seller_fixed':val(ch.get('network_fee_credits'),ch.get('seller_fixed')),'buyer_bps':val(inv.get('buyer_bps'),fi.get('buyer_bps')),'buyer_fixed':val(inv.get('buyer_fixed'),fi.get('buyer_fixed'))}
 rules={'storage_per_day_bps':val(inv.get('storage_per_day_bps'),ri.get('storage_per_day_bps')),'goods_hold_seconds':val(inv.get('goods_hold_seconds'),ri.get('goods_hold_seconds'))}
 due={'storage_due_credits':val(inv.get('storage_due_credits'),ri.get('storage_due_credits')),'forum_due_credits':val(inv.get('forum_due_credits'),ri.get('forum_due_credits'),forum.get('forum_due_credits') if isinstance(forum,dict) else None)}
 launch={'capital_credits':val(inv.get('start'),inv.get('capital_credits')),'acquired_units':val(inv.get('acquired_units'),ri.get('acquired_units')),'spent_credits':val(inv.get('spent_credits'),ri.get('spent_credits'))}
 for g in (money,fees,rules,due,launch):
  for k,v in g.items():
   if v is None or (k=='goods_hold_seconds' and v<1): errors.append('unverified:'+k)
 candidates=[pos(rs.get('opens_at')),pos(rs.get('next_supply_at')),pos(rs.get('closes_at'))]
 nxt=next((x for x in candidates if x is not None and x>=now),None)
 if nxt is None: errors.append('next_supply_at:unverified')
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else ls(d(dm).get('signals')); wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
 units=[]
 for x in ls(inv.get('units')):
  if not isinstance(x,dict) or x.get('unit') is None: continue
  if x.get('sku') is not None:wanted.add(str(x['sku']))
  units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else ls(d(cat).get('items')); catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted): catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':[x for x in signals if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}