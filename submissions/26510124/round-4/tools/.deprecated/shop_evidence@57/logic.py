import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)}; errs.append(name+' unavailable')
 p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True); local={}
 for fn in ('balance.json','state.json','intents.json','purchase_intents.json','refunds.json'):
  try: local[fn]=json.loads((p/fn).read_text())
  except Exception: local[fn]={}
 (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'local':local,'errors':errs},ensure_ascii=False),encoding='utf-8')
 def integer(x,key,positive=False):
  v=x.get(key) if isinstance(x,dict) else None
  return v if isinstance(v,int) and not isinstance(v,bool) and (v>0 if positive else v>=0) else None
 def localval(keys):
  for o in local.values():
   if isinstance(o,dict):
    for key in keys:
     v=integer(o,key)
     if v is not None:return v
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); win=raw.get('restock',{}); forum=raw.get('forum',{})
 if not isinstance(inv,dict): inv={}
 ir=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
 cw=integer(ch,'credit_wei',True); credits=integer(inv,'balance')
 bw=localval(['balance_wei'])
 if bw is None and credits is not None and cw is not None:bw=credits*cw
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':localval(['gas_reserve_wei']),'pending_outgoing_wei':localval(['pending_outgoing_wei'])}
 for z,v in money.items():
  if v is None:errs.append('money.'+z+' unavailable')
 fees={'seller_bps':integer(ch,'market_fee_bps'),'seller_fixed':integer(ch,'network_fee_credits'),'buyer_bps':localval(['buyer_bps']),'buyer_fixed':localval(['buyer_fixed'])}
 for z,v in fees.items():
  if v is None:errs.append('fees.'+z+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else (c.get('items',[]) if isinstance(c,dict) else [])
 cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 if not cat:errs.append('catalog invalid or empty')
 units=inv.get('units') if isinstance(inv.get('units'),list) else None
 if units is None:errs.append('inventory.units unavailable');units=[]
 units=[dict(x,**({'id':x.get('unit')} if 'id' not in x else {})) for x in units if isinstance(x,dict)]
 d=raw.get('demand'); demand=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else None)
 if demand is None:errs.append('demand invalid');demand=[]
 op=integer(win,'opens_at'); close=integer(win,'closes_at'); nxt=op if op is not None and op>=now else None
 if nxt is None:errs.append('next_supply_at unavailable or stale')
 storage=integer(inv,'storage_due_credits')
 if storage is None:storage=integer(ir,'storage_due_credits')
 forum_due=integer(inv,'forum_due_credits')
 if forum_due is None:forum_due=integer(forum,'forum_due_credits')
 sp=integer(inv,'storage_per_day_bps') or integer(ir,'storage_per_day_bps'); hold=integer(inv,'goods_hold_seconds') or integer(ir,'goods_hold_seconds')
 for z,v in (('storage_due_credits',storage),('forum_due_credits',forum_due),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)):
  if v is None or (z.endswith('goods_hold_seconds') and v<1):errs.append(z+' unavailable')
 launch={'capital_credits':integer(inv,'start'),'acquired_units':localval(['acquired_units']),'spent_credits':localval(['spent_credits'])}
 for z,v in launch.items():
  if v is None:errs.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errs},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'ok':not errs,'errors':errs,'catalog_count':len(cat),'unit_count':len(units)}
