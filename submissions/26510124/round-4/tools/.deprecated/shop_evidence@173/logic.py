import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def I(x): return isinstance(x,int) and not isinstance(x,bool)
def get(k,path,auth=False):
 h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
 r=httpx.get(k.market+path,headers=h,timeout=15); r.raise_for_status(); return r.json()
def nonneg(d,names):
 d=D(d)
 for n in names:
  v=d.get(n)
  if I(v) and v>=0:return v
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
 raw={}; errors=[]
 for n,p,a in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]:
  try: raw[n]=get(kit,p,a)
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 chain=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock'))
 rpcraw={}; rpc=chain.get('rpc')
 if isinstance(rpc,str):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpcraw=q.json()
  except Exception as e: rpcraw={'error':str(e)}; errors.append('rpc_balance:'+str(e))
 else: errors.append('rpc:missing')
 raw['rpc_balance']=rpcraw
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 credit=chain.get('credit_wei') if I(chain.get('credit_wei')) and chain['credit_wei']>0 else None
 balance=None; h=D(rpcraw).get('result')
 if isinstance(h,str) and h.startswith('0x'):
  try: balance=int(h,16)
  except Exception: errors.append('rpc_balance:invalid')
 cats={}; c=raw.get('catalog'); rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'))
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 d=raw.get('demand'); ss=d if isinstance(d,list) else A(D(d).get('signals')); signals=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 ns=rest.get('next_supply_at')
 if not I(ns): ns=rest.get('opens_at') if I(rest.get('opens_at')) else None
 if ns is None or ns<=now: errors.append('next_supply_at:unverified'); ns=None
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':nonneg(inv,['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':nonneg(inv,['pending_outgoing_wei','outgoing_pending_wei'])}
 fees={'seller_bps':nonneg(chain,['market_fee_bps','seller_bps']),'seller_fixed':nonneg(chain,['network_fee_credits','seller_fixed']),'buyer_bps':nonneg(chain,['buyer_bps','customer_fee_bps']),'buyer_fixed':nonneg(chain,['buyer_fixed','buyer_network_fee_credits'])}
 rules={'storage_per_day_bps':nonneg(inv,['storage_per_day_bps','storage_bps']),'goods_hold_seconds':(inv.get('goods_hold_seconds') if I(inv.get('goods_hold_seconds')) and inv['goods_hold_seconds']>=1 else None)}
 due={'storage_due_credits':nonneg(inv,['storage_due_credits','storage_due']),'forum_due_credits':nonneg(raw.get('forum'),['forum_due_credits','forum_due'])}
 launch={'capital_credits':inv.get('start') if I(inv.get('start')) and inv['start']>=0 else None,'acquired_units':nonneg(inv,['acquired_units','total_acquired_units']),'spent_credits':nonneg(inv,['spent_credits','total_spent_credits'])}
 for k,v in {**money,**fees,**rules,**due,**launch}.items():
  if v is None: errors.append('unverified:'+k)
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
 for f in ('evidence.json','observed.json'): (root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
