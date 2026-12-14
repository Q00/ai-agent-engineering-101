import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def num(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def first(*xs):
 for x in xs:
  if num(x) is not None:return x
 return None
def nested(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x and num(x[k]) is not None:return x[k]
  for v in x.values():
   q=nested(v,keys)
   if q is not None:return q
 if isinstance(x,list):
  for v in x:
   q=nested(v,keys)
   if q is not None:return q
 return None
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};err.append(n+': '+str(e))
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));ir=D(inv.get('restock'));rs=D(raw.get('restock'))
 try:
  r=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
 except Exception as e:raw['rpc_balance']={'error':str(e)};err.append('rpc_balance: '+str(e))
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 rb=D(raw.get('rpc_balance'));hx=rb.get('result');chain_bal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 cw=first(ch.get('credit_wei'));ib=first(inv.get('balance'));money={'credit_wei':cw,'balance_wei':ib*cw if ib is not None and cw is not None else chain_bal,'gas_reserve_wei':nested(raw,['gas_reserve_wei']),'pending_outgoing_wei':nested(raw,['pending_outgoing_wei'])}
 fees={'seller_bps':first(ch.get('market_fee_bps'),nested(raw,['seller_bps'])),'seller_fixed':first(ch.get('network_fee_credits'),nested(raw,['seller_fixed'])),'buyer_bps':nested(raw,['buyer_bps']),'buyer_fixed':nested(raw,['buyer_fixed'])}
 z=raw.get('catalog');rows=L(z) if isinstance(z,list) else L(D(z).get('items'));cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':num(x.get('cost')),'storage_cost':first(x.get('storage_cost'),x.get('accrued_storage_credits')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):err.append('inventory.units unavailable')
 rules={'storage_per_day_bps':first(ir.get('storage_per_day_bps'),nested(inv,['storage_per_day_bps'])),'goods_hold_seconds':first(ir.get('goods_hold_seconds'),nested(inv,['goods_hold_seconds']))}
 due={'storage_due_credits':first(ir.get('storage_due_credits'),ir.get('storage_due'),nested(inv,['storage_due_credits'])),'forum_due_credits':first(ir.get('forum_due_credits'),ir.get('forum_due'),nested(inv,['forum_due_credits']))}
 launch={'capital_credits':first(inv.get('capital_credits'),nested(inv,['capital_credits'])),'acquired_units':first(inv.get('acquired_units'),nested(inv,['acquired_units'])),'spent_credits':first(inv.get('spent_credits'),nested(inv,['spent_credits']))}
 for g,n in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
  for k,v in g.items():
   if v is None:err.append(n+'.'+k+' unavailable')
 nxt=first(rs.get('next_supply_at'),rs.get('opens_at'))
 if nxt is None and rs.get('open') is not True:err.append('next_supply_at unavailable')
 try:old=json.loads((p/'evidence.json').read_text())
 except Exception:old={}
 dm=raw.get('demand');sig=L(dm) if isinstance(dm,list) else L(D(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 s=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(s,encoding='utf8');(p/'observed.json').write_text(s,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat)}
