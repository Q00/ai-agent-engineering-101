import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False),encoding='utf-8')
 def find(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
   for v in x.values():
    q=find(v,keys)
    if q is not None:return q
  return None
 def arr(x,keys):
  if isinstance(x,list):return x
  if isinstance(x,dict):
   for z in keys:
    if isinstance(x.get(z),list):return x[z]
  return None
 def local(names,keys):
  for fn in names:
   try:
    q=find(json.loads(Path('state/shop/'+fn).read_text()),keys)
    if q is not None:return q
   except Exception:pass
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 money={'credit_wei':find(ch,['credit_wei']),'balance_wei':local(['balance.json'],['balance_wei']),'gas_reserve_wei':local(['balance.json','state.json'],['gas_reserve_wei']),'pending_outgoing_wei':local(['balance.json','state.json','intents.json','purchase_intents.json','refunds.json'],['pending_outgoing_wei'])}
 for z,v in money.items():
  if v is None:errors.append('money.'+z+' unavailable')
 fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':find(ch,['network_fee_credits']),'buyer_bps':local(['state.json','observed.json'],['buyer_bps']),'buyer_fixed':local(['state.json','observed.json'],['buyer_fixed'])}
 for z,v in fees.items():
  if v is None:errors.append('fees.'+z+' unavailable')
 ca=arr(raw.get('catalog'),['skus','items','catalog']) or []; catalog={}
 for x in ca:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 if not catalog:errors.append('catalog invalid or empty')
 us=arr(inv,['units'])
 if us is None:errors.append('inventory.units unavailable');us=[]
 units=[]
 for x in us:
  if isinstance(x,dict):
   y=dict(x);y.setdefault('id',y.get('unit'));units.append(y)
 ds=arr(raw.get('demand'),['signals','demand_signals','events'])
 if ds is None:errors.append('demand invalid');ds=[]
 op=find(rest,['opens_at']);cl=find(rest,['closes_at']);nxt=op if op is not None and op>=now else None
 if nxt is None:errors.append('next_supply_at unavailable or stale')
 rr=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
 storage=find(rr,['storage_due_credits','storage_due']);forum=local(['state.json','observed.json'],['forum_due_credits'])
 sp=find(rr,['storage_per_day_bps']);hold=find(rr,['goods_hold_seconds'])
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None or (z.endswith('goods_hold_seconds') and v<1):errors.append(z+' unavailable')
 launch={'capital_credits':find(inv,['start']),'acquired_units':local(['state.json','purchase_intents.json'],['acquired_units']),'spent_credits':local(['state.json','purchase_intents.json'],['spent_credits'])}
 for z,v in launch.items():
  if v is None:errors.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':ds,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
