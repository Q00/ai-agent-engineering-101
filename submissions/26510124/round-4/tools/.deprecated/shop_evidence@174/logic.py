import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def I(x): return isinstance(x,int) and not isinstance(x,bool)
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}; r=httpx.get(k.market+p,headers=h,timeout=15); r.raise_for_status(); return r.json()
def find(x,names):
 if isinstance(x,dict):
  for n in names:
   v=x.get(n)
   if I(v) and v>=0:return v
  for v in x.values():
   z=find(v,names)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=find(v,names)
   if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try: raw[n]=get(kit,p,a)
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rpcraw={}; rpc=ch.get('rpc')
 if isinstance(rpc,str):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpcraw=q.json()
  except Exception as e: errors.append('rpc_balance:'+str(e))
 else: errors.append('rpc:missing')
 raw['rpc_balance']=rpcraw
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 credit=ch.get('credit_wei') if I(ch.get('credit_wei')) and ch['credit_wei']>0 else None; bal=None
 h=D(rpcraw).get('result')
 if isinstance(h,str) and h.startswith('0x'):
  try: bal=int(h,16)
  except Exception: errors.append('rpc_balance:invalid')
 cats={}; c=raw.get('catalog'); rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'))
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 d=raw.get('demand'); ss=d if isinstance(d,list) else A(D(d).get('signals')); sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 ns=find(raw.get('restock'),['next_supply_at']);
 if ns is None or ns<=now: ns=None; errors.append('next_supply_at:unverified')
 money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':find(raw,['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei','outgoing_pending_wei'])}
 fees={'seller_bps':find(raw,['market_fee_bps','seller_bps']),'seller_fixed':find(raw,['network_fee_credits','seller_fixed']),'buyer_bps':find(raw,['buyer_bps','customer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_network_fee_credits'])}
 rules={'storage_per_day_bps':find(raw,['storage_per_day_bps','storage_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds','hold_seconds'])}
 due={'storage_due_credits':find(raw,['storage_due_credits','storage_due']),'forum_due_credits':find(raw,['forum_due_credits','forum_due'])}
 launch={'capital_credits':find(raw,['capital_credits','start']),'acquired_units':find(raw,['acquired_units','total_acquired_units']),'spent_credits':find(raw,['spent_credits','total_spent_credits'])}
 for k,v in {**money,**fees,**rules,**due,**launch}.items():
  if v is None: errors.append('unverified:'+k)
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
