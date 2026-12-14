import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 for n,p,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
 def load(fn):
  try:return json.loads(Path('state/shop/'+fn).read_text())
  except Exception:return None
 locals_=[load(x) for x in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json','checkout.json']]
 def deep(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool):return int(v)
   for v in x.values():
    q=deep(v,keys)
    if q is not None:return q
  if isinstance(x,list):
   for v in x:
    q=deep(v,keys)
    if q is not None:return q
  return None
 def arr(x,keys):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list):return x[z]
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{})
 bal=deep(inv,['balance']); credit=deep(ch,['credit_wei'])
 def lnum(key):
  vs=[x.get(key) for x in locals_ if isinstance(x,dict) and isinstance(x.get(key),int) and x.get(key)>=0]
  return max(vs) if vs else None
 gas=lnum('gas_reserve_wei'); pending=lnum('pending_outgoing_wei')
 for z,v in [('credit_wei',credit),('balance_wei',bal),('gas_reserve_wei',gas),('pending_outgoing_wei',pending)]:
  if not isinstance(v,int) or v<0:errors.append('money.'+z+' unavailable')
 fees={'seller_bps':deep(ch,['market_fee_bps','seller_bps']),'seller_fixed':deep(ch,['network_fee_credits','seller_fixed']),'buyer_bps':deep(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':deep(raw,['buyer_fixed','buyer_fee_credits'])}
 for z,v in fees.items():
  if not isinstance(v,int) or v<0:errors.append('fees.'+z+' unavailable')
 ca=arr(raw.get('catalog'),['skus','items','catalog']) or []; catalog={}
 if isinstance(ca,dict):ca=list(ca.values())
 for x in ca:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={z:x[z] for z in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if z in x}
 if not catalog:errors.append('catalog invalid or empty')
 us=arr(inv,['units'])
 if us is None:errors.append('inventory.units unavailable');us=[]
 units=[]
 for x in us:
  if isinstance(x,dict):
   y=dict(x)
   if 'unit' in y and 'id' not in y:y['id']=y['unit']
   units.append(y)
 de=arr(raw.get('demand'),['signals','demand_signals','events'])
 if de is None:errors.append('demand invalid');de=[]
 ro=raw.get('restock',{}); times=[v for v in [deep(ro,['opens_at']),deep(ro,['closes_at']),deep(ro,['next_supply_at'])] if isinstance(v,int) and v>=now]
 nxt=min(times) if times else None
 if nxt is None:errors.append('next_supply_at unavailable or stale')
 storage=deep(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=deep(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum']); sp=deep(inv,['storage_per_day_bps','storage_bps']); hold=deep(inv,['goods_hold_seconds','hold_seconds'])
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp)]:
  if not isinstance(v,int) or v<0:errors.append(z+' unavailable')
 if not isinstance(hold,int) or hold<1:errors.append('rules.goods_hold_seconds unavailable')
 launch={'capital_credits':deep(inv,['start']),'acquired_units':lnum('acquired_units'),'spent_credits':lnum('spent_credits')}
 for z,v in launch.items():
  if not isinstance(v,int) or v<0:errors.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':de,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]},'launch':launch}
 Path('state/shop').mkdir(parents=True,exist_ok=True);Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False));Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
