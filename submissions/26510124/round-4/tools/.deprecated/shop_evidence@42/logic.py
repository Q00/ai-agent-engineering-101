import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 def find(x,ks):
  if isinstance(x,dict):
   for z in ks:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    q=find(v,ks)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=find(v,ks)
    if q is not None:return q
  return None
 def getarr(x,ks):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in ks:
    if isinstance(x.get(z),list):return x[z]
  return None
 def read(fn):
  try:return json.loads(Path('state/shop/'+fn).read_text())
  except Exception:return None
 def localnum(keys):
  total=0; found=False
  for fn in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json','checkout.json']:
   x=read(fn)
   if isinstance(x,dict):
    for z in keys:
     v=x.get(z)
     if isinstance(v,int) and v>=0: total+=v; found=True
  return total if found else None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{})
 credit=find(ch,['credit_wei']); bal=find(inv,['balance_credits','balance'])
 if bal is None:
  q=read('balance.json'); bal=q.get('balance_wei') if isinstance(q,dict) and isinstance(q.get('balance_wei'),int) else None
 gas=localnum(['gas_reserve_wei']); pending=localnum(['pending_outgoing_wei'])
 fees={'seller_bps':find(ch,['market_fee_bps','seller_bps']),'seller_fixed':find(ch,['network_fee_credits','seller_fixed']),'buyer_bps':find(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_fee_credits'])}
 for n,v in [('credit_wei',credit),('balance_wei',bal),('gas_reserve_wei',gas),('pending_outgoing_wei',pending)]:
  if v is None:errors.append('money.'+n+' unavailable')
 for n,v in fees.items():
  if v is None:errors.append('fees.'+n+' unavailable')
 cat=getarr(raw.get('catalog'),['skus','items','catalog']) or []
 catalog={}
 if isinstance(cat,dict):cat=list(cat.values())
 for x in cat:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 if not catalog:errors.append('catalog invalid or empty')
 units=getarr(inv,['units'])
 if units is None:units=[];errors.append('inventory.units unavailable')
 demand=getarr(raw.get('demand'),['signals','demand_signals','events'])
 if demand is None:demand=[];errors.append('demand invalid')
 rest=raw.get('restock',{}); nxt=find(rest,['opens_at','next_supply_at','next_open_at'])
 if nxt is None or nxt<=now:errors.append('next_supply_at unavailable or past')
 storage=find(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=find(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
 sp=find(inv,['storage_per_day_bps','storage_bps']); hold=find(inv,['goods_hold_seconds','hold_seconds'])
 for n,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None:errors.append(n+' unavailable')
 cap=find(inv,['start','initial_capital']); acq=localnum(['acquired_units']); spent=localnum(['spent_credits'])
 launch={'capital_credits':cap,'acquired_units':acq,'spent_credits':spent}
 for n,v in launch.items():
  if v is None:errors.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
