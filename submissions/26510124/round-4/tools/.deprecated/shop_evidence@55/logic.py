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
 def iv(x,key):
  v=x.get(key) if isinstance(x,dict) else None
  return v if isinstance(v,int) and not isinstance(v,bool) and v>=0 else None
 def li(keys):
  for o in local.values():
   for z in keys:
    v=iv(o,z)
    if v is not None:return v
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 if not isinstance(inv,dict): inv={}
 ir=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
 bal=li(['balance_wei'])
 money={'credit_wei':iv(ch,'credit_wei'),'balance_wei':bal,'gas_reserve_wei':li(['gas_reserve_wei']),'pending_outgoing_wei':li(['pending_outgoing_wei'])}
 for z,v in money.items():
  if v is None: errors.append('money.'+z+' unavailable')
 fees={'seller_bps':iv(ch,'market_fee_bps'),'seller_fixed':iv(ch,'network_fee_credits'),'buyer_bps':li(['buyer_bps']),'buyer_fixed':li(['buyer_fixed'])}
 for z,v in fees.items():
  if v is None: errors.append('fees.'+z+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else (c.get('items',[]) if isinstance(c,dict) else [])
 catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:
   catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 if not catalog: errors.append('catalog invalid or empty')
 units=inv.get('units') if isinstance(inv.get('units'),list) else None
 if units is None: errors.append('inventory.units unavailable'); units=[]
 units=[dict(x,**({'id':x.get('unit')} if 'id' not in x else {})) for x in units if isinstance(x,dict)]
 d=raw.get('demand'); demand=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else None)
 if demand is None: errors.append('demand invalid'); demand=[]
 op=iv(rest,'opens_at'); cl=iv(rest,'closes_at'); nxt=op if op is not None and op>=now else None
 if nxt is None: errors.append('next_supply_at unavailable or stale')
 storage=iv(ir,'storage_due_credits'); forum=li(['forum_due_credits']); sp=iv(ir,'storage_per_day_bps'); hold=iv(ir,'goods_hold_seconds')
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None or (z.endswith('goods_hold_seconds') and v<1): errors.append(z+' unavailable')
 launch={'capital_credits':iv(inv,'start'),'acquired_units':li(['acquired_units']),'spent_credits':li(['spent_credits'])}
 for z,v in launch.items():
  if v is None: errors.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
