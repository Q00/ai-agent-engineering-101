import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def I(x): return isinstance(x,int) and not isinstance(x,bool)
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15); r.raise_for_status(); return r.json()
def val(*ds):
 for d,names in ds:
  d=D(d)
  for n in names:
   x=d.get(n)
   if I(x) and x>=0:return x
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try: raw[n]=get(kit,p,a)
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); rpcraw={}; rpc=ch.get('rpc')
 if isinstance(rpc,str):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpcraw=q.json()
  except Exception as e: errors.append('rpc_balance:'+str(e))
 else: errors.append('rpc:missing')
 raw['rpc_balance']=rpcraw
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 credit=ch.get('credit_wei') if I(ch.get('credit_wei')) and ch['credit_wei']>0 else None; bal=None; rh=D(rpcraw).get('result')
 if isinstance(rh,str) and rh.startswith('0x'):
  try: bal=int(rh,16)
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
 ns=rest.get('next_supply_at') if I(rest.get('next_supply_at')) else None
 if ns is None: errors.append('next_supply_at:unverified')
 money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':val((inv,['gas_reserve_wei','reserved_gas_wei']),(D(inv.get('money')),['gas_reserve_wei'])), 'pending_outgoing_wei':val((inv,['pending_outgoing_wei','outgoing_pending_wei']),(D(inv.get('money')),['pending_outgoing_wei']))}
 fees={'seller_bps':val((ch,['market_fee_bps','seller_bps'])), 'seller_fixed':val((ch,['network_fee_credits','seller_fixed'])), 'buyer_bps':val((ch,['buyer_bps','customer_fee_bps']),(D(ch.get('fees')),['buyer_bps'])), 'buyer_fixed':val((ch,['buyer_fixed','buyer_network_fee_credits']),(D(ch.get('fees')),['buyer_fixed']))}
 rules={'storage_per_day_bps':val((inv,['storage_per_day_bps','storage_bps']),(D(inv.get('rules')),['storage_per_day_bps'])), 'goods_hold_seconds':val((inv,['goods_hold_seconds','hold_seconds']),(D(inv.get('rules')),['goods_hold_seconds']))}
 due={'storage_due_credits':val((inv,['storage_due_credits','storage_due']),(D(inv.get('charges')),['storage_due_credits'])), 'forum_due_credits':val((D(raw.get('forum')),['forum_due_credits','forum_due']))}
 launch={'capital_credits':val((inv,['capital_credits','start'])), 'acquired_units':val((inv,['acquired_units','total_acquired_units'])), 'spent_credits':val((inv,['spent_credits','total_spent_credits']))}
 for k,x in {**money,**fees,**rules,**due,**launch}.items():
  if x is None: errors.append('unverified:'+k)
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
