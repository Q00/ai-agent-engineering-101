import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errs=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; errs.append(n+' unavailable')
 p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
 local={}
 for fn in ('balance.json','state.json','intents.json','purchase_intents.json','refunds.json'):
  try: local[fn]=json.loads((p/fn).read_text())
  except Exception: local[fn]={}
 (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'local':local,'errors':errs},ensure_ascii=False),encoding='utf-8')
 def n(x,key):
  v=x.get(key) if isinstance(x,dict) else None
  return v if isinstance(v,int) and not isinstance(v,bool) and v>=0 else None
 def find(keys):
  for o in local.values():
   if isinstance(o,dict):
    for z in keys:
     v=n(o,z)
     if v is not None:return v
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); win=raw.get('restock',{})
 if not isinstance(inv,dict): inv={}
 rr=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
 cw=n(ch,'credit_wei'); bal=n(inv,'balance')
 # inventory balance is credits; convert only with verified chain unit
 bw=bal*cw if bal is not None and cw is not None else find(['balance_wei'])
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':find(['gas_reserve_wei']),'pending_outgoing_wei':find(['pending_outgoing_wei'])}
 for z,v in money.items():
  if v is None: errs.append('money.'+z+' unavailable')
 fees={'seller_bps':n(ch,'market_fee_bps'),'seller_fixed':n(ch,'network_fee_credits'),'buyer_bps':find(['buyer_bps']),'buyer_fixed':find(['buyer_fixed'])}
 for z,v in fees.items():
  if v is None: errs.append('fees.'+z+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else (c.get('items',[]) if isinstance(c,dict) else [])
 cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 if not cat: errs.append('catalog invalid or empty')
 units=inv.get('units') if isinstance(inv.get('units'),list) else []
 if not isinstance(inv.get('units'),list): errs.append('inventory.units unavailable')
 units=[dict(x,**({'id':x.get('unit')} if 'id' not in x else {})) for x in units if isinstance(x,dict)]
 d=raw.get('demand'); dem=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 if not isinstance(d,list) and not isinstance(d,dict): errs.append('demand invalid')
 op=n(win,'opens_at'); nxt=op if op is not None and op>=now else None
 if nxt is None: errs.append('next_supply_at unavailable or stale')
 storage=n(inv,'storage_due_credits');
 if storage is None: storage=n(rr,'storage_due_credits')
 forum=find(['forum_due_credits']); sp=n(inv,'storage_per_day_bps'); hold=n(inv,'goods_hold_seconds')
 for z,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None or (z.endswith('goods_hold_seconds') and v<1): errs.append(z+' unavailable')
 launch={'capital_credits':n(inv,'start'),'acquired_units':find(['acquired_units']),'spent_credits':find(['spent_credits'])}
 for z,v in launch.items():
  if v is None: errs.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'demand_signals':dem,'sales':[],'service':{'checked_at':now,'unresolved':errs},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'ok':not errs,'errors':errs,'catalog_count':len(cat),'unit_count':len(units)}
