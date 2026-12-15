import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def V(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0) else None
def get(obj,keys):
 if isinstance(obj,dict):
  for k in keys:
   if k in obj and V(obj[k]) is not None:return obj[k]
  for v in obj.values():
   q=get(v,keys)
   if q is not None:return q
 if isinstance(obj,list):
  for v in obj:
   q=get(v,keys)
   if q is not None:return q
 return None

def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errors.append(name+': '+str(e))
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));rest=D(raw.get('restock'))
 try:
  rpc=ch.get('rpc');r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
 except Exception as e: raw['rpc_balance']={'error':str(e)};errors.append('rpc_balance: '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 rb=D(raw.get('rpc_balance'));hx=rb.get('result');chain_balance=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 credit=get(ch,['credit_wei']);balance=get(inv,['balance']);balance_wei=balance*credit if balance is not None and credit is not None else chain_balance
 money={'credit_wei':credit,'balance_wei':balance_wei,'gas_reserve_wei':get(inv,['gas_reserve_wei']), 'pending_outgoing_wei':get(inv,['pending_outgoing_wei'])}
 fees={'seller_bps':get(ch,['market_fee_bps','seller_bps']),'seller_fixed':get(ch,['network_fee_credits','seller_fixed']),'buyer_bps':get(inv,['buyer_bps']),'buyer_fixed':get(inv,['buyer_fixed'])}
 z=raw.get('catalog');rows=L(z) if isinstance(z,list) else L(D(z).get('items'));catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':V(x.get('cost')),'storage_cost':get(x,['storage_cost','accrued_storage_credits']),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 rules={'storage_per_day_bps':get(inv,['storage_per_day_bps']),'goods_hold_seconds':get(inv,['goods_hold_seconds'])}
 due={'storage_due_credits':get(inv,['storage_due_credits','storage_due']),'forum_due_credits':get(inv,['forum_due_credits','forum_due'])}
 launch={'capital_credits':get(inv,['capital_credits']),'acquired_units':get(inv,['acquired_units']),'spent_credits':get(inv,['spent_credits'])}
 for group,name in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
  for key,val in group.items():
   if val is None:errors.append(name+'.'+key+' unavailable')
 nxt=V(rest.get('next_supply_at'))
 if nxt is None:nxt=V(rest.get('opens_at'))
 if nxt is None and rest.get('open') is not True:errors.append('next_supply_at unavailable')
 dm=raw.get('demand');signals=L(dm) if isinstance(dm,list) else L(D(dm).get('signals'))
 try:old=json.loads((root/'evidence.json').read_text())
 except Exception:old={}
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(text,encoding='utf8');(root/'observed.json').write_text(text,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
