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
 def find(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    q=find(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=find(v,keys)
    if q is not None:return q
  return None
 def arr(x,keys):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list):return x[z]
  return None
 def read(fn):
  try:return json.loads(Path('state/shop/'+fn).read_text())
  except Exception:return None
 def local(key):
  vals=[]
  for fn in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json','checkout.json']:
   x=read(fn)
   if isinstance(x,dict) and isinstance(x.get(key),int) and x[key]>=0: vals.append(x[key])
  return vals[-1] if vals else None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{})
 credit=find(ch,['credit_wei']); bal=find(inv,['balance'])
 b=read('balance.json')
 if bal is None and isinstance(b,dict): bal=b.get('balance_wei')
 gas=local('gas_reserve_wei'); pending=local('pending_outgoing_wei')
 if gas is None and isinstance(b,dict): gas=b.get('gas_reserve_wei')
 if pending is None and isinstance(b,dict): pending=b.get('pending_outgoing_wei')
 fees={'seller_bps':find(ch,['market_fee_bps','seller_bps']),'seller_fixed':find(ch,['network_fee_credits','seller_fixed']),'buyer_bps':find(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_fee_credits'])}
 for n,v in [('credit_wei',credit),('balance_wei',bal),('gas_reserve_wei',gas),('pending_outgoing_wei',pending)]:
  if not isinstance(v,int) or v<0: errors.append('money.'+n+' unavailable')
 for n,v in fees.items():
  if not isinstance(v,int) or v<0: errors.append('fees.'+n+' unavailable')
 cat=arr(raw.get('catalog'),['skus','items','catalog']) or []
 catalog={}
 if isinstance(cat,dict): cat=list(cat.values())
 for x in cat:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 if not catalog: errors.append('catalog invalid or empty')
 units=arr(inv,['units'])
 if units is None: units=[]; errors.append('inventory.units unavailable')
 demand=arr(raw.get('demand'),['signals','demand_signals','events'])
 if demand is None: demand=[]; errors.append('demand invalid')
 rest=raw.get('restock',{}); nxt=find(rest,['opens_at','next_supply_at','next_open_at'])
 if not isinstance(nxt,int): errors.append('next_supply_at unavailable')
 storage=find(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=find(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
 sp=find(inv,['storage_per_day_bps','storage_bps']); hold=find(inv,['goods_hold_seconds','hold_seconds'])
 for n,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if not isinstance(v,int) or v<0 or (n.endswith('seconds') and v<1): errors.append(n+' unavailable')
 cap=find(inv,['start','initial_capital']); acq=local('acquired_units'); spent=local('spent_credits')
 launch={'capital_credits':cap,'acquired_units':acq,'spent_credits':spent}
 for n,v in launch.items():
  if not isinstance(v,int) or v<0: errors.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
