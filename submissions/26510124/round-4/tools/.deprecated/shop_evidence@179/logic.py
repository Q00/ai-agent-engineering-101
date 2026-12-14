import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def find(obj,names,lo=0):
 if isinstance(obj,dict):
  for n in names:
   v=N(obj.get(n),lo)
   if v is not None:return v
  for v in obj.values():
   z=find(v,names,lo)
   if z is not None:return z
 elif isinstance(obj,list):
  for v in obj:
   z=find(v,names,lo)
   if z is not None:return z
 return None
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:raw[n]=get(kit,p,a)
  except Exception as e:raw[n]={'error':str(e)};err.append(n+':'+str(e))
 ch=D(raw['chain']);inv=D(raw['inventory']);rpc={};url=ch.get('rpc')
 if isinstance(url,str):
  try:
   q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
  except Exception as e:err.append('rpc_balance:'+str(e))
 else:err.append('rpc:missing')
 raw['rpc_balance']=rpc;(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 cw=find(ch,['credit_wei'],1);bal=None;h=D(rpc).get('result')
 if isinstance(h,str) and h.startswith('0x'):
  try:bal=int(h,16)
  except Exception:err.append('rpc_balance:invalid')
 if bal is None and cw and find(inv,['balance']) is not None:bal=find(inv,['balance'])*cw
 if bal is None:err.append('rpc_balance:unverified')
 c=raw['catalog'];rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'));cats={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':find(x,['storage_cost']),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 try:old=json.loads((root/'evidence.json').read_text())
 except Exception:old={}
 d=raw['demand'];ss=d if isinstance(d,list) else A(D(d).get('signals'));sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 schedule=[find(raw['restock'],['next_supply_at']),find(raw['inventory'],['next_supply_at'])]
 ns=next((x for x in schedule if x is not None and x>=now),None)
 if ns is None:err.append('next_supply_at:unverified')
 money={'credit_wei':cw,'balance_wei':bal,'gas_reserve_wei':find(inv,['gas_reserve_wei']),'pending_outgoing_wei':find(inv,['pending_outgoing_wei'])}
 fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':find(ch,['network_fee_credits']),'buyer_bps':find(ch,['buyer_bps']),'buyer_fixed':find(ch,['buyer_fixed'])}
 rules={'storage_per_day_bps':find(inv,['storage_per_day_bps']),'goods_hold_seconds':find(inv,['goods_hold_seconds'],1)}
 due={'storage_due_credits':find(inv,['storage_due_credits']),'forum_due_credits':find(raw['forum'],['forum_due_credits'])}
 launch={'capital_credits':find(inv,['start']),'acquired_units':find(inv,['acquired_units']),'spent_credits':find(inv,['spent_credits'])}
 for k,v in {**money,**fees,**rules,**due,**launch}.items():
  if v is None:err.append('unverified:'+k)
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
