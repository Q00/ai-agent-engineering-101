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
 def read(fn):
  try:return json.loads(Path('state/shop/'+fn).read_text())
  except Exception:return None
 local=[read(x) for x in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json','checkout.json']]
 def val(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    q=val(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=val(v,keys)
    if q is not None:return q
  return None
 def arr(x,keys):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list):return x[z]
  return None
 def localval(key):
  for x in local:
   if isinstance(x,dict) and isinstance(x.get(key),int) and x[key]>=0:return x[key]
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{})
 credit=val(ch,['credit_wei']); balance=val(inv,['balance']); gas=localval('gas_reserve_wei'); pending=localval('pending_outgoing_wei')
 for z,x in [('credit_wei',credit),('balance_wei',balance),('gas_reserve_wei',gas),('pending_outgoing_wei',pending)]:
  if not isinstance(x,int) or x<0:errors.append('money.'+z+' unavailable')
 fees={'seller_bps':val(ch,['market_fee_bps','seller_bps']),'seller_fixed':val(ch,['network_fee_credits','seller_fixed']),'buyer_bps':val(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':val(raw,['buyer_fixed','buyer_fee_credits'])}
 for z,x in fees.items():
  if not isinstance(x,int) or x<0:errors.append('fees.'+z+' unavailable')
 ca=arr(raw.get('catalog'),['skus','items','catalog']) or []; catalog={}
 if isinstance(ca,dict):ca=list(ca.values())
 for x in ca:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={z:x[z] for z in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if z in x}
 if not catalog:errors.append('catalog invalid or empty')
 src=arr(inv,['units'])
 if src is None:src=[];errors.append('inventory.units unavailable')
 units=[]
 for x in src:
  if isinstance(x,dict):
   y=dict(x)
   if 'unit' in y and 'id' not in y:y['id']=y['unit']
   units.append(y)
 demand=arr(raw.get('demand'),['signals','demand_signals','events'])
 if demand is None:demand=[];errors.append('demand invalid')
 rest=raw.get('restock',{}); opens=val(rest,['opens_at']); closes=val(rest,['closes_at']); nxt=opens if isinstance(opens,int) and opens>=now else None
 if nxt is None:errors.append('next_supply_at unavailable or stale')
 storage=val(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=val(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum']); sp=val(inv,['storage_per_day_bps','storage_bps']); hold=val(inv,['goods_hold_seconds','hold_seconds'])
 for z,x in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp)]:
  if not isinstance(x,int) or x<0:errors.append(z+' unavailable')
 if not isinstance(hold,int) or hold<1:errors.append('rules.goods_hold_seconds unavailable')
 launch={'capital_credits':val(inv,['start']),'acquired_units':localval('acquired_units'),'spent_credits':localval('spent_credits')}
 for z,x in launch.items():
  if not isinstance(x,int) or x<0:errors.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'restock_window':{'open':rest.get('open') if isinstance(rest,dict) else None,'opens_at':opens,'closes_at':closes},'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
