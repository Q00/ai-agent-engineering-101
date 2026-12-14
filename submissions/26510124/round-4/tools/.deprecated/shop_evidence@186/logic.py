import json,time,httpx
from pathlib import Path

def D(x):return x if isinstance(x,dict) else {}
def A(x):return x if isinstance(x,list) else []
def N(x,lo=0):return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def F(x,ks,lo=0):
 if isinstance(x,dict):
  for k in ks:
   v=N(x.get(k),lo)
   if v is not None:return v
  for v in x.values():
   z=F(v,ks,lo)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=F(v,ks,lo)
   if z is not None:return z
 return None
def req(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('prices','/api/supply-prices',0)]:
  try:raw[n]=req(kit,p,a)
  except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw['chain']);iv=D(raw['inventory']);ir=D(iv.get('restock'));rw=D(raw['restock']);rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
 except Exception as e:err.append('rpc:'+str(e))
 raw['rpc_balance']=rpc;root.joinpath('evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 b=None
 try:b=int(D(rpc).get('result'),16)
 except Exception:err.append('balance:unverified')
 money={'credit_wei':N(ch.get('credit_wei'),1),'balance_wei':b,'gas_reserve_wei':F(iv,['gas_reserve_wei']),'pending_outgoing_wei':F(iv,['pending_outgoing_wei'])}
 fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':F(raw,['buyer_bps']),'buyer_fixed':F(raw,['buyer_fixed'])}
 rules={'storage_per_day_bps':F(ir,['storage_per_day_bps']) or F(iv,['storage_per_day_bps']),'goods_hold_seconds':F(ir,['goods_hold_seconds'],1) or F(iv,['goods_hold_seconds'],1)}
 due={'storage_due_credits':F(ir,['storage_due_credits','storage_due']) if ir else F(iv,['storage_due_credits','storage_due']),'forum_due_credits':F(raw,['forum_due_credits','forum_due'])}
 launch={'capital_credits':N(iv.get('start')),'acquired_units':F(ir,['acquired_units']) or F(iv,['acquired_units']),'spent_credits':F(ir,['spent_credits']) or F(iv,['spent_credits'])}
 for z in (money,fees,rules,due,launch):
  for k,v in z.items():
   if v is None:err.append('unverified:'+k)
 ts=[x for x in (rw.get('opens_at'),rw.get('closes_at')) if isinstance(x,int) and x>=now];nxt=min(ts) if ts else None
 if nxt is None:err.append('next_supply_at:unverified')
 c=raw['catalog'];rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'));cats={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in A(iv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 d=raw['demand'];ss=d if isinstance(d,list) else A(D(d).get('signals'));dem=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 try:old=json.loads(root.joinpath('evidence.json').read_text())
 except Exception:old={}
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cats,'units':units,'sales':old.get('sales',[]),'demand_signals':dem,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 for f in ('evidence.json','observed.json'):root.joinpath(f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}