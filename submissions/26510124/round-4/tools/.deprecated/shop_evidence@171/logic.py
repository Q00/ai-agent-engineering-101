import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def a(x): return x if isinstance(x,list) else []
def i(x): return isinstance(x,int) and not isinstance(x,bool)
def req(k,p,auth=False):
 h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def deep(x,ks):
 if isinstance(x,dict):
  for k in ks:
   if i(x.get(k)) and x[k]>=0:return x[k]
  for v in x.values():
   z=deep(v,ks)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=deep(v,ks)
   if z is not None:return z
 return None
def run(args,kit):
 t=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,u,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('prices','/api/supply-prices',0)]:
  try:raw[n]=req(kit,u,auth)
  except Exception as e:raw[n]={'error':str(e)};err.append(n+':'+str(e))
 ch=d(raw['chain']);iv=d(raw['inventory']);rb={};rpc=ch.get('rpc')
 if isinstance(rpc,str):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rb=q.json()
  except Exception as e:err.append('rpc:'+str(e));rb={'error':str(e)}
 else:err.append('rpc:missing')
 raw['rpc_balance']=rb;(p/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 cw=ch.get('credit_wei') if i(ch.get('credit_wei')) and ch['credit_wei']>0 else None;bal=None
 if i(iv.get('balance')) and cw is not None:bal=iv['balance']*cw
 else:
  h=d(rb).get('result')
  if isinstance(h,str) and h.startswith('0x'):
   try:bal=int(h,16)
   except:err.append('rpc_balance:invalid')
 c=raw['catalog'];rows=c if isinstance(c,list) else a(d(c).get('items'))+a(d(c).get('catalog'));cats={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in a(iv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':t,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 def val(names):return deep(raw,names)
 money={'credit_wei':cw,'balance_wei':bal,'gas_reserve_wei':val(['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':val(['pending_outgoing_wei','outgoing_pending_wei'])}
 fees={k:val(ns) for k,ns in [('seller_bps',['seller_bps','market_fee_bps']),('seller_fixed',['seller_fixed','network_fee_credits']),('buyer_bps',['buyer_bps','customer_fee_bps']),('buyer_fixed',['buyer_fixed','buyer_network_fee_credits'])]}
 rules={'storage_per_day_bps':val(['storage_per_day_bps','storage_bps','holding_cost_bps']),'goods_hold_seconds':val(['goods_hold_seconds','hold_seconds'])}
 due={'storage_due_credits':val(['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':val(['forum_due_credits','forum_due','unpaid_forum_credits'])}
 launch={'capital_credits':val(['capital_credits','initial_capital_credits','start']),'acquired_units':val(['acquired_units','total_acquired_units']),'spent_credits':val(['spent_credits','total_spent_credits'])}
 rs=d(raw['restock']);ns=rs.get('next_supply_at',rs.get('opens_at'))
 if not i(ns):ns=None;err.append('next_supply_at:unverified')
 try:old=json.loads((p/'evidence.json').read_text())
 except:old={}
 dd=raw['demand'];ss=dd if isinstance(dd,list) else a(d(dd).get('signals'));sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
 fields={**money,**fees,**rules,**due,**launch}
 err += ['unverified:'+k for k,v in fields.items() if v is None]
 e={'round':4,'observed_at':t,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]),'demand_signals':sig,'service':{'checked_at':t,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 for n in ('evidence.json','observed.json'):(p/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
