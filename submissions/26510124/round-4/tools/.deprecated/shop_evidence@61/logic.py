import json,time,httpx
from pathlib import Path

def num(x): return isinstance(x,int) and not isinstance(x,bool) and x>=0

def find(objs,keys):
 for o in objs:
  if isinstance(o,dict):
   for k in keys:
    v=o.get(k)
    if num(v): return v
 return None

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e:
   raw[n]={'error':type(e).__name__+': '+str(e)}; errs.append(n+' unavailable')
 p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 local={}
 for fn in ('balance.json','state.json','intents.json','purchase_intents.json','refunds.json'):
  try: local[fn]=json.loads((p/fn).read_text())
  except Exception: local[fn]={}
 inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
 rr=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 nested=[inv,inv.get('restock'),ch,rr,raw.get('forum')]+list(local.values())
 money={'credit_wei':ch.get('credit_wei') if num(ch.get('credit_wei')) and ch.get('credit_wei')>0 else None,'balance_wei':find(local.values(),['balance_wei']),'gas_reserve_wei':find(local.values(),['gas_reserve_wei']),'pending_outgoing_wei':find(local.values(),['pending_outgoing_wei'])}
 for n,v in money.items():
  if v is None: errs.append('money.'+n+' unavailable')
 fees={'seller_bps':ch.get('market_fee_bps') if num(ch.get('market_fee_bps')) else None,'seller_fixed':ch.get('network_fee_credits') if num(ch.get('network_fee_credits')) else None,'buyer_bps':find(local.values(),['buyer_bps']),'buyer_fixed':find(local.values(),['buyer_fixed'])}
 for n,v in fees.items():
  if v is None: errs.append('fees.'+n+' unavailable')
 cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else (cr.get('items',[]) if isinstance(cr,dict) else [])
 catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 if not catalog: errs.append('catalog invalid or empty')
 us=inv.get('units'); units=[]
 if isinstance(us,list):
  for x in us:
   if isinstance(x,dict): units.append(dict(x,id=x.get('unit',x.get('id'))))
 else: errs.append('inventory.units unavailable')
 d=raw.get('demand'); demand=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 if not isinstance(d,(list,dict)): errs.append('demand invalid')
 nxt=rr.get('opens_at') if num(rr.get('opens_at')) and rr.get('opens_at')>=now else None
 if nxt is None: errs.append('next_supply_at unavailable or stale')
 storage=find([inv,inv.get('restock')],['storage_due_credits']); fdue=find([inv,inv.get('restock'),raw.get('forum')],['forum_due_credits']); sp=find([inv,inv.get('restock')],['storage_per_day_bps']); hold=find([inv,inv.get('restock')],['goods_hold_seconds'])
 for n,v in [('storage_due_credits',storage),('forum_due_credits',fdue),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
  if v is None or (n.endswith('goods_hold_seconds') and v<1): errs.append(n+' unavailable')
 launch={'capital_credits':inv.get('start') if num(inv.get('start')) else None,'acquired_units':find(local.values(),['acquired_units']),'spent_credits':find(local.values(),['spent_credits'])}
 for n,v in launch.items():
  if v is None: errs.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':fdue,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errs},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'local':local,'errors':errs},ensure_ascii=False),encoding='utf-8')
 return {'ok':not errs,'errors':errs,'catalog_count':len(catalog),'unit_count':len(units),'raw_file':'state/shop/evidence_raw.json'}
