import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def num(x): return isinstance(x,int) and not isinstance(x,bool)
def find(x,names):
 if isinstance(x,dict):
  for k in names:
   v=x.get(k)
   if num(v): return v
  for v in x.values():
   z=find(v,names)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=find(v,names)
   if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};bad=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};bad.append(n+': '+str(e))
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));rpc=ch.get('rpc')
 try:
  if not isinstance(rpc,str):raise ValueError('missing rpc')
  r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
 except Exception as e:raw['rpc_balance']={'error':str(e)};bad.append('rpc_balance: '+str(e))
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 cw=ch.get('credit_wei') if num(ch.get('credit_wei')) and ch.get('credit_wei')>0 else None;hx=D(raw.get('rpc_balance')).get('result');chainbal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None;ib=inv.get('balance');bal=ib*cw if num(ib) and ib>=0 and cw else chainbal
 money={'credit_wei':cw,'balance_wei':bal,'gas_reserve_wei':find(raw,['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei','outgoing_pending_wei'])}
 fees={'seller_bps':find(raw,['seller_bps','market_fee_bps']),'seller_fixed':find(raw,['seller_fixed','network_fee_credits']),'buyer_bps':find(raw,['buyer_bps','customer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_network_fee_credits'])}
 c=raw.get('catalog');rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'));catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':find(x,['storage_cost','accrued_storage_credits']),'available':x.get('available',True),'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 re=D(raw.get('restock'));sp=D(raw.get('supply_prices'));nxt=next((v for v in [re.get('opens_at'),re.get('closes_at'),re.get('next_supply_at'),sp.get('next_supply_at')] if num(v) and v>now),None)
 rules={'storage_per_day_bps':find(raw,['storage_per_day_bps','storage_bps','holding_cost_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds','hold_seconds'])};due={'storage_due_credits':find(raw,['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':find(raw,['forum_due_credits','forum_due','unpaid_forum_credits'])};launch={'capital_credits':find(raw,['capital_credits','initial_capital_credits']),'acquired_units':find(raw,['acquired_units','total_acquired_units']),'spent_credits':find(raw,['spent_credits','total_spent_credits'])}
 for g,n in [(money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')]:
  for k,v in g.items():
   if not num(v) or (k=='goods_hold_seconds' and v<1):bad.append(n+'.'+k+' unavailable')
 if nxt is None:bad.append('next_supply_at unavailable')
 try:old=json.loads((p/'evidence.json').read_text())
 except Exception:old={}
 d=raw.get('demand');ss=d if isinstance(d,list) else A(D(d).get('signals'));sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(bad))},'launch':launch}
 t=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(t,encoding='utf8');(p/'observed.json').write_text(json.dumps({'compact':ev,'raw_file':'state/shop/evidence_raw.json'},ensure_ascii=False),encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}