import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 def val(x,keys):
  if isinstance(x,dict):
   for z in keys:
    q=x.get(z)
    if isinstance(q,(int,float)) and not isinstance(q,bool): return int(q)
  return None
 def arr(x,keys):
  if isinstance(x,list): return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list): return x[z]
  return None
 def read(path):
  try:return json.loads(Path(path).read_text())
  except Exception:return None
 def localnum(names):
  total=0; found=False
  for fn in ['balance.json','purchase_intents.json','intents.json','refunds.json','checkout.json','checkouts.json']:
   x=read('state/shop/'+fn)
   if isinstance(x,dict):
    for n in names:
     q=x.get(n)
     if isinstance(q,int) and q>=0: total+=q; found=True
  return total if found else None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 credit=val(ch,['credit_wei']); bal=val(inv,['balance'])
 if bal is None:
  z=read('state/shop/balance.json'); bal=z.get('balance_wei') if isinstance(z,dict) and isinstance(z.get('balance_wei'),int) else None
 if credit is None: errors.append('money.credit_wei unavailable')
 if bal is None: errors.append('money.balance_wei unavailable')
 seller_bps=val(ch,['market_fee_bps']); seller_fixed=val(ch,['network_fee_credits'])
 prices=raw.get('prices',{})
 buyer_bps=val(prices,['buyer_bps','buyer_fee_bps']); buyer_fixed=val(prices,['buyer_fixed','buyer_fee_credits'])
 for n,q in [('seller_bps',seller_bps),('seller_fixed',seller_fixed),('buyer_bps',buyer_bps),('buyer_fixed',buyer_fixed)]:
  if q is None: errors.append('fees.'+n+' unavailable')
 gas=localnum(['gas_reserve_wei']); pending=localnum(['pending_outgoing_wei'])
 if gas is None: gas=0; errors.append('money.gas_reserve_wei reconciliation unavailable')
 if pending is None: pending=0; errors.append('money.pending_outgoing_wei reconciliation unavailable')
 cats=arr(raw.get('catalog'),['skus','items','catalog'])
 if cats is None: cats=[]; errors.append('catalog invalid')
 catalog={}
 for x in cats:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 units=arr(inv,['units'])
 if units is None: units=[]; errors.append('inventory.units unavailable')
 demand=arr(raw.get('demand'),['signals','demand_signals','events']) or []
 window=raw.get('restock',{})
 nxt=val(window,['opens_at','next_supply_at','next_open_at'])
 if nxt is None or nxt<=now: errors.append('next_supply_at unavailable or past')
 storage=val(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=val(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
 sp=val(inv,['storage_per_day_bps','storage_bps']); hold=val(inv,['goods_hold_seconds','hold_seconds'])
 for n,q in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if q is None: errors.append(n+' unavailable')
 cap=val(inv,['start','initial_capital']); acq=localnum(['acquired_units']); spent=localnum(['spent_credits'])
 launch={'capital_credits':cap,'acquired_units':acq,'spent_credits':spent}
 for n,q in launch.items():
  if q is None: errors.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':seller_bps,'seller_fixed':seller_fixed,'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
