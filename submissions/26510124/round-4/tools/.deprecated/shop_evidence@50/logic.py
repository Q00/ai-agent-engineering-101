import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
 def obj(fn):
  try:
   x=json.loads(Path('state/shop/'+fn).read_text()); return x if isinstance(x,dict) else {}
  except Exception:return {}
 local=[obj(x) for x in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json','checkout.json']]
 def exact(x,keys):
  if not isinstance(x,dict): return None
  for z in keys:
   v=x.get(z)
   if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 def localnum(keys):
  for x in local:
   v=exact(x,keys)
   if v is not None:return v
  return None
 def listval(x,keys):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list):return x[z]
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 credit=exact(ch,['credit_wei']); balance=exact(inv,['balance']); gas=localnum(['gas_reserve_wei']); pending=localnum(['pending_outgoing_wei'])
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending}
 for z,v in money.items():
  if not isinstance(v,int) or v<0:errors.append('money.'+z+' unavailable')
 fees={'seller_bps':exact(ch,['market_fee_bps']),'seller_fixed':exact(ch,['network_fee_credits']),'buyer_bps':localnum(['buyer_bps']),'buyer_fixed':localnum(['buyer_fixed'])}
 for z,v in fees.items():
  if not isinstance(v,int) or v<0:errors.append('fees.'+z+' unavailable')
 ca=listval(raw.get('catalog'),['skus','items']) or []; catalog={}
 for x in ca:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={z:x[z] for z in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if z in x}
 if not catalog:errors.append('catalog invalid or empty')
 us=listval(inv,['units'])
 if us is None:us=[];errors.append('inventory.units unavailable')
 units=[]
 for x in us:
  if isinstance(x,dict):
   y=dict(x)
   if 'unit' in y:y.setdefault('id',y['unit'])
   units.append(y)
 demand=listval(raw.get('demand'),['signals','demand_signals','events'])
 if demand is None:demand=[];errors.append('demand invalid')
 op=exact(rest,['opens_at']); cl=exact(rest,['closes_at']); nxt=op if isinstance(op,int) and op>=now else None
 if nxt is None:errors.append('next_supply_at unavailable or stale')
 invrest=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
 storage=exact(inv,['storage_due_credits','storage_due']); forum=localnum(['forum_due_credits'])
 sp=exact(invrest,['storage_per_day_bps']); hold=exact(invrest,['goods_hold_seconds'])
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp)]:
  if not isinstance(v,int) or v<0:errors.append(z+' unavailable')
 if not isinstance(hold,int) or hold<1:errors.append('rules.goods_hold_seconds unavailable')
 launch={'capital_credits':exact(inv,['start']),'acquired_units':localnum(['acquired_units']),'spent_credits':localnum(['spent_credits'])}
 for z,v in launch.items():
  if not isinstance(v,int) or v<0:errors.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'restock_window':{'open':rest.get('open'),'opens_at':op,'closes_at':cl},'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True);Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False));Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
