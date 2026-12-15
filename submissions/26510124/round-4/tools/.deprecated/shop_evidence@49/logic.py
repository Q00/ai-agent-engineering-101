import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errs=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; errs.append(n+' unavailable')
 def rd(fn):
  try:
   x=json.loads(Path('state/shop/'+fn).read_text()); return x if isinstance(x,dict) else {}
  except Exception:return {}
 local=[rd(x) for x in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json','checkout.json']]
 def num(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    q=num(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=num(v,keys)
    if q is not None:return q
  return None
 def localnum(keys):
  for x in local:
   q=num(x,keys)
   if q is not None:return q
  return None
 def lst(x,keys):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list):return x[z]
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{})
 credit=num(ch,['credit_wei']); balance=num(inv,['balance']); gas=localnum(['gas_reserve_wei']); pending=localnum(['pending_outgoing_wei'])
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending}
 for z,v in money.items():
  if not isinstance(v,int) or v<0:errs.append('money.'+z+' unavailable')
 fees={'seller_bps':num(ch,['market_fee_bps','seller_bps']),'seller_fixed':num(ch,['network_fee_credits','seller_fixed']),'buyer_bps':num(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':num(raw,['buyer_fixed','buyer_fee_credits'])}
 for z,v in fees.items():
  if not isinstance(v,int) or v<0:errs.append('fees.'+z+' unavailable')
 c=lst(raw.get('catalog'),['skus','items','catalog']) or []; catalog={}
 if isinstance(c,dict):c=list(c.values())
 for x in c:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if z in x}
 if not catalog:errs.append('catalog invalid or empty')
 src=lst(inv,['units']); units=[] if src is None else [dict(x) for x in src if isinstance(x,dict)]
 if src is None:errs.append('inventory.units unavailable')
 demand=lst(raw.get('demand'),['signals','demand_signals','events'])
 if demand is None: demand=[]; errs.append('demand invalid')
 rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}; op=num(rest,['opens_at']); cl=num(rest,['closes_at']); nxt=op if isinstance(op,int) and op>=now else None
 if nxt is None:errs.append('next_supply_at unavailable or stale')
 storage=num(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=num(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum']); sp=num(inv,['storage_per_day_bps','storage_bps']); hold=num(inv,['goods_hold_seconds','hold_seconds'])
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp)]:
  if not isinstance(v,int) or v<0:errs.append(z+' unavailable')
 if not isinstance(hold,int) or hold<1:errs.append('rules.goods_hold_seconds unavailable')
 launch={'capital_credits':num(inv,['start']),'acquired_units':localnum(['acquired_units']),'spent_credits':localnum(['spent_credits'])}
 for z,v in launch.items():
  if not isinstance(v,int) or v<0:errs.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'restock_window':{'open':rest.get('open'),'opens_at':op,'closes_at':cl},'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errs},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errs},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errs,'errors':errs,'catalog_count':len(catalog),'unit_count':len(units)}
