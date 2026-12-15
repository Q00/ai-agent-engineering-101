import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def I(x): return isinstance(x,int) and not isinstance(x,bool)
def fetch(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15); r.raise_for_status(); return r.json()
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try: raw[n]=fetch(kit,p,a)
  except Exception as e: raw[n]={'error':str(e)}; errs.append(n+':'+str(e))
 chain=O(raw.get('chain')); rpc=chain.get('rpc'); rb={}
 if isinstance(rpc,str):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rb=q.json()
  except Exception as e: rb={'error':str(e)}; errs.append('rpc_balance:'+str(e))
 else: errs.append('rpc:missing')
 raw['rpc_balance']=rb
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 hx=O(rb).get('result'); bal=None
 if isinstance(hx,str) and hx.startswith('0x'):
  try: bal=int(hx,16)
  except Exception: errs.append('rpc_balance:invalid')
 credit=chain.get('credit_wei') if I(chain.get('credit_wei')) and chain.get('credit_wei')>0 else None
 inv=O(raw.get('inventory')); cats={}; c=raw.get('catalog'); rows=c if isinstance(c,list) else L(O(c).get('items'))+L(O(c).get('catalog'))
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost',0) if I(x.get('storage_cost',0)) else None,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 rest=O(raw.get('restock')); ns=rest.get('opens_at') if I(rest.get('opens_at')) and rest.get('opens_at')>=now else None
 if ns is None: errs.append('next_supply_at unavailable_or_past')
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 d=raw.get('demand'); ss=d if isinstance(d,list) else L(O(d).get('signals')); sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 # Only inventory-provided balance/start are authoritative; all other absent fields remain gated.
 launch={'capital_credits':inv.get('start') if I(inv.get('start')) and inv.get('start')>=0 else None,'acquired_units':None,'spent_credits':None}
 money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':chain.get('market_fee_bps') if I(chain.get('market_fee_bps')) and chain.get('market_fee_bps')>=0 else None,'seller_fixed':chain.get('network_fee_credits') if I(chain.get('network_fee_credits')) and chain.get('network_fee_credits')>=0 else None,'buyer_bps':None,'buyer_fixed':None}
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':None,'forum_due_credits':None,'rules':{'storage_per_day_bps':None,'goods_hold_seconds':None},'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs+['financial_fields_unverified','unpaid_charges_unverified','launch_totals_unverified']))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
 for f in ['gas_reserve_wei','pending_outgoing_wei']:
  if money[f] is None: errs.append('money.'+f+' unavailable')
 for f in ['buyer_bps','buyer_fixed']:
  if fees[f] is None: errs.append('fees.'+f+' unavailable')
 (root/'evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); (root/'observed.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','observed_at':now,'errors':sorted(set(errs)),'units':len(units),'catalog':len(cats)}
