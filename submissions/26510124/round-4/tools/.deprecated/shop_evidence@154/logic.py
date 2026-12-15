import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def V(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0) else None
def find(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x and V(x[k]) is not None:return x[k]
  for v in x.values():
   q=find(v,keys)
   if q is not None:return q
 elif isinstance(x,list):
  for v in x:
   q=find(v,keys)
   if q is not None:return q
 return None
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};errors.append(n+': '+str(e))
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));rest=D(raw.get('restock'))
 try:
  rpc=ch.get('rpc');r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
 except Exception as e:raw['rpc_balance']={'error':str(e)};errors.append('rpc_balance: '+str(e))
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 rb=D(raw.get('rpc_balance'));hx=rb.get('result');chain_bal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 cw=find(ch,['credit_wei']);ib=find(inv,['balance']); money={'credit_wei':cw,'balance_wei':ib*cw if ib is not None and cw is not None else chain_bal,'gas_reserve_wei':find(raw,['gas_reserve_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei'])}
 fees={'seller_bps':find(raw,['seller_bps','market_fee_bps']),'seller_fixed':find(raw,['seller_fixed','network_fee_credits']),'buyer_bps':find(raw,['buyer_bps']),'buyer_fixed':find(raw,['buyer_fixed'])}
 z=raw.get('catalog');rows=L(z) if isinstance(z,list) else L(D(z).get('items'));catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':V(x.get('cost')),'storage_cost':find(x,['storage_cost','accrued_storage_credits']),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):errors.append('inventory.units unavailable')
 rules={'storage_per_day_bps':find(raw,['storage_per_day_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds'])}
 due={'storage_due_credits':find(raw,['storage_due_credits','storage_due']),'forum_due_credits':find(raw,['forum_due_credits','forum_due'])}
 launch={'capital_credits':find(raw,['capital_credits']),'acquired_units':find(raw,['acquired_units']),'spent_credits':find(raw,['spent_credits'])}
 for group,name in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
  for key,val in group.items():
   if val is None:errors.append(name+'.'+key+' unavailable')
 nxt=V(rest.get('next_supply_at'),True)
 if nxt is None and rest.get('open') is not True:errors.append('next_supply_at unavailable')
 dm=raw.get('demand');signals=L(dm) if isinstance(dm,list) else L(D(dm).get('signals'))
 try:old=json.loads((p/'evidence.json').read_text())
 except Exception:old={}
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 s=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(s,encoding='utf8');(p/'observed.json').write_text(s,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
