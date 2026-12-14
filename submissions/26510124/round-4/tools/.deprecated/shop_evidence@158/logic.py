import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,p=False): return isinstance(x,int) and not isinstance(x,bool) and (x>0 if p else x>=0)
def F(x,ks,p=False):
 if isinstance(x,dict):
  for k in ks:
   if N(x.get(k),p): return x[k]
  for v in x.values():
   q=F(v,ks,p)
   if q is not None:return q
 if isinstance(x,list):
  for v in x:
   q=F(v,ks,p)
   if q is not None:return q
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; out={}; errors=[]; p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
 for name,path,secure in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if secure else {}
   r=httpx.get(base+path,headers=h,timeout=12);r.raise_for_status();out[name]=r.json()
  except Exception as e: out[name]={'error':str(e)};errors.append(name+': '+str(e))
 ch=D(out.get('chain'))
 try:
  r=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();out['rpc_balance']=r.json()
 except Exception as e:out['rpc_balance']={'error':str(e)};errors.append('rpc_balance: '+str(e))
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':out},ensure_ascii=False),encoding='utf8')
 inv=D(out.get('inventory')); rb=D(out.get('rpc_balance')); hx=rb.get('result'); chainbal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None; cw=F(ch,['credit_wei'],True); bal=F(inv,['balance'])
 money={'credit_wei':cw,'balance_wei':bal*cw if N(bal) and cw is not None else chainbal,'gas_reserve_wei':F(out,['gas_reserve_wei']),'pending_outgoing_wei':F(out,['pending_outgoing_wei'])}
 fees={'seller_bps':F(out,['seller_bps','market_fee_bps']),'seller_fixed':F(out,['seller_fixed','network_fee_credits']),'buyer_bps':F(out,['buyer_bps']),'buyer_fixed':F(out,['buyer_fixed'])}
 c=out.get('catalog'); rows=A(c) if isinstance(c,list) else A(D(c).get('items')) or A(D(c).get('catalog')); catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost') if N(x.get('cost')) else None,'storage_cost':F(x,['storage_cost','accrued_storage_credits']),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):errors.append('inventory.units unavailable')
 rules={'storage_per_day_bps':F(out,['storage_per_day_bps']),'goods_hold_seconds':F(out,['goods_hold_seconds'],True)}; due={'storage_due_credits':F(out,['storage_due_credits','storage_due']),'forum_due_credits':F(out,['forum_due_credits','forum_due'])}; launch={'capital_credits':F(inv,['capital_credits']),'acquired_units':F(inv,['acquired_units']),'spent_credits':F(inv,['spent_credits'])}
 rest=D(out.get('restock')); nxt=next((x for x in (rest.get('next_supply_at'),rest.get('opens_at'),D(out.get('supply_prices')).get('next_supply_at')) if isinstance(x,int) and x>now),None)
 for g,n in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
  for k,v in g.items():
   if v is None:errors.append(n+'.'+k+' unavailable')
 if nxt is None:errors.append('next_supply_at unavailable')
 try:old=json.loads((p/'evidence.json').read_text())
 except Exception:old={}
 dm=out.get('demand'); sig=A(dm) if isinstance(dm,list) else A(D(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(text,encoding='utf8');(p/'observed.json').write_text(text,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}