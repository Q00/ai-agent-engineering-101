import json,time,httpx
from pathlib import Path

def iv(o,k,pos=False):
 v=o.get(k) if isinstance(o,dict) else None
 if isinstance(v,bool) or not isinstance(v,int) or (pos and v<=0) or (not pos and v<0): return None
 return v

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,path,auth in specs:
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
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{}); forum=raw.get('forum',{})
 if not isinstance(inv,dict): inv={}
 def localnum(key):
  for o in local.values():
   if isinstance(o,dict):
    v=iv(o,key)
    if v is not None:return v
  return None
 bal=localnum('balance_wei'); gas=localnum('gas_reserve_wei'); pend=localnum('pending_outgoing_wei')
 money={'credit_wei':iv(ch,'credit_wei',True),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pend}
 for n,v in money.items():
  if v is None: errs.append('money.'+n+' unavailable')
 fees={'seller_bps':iv(ch,'market_fee_bps'),'seller_fixed':iv(ch,'network_fee_credits'),'buyer_bps':localnum('buyer_bps'),'buyer_fixed':localnum('buyer_fixed')}
 for n,v in fees.items():
  if v is None: errs.append('fees.'+n+' unavailable')
 cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else (cr.get('items',[]) if isinstance(cr,dict) else [])
 catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 if not catalog: errs.append('catalog invalid or empty')
 us=inv.get('units'); units=[] if not isinstance(us,list) else [dict(x,id=x.get('id',x.get('unit'))) for x in us if isinstance(x,dict)]
 if not isinstance(us,list): errs.append('inventory.units unavailable')
 d=raw.get('demand'); demand=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 if not isinstance(d,(list,dict)): errs.append('demand invalid')
 nxt=iv(rest,'opens_at',True)
 if nxt is None or nxt<now: nxt=None; errs.append('next_supply_at unavailable or stale')
 def pick(key):
  for o in (inv,inv.get('restock',{}) if isinstance(inv.get('restock'),dict) else {},forum):
   v=iv(o,key)
   if v is not None:return v
  return None
 storage=pick('storage_due_credits'); fdue=pick('forum_due_credits'); sp=pick('storage_per_day_bps'); hold=pick('goods_hold_seconds')
 for n,v in [('storage_due_credits',storage),('forum_due_credits',fdue),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None or (n.endswith('goods_hold_seconds') and v<1): errs.append(n+' unavailable')
 launch={'capital_credits':iv(inv,'start'),'acquired_units':localnum('acquired_units'),'spent_credits':localnum('spent_credits')}
 for n,v in launch.items():
  if v is None: errs.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':fdue,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errs},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'ok':not errs,'errors':errs,'catalog_count':len(catalog),'unit_count':len(units)}
