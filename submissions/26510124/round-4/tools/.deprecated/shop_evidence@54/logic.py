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
 p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
 local={}
 for fn in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json']:
  try: local[fn]=json.loads((p/fn).read_text())
  except Exception: local[fn]={}
 (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'local':local,'errors':errors},ensure_ascii=False),encoding='utf-8')
 def integer(x,key):
  v=x.get(key) if isinstance(x,dict) else None
  return v if isinstance(v,int) and not isinstance(v,bool) and v>=0 else None
 def localint(keys):
  for obj in local.values():
   if isinstance(obj,dict):
    for key in keys:
     v=integer(obj,key)
     if v is not None:return v
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 if not isinstance(inv,dict): inv={}
 ir=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
 balance=localint(['balance_wei'])
 money={'credit_wei':integer(ch,'credit_wei'),'balance_wei':balance,'gas_reserve_wei':localint(['gas_reserve_wei']),'pending_outgoing_wei':localint(['pending_outgoing_wei'])}
 for z,v in money.items():
  if v is None: errors.append('money.'+z+' unavailable')
 fees={'seller_bps':integer(ch,'market_fee_bps'),'seller_fixed':integer(ch,'network_fee_credits'),'buyer_bps':localint(['buyer_bps']),'buyer_fixed':localint(['buyer_fixed'])}
 for z,v in fees.items():
  if v is None: errors.append('fees.'+z+' unavailable')
 ca=raw.get('catalog'); ca=ca if isinstance(ca,list) else (ca.get('items',[]) if isinstance(ca,dict) else [])
 catalog={}
 for x in ca:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if z in x}
 if not catalog: errors.append('catalog invalid or empty')
 us=inv.get('units') if isinstance(inv.get('units'),list) else None
 if us is None: errors.append('inventory.units unavailable'); us=[]
 units=[]
 for x in us:
  if isinstance(x,dict):
   y=dict(x); y.setdefault('id',y.get('unit')); units.append(y)
 ds=raw.get('demand'); ds=ds if isinstance(ds,list) else (ds.get('signals',[]) if isinstance(ds,dict) else None)
 if ds is None: errors.append('demand invalid'); ds=[]
 op=integer(rest,'opens_at'); cl=integer(rest,'closes_at'); nxt=op if op is not None and op>=now else None
 if nxt is None: errors.append('next_supply_at unavailable or stale')
 storage=integer(ir,'storage_due_credits'); forum=localint(['forum_due_credits']); sp=integer(ir,'storage_per_day_bps'); hold=integer(ir,'goods_hold_seconds')
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None or (z.endswith('goods_hold_seconds') and v<1): errors.append(z+' unavailable')
 launch={'capital_credits':integer(inv,'start'),'acquired_units':localint(['acquired_units']),'spent_credits':localint(['spent_credits'])}
 for z,v in launch.items():
  if v is None: errors.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':ds,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
