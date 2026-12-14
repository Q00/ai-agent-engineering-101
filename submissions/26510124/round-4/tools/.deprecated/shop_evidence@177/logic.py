import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15); r.raise_for_status(); return r.json()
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
 credit=N(ch.get('credit_wei'),1); bal=None; rh=D(rpcraw).get('result')
 if isinstance(rh,str) and rh.startswith('0x'):
  try: bal=int(rh,16)
  except Exception: errors.append('rpc_balance:invalid')
 if bal is None and credit is not None and N(inv.get('balance')) is not None: bal=inv['balance']*credit
 if bal is None: errors.append('rpc_balance:unverified')
 cats={}; c=raw.get('catalog'); rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'))
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':None,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 d=raw.get('demand'); ss=d if isinstance(d,list) else A(D(d).get('signals')); signals=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 rest=D(raw.get('restock')); ns=N(rest.get('next_supply_at'),1)
 if ns is None: errors.append('next_supply_at:unverified')
 money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}
 launch={'capital_credits':N(inv.get('start')),'acquired_units':None,'spent_credits':None}
 for name,v in {**money,**fees,**rules,**due,**launch}.items():
  if v is None: errors.append('unverified:'+name)
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
