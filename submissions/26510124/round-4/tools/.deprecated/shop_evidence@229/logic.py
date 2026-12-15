import json,time,httpx
from pathlib import Path

def D(x):
 return x if isinstance(x,dict) else {}
def N(x,positive=False):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  if positive:
   return v if v>0 else None
  return v if v>=0 else None
 except:
  return None
def run(a,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':str(e)};err.append('http:'+name)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rs=D(raw.get('restock'));rpc={};bw=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bw=N(D(rpc).get('result'))
 except Exception as e: err.append('rpc:'+str(e))
 if bw is None: err.append('balance_wei:unverified')
 ac=D(iv.get('account'));st=D(iv.get('start'));rt=D(iv.get('restock'))
 def pick(*xs):
  for x in xs:
   v=N(x)
   if v is not None:return v
  return None
 vals={
 'gas_reserve_wei':pick(iv.get('gas_reserve_wei'),ac.get('gas_reserve_wei')),
 'pending_outgoing_wei':pick(iv.get('pending_outgoing_wei'),ac.get('pending_outgoing_wei')),
 'buyer_bps':pick(iv.get('buyer_bps'),ac.get('buyer_bps')),
 'buyer_fixed':pick(iv.get('buyer_fixed'),ac.get('buyer_fixed')),
 'storage_per_day_bps':pick(iv.get('storage_per_day_bps'),rt.get('storage_per_day_bps')),
 'goods_hold_seconds':pick(iv.get('goods_hold_seconds'),rt.get('goods_hold_seconds')),
 'storage_due_credits':pick(iv.get('storage_due_credits'),rt.get('storage_due_credits')),
 'capital_credits':pick(iv.get('capital_credits'),iv.get('balance'),st.get('capital_credits')),
 'acquired_units':pick(iv.get('acquired_units'),rt.get('acquired_units')),
 'spent_credits':pick(iv.get('spent_credits'),rt.get('spent_credits'))}
 for k,v in vals.items():
  if v is None:err.append('unverified:'+k)
 forum=N(D(raw.get('forum')).get('due_credits'))
 if forum is None:err.append('unverified:forum_due_credits')
 nxt=pick(rs.get('opens_at'))
 if nxt is None:err.append('next_supply_at:unverified')
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':u.get('cost'),'storage_cost':u.get('storage_cost'),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog') if isinstance(raw.get('catalog'),list) else D(raw.get('catalog')).get('items',[]);cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bw,'gas_reserve_wei':vals['gas_reserve_wei'],'pending_outgoing_wei':vals['pending_outgoing_wei']},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':vals['buyer_bps'],'buyer_fixed':vals['buyer_fixed']},'storage_due_credits':vals['storage_due_credits'],'forum_due_credits':forum,'rules':{'storage_per_day_bps':vals['storage_per_day_bps'],'goods_hold_seconds':vals['goods_hold_seconds']},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':{'capital_credits':vals['capital_credits'],'acquired_units':vals['acquired_units'],'spent_credits':vals['spent_credits']},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
