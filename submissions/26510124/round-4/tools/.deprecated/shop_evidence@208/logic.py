import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x); return v if v>=0 else None
 except:return None
def find(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x and x[k] is not None:return x[k]
  for v in x.values():
   z=find(v,keys)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=find(v,keys)
   if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {};r=httpx.get(kit.market+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rs=D(raw.get('restock'));rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'))
 except Exception as e:err.append('rpc:'+str(e))
 if bal is None:err.append('balance_wei:unverified')
 def g(*k):return N(find(iv,k)) if find(iv,k) is not None else N(find(ch,k))
 money={'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':g('gas_reserve_wei'),'pending_outgoing_wei':g('pending_outgoing_wei')}
 fees={'seller_bps':g('market_fee_bps','seller_bps'),'seller_fixed':g('network_fee_credits','seller_fixed'),'buyer_bps':g('buyer_bps'),'buyer_fixed':g('buyer_fixed')}
 rules={'storage_per_day_bps':g('storage_per_day_bps'),'goods_hold_seconds':g('goods_hold_seconds')}
 due={'storage_due_credits':g('storage_due_credits'),'forum_due_credits':N(find(raw.get('forum'),('forum_due_credits','due_credits')))}
 launch={'capital_credits':N(find(iv,('start','capital_credits'))),'acquired_units':N(find(iv,('acquired_units','units_acquired'))),'spent_credits':N(find(iv,('spent_credits','total_spent')))}
 for z in (money,fees,rules,due,launch):
  for k,v in z.items():
   if v is None or (k=='goods_hold_seconds' and v<1):err.append('unverified:'+k)
 nxt=None
 for k in ('opens_at','next_supply_at','closes_at'):
  v=N(rs.get(k))
  if v is not None and v>=now:nxt=v;break
 if nxt is None:err.append('next_supply_at:unverified')
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else L(D(dm).get('signals'));wanted={str(x.get('sku')) for x in sig if isinstance(x,dict) and x.get('sku') is not None};units=[]
 for x in L(iv.get('units')):
  if not isinstance(x,dict) or x.get('unit') is None:continue
  if x.get('sku') is not None:wanted.add(str(x['sku']))
  units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 rows=raw.get('catalog');rows=rows if isinstance(rows,list) else L(D(rows).get('items'));cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}