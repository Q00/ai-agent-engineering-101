import json,time,httpx
from pathlib import Path

def find(x,keys):
 if isinstance(x,dict):
  for k in keys:
   v=x.get(k)
   if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
  for v in x.values():
   q=find(v,keys)
   if q is not None:return q
 if isinstance(x,list):
  for v in x:
   q=find(v,keys)
   if q is not None:return q
 return None

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; er=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; er.append(n+' unavailable')
 p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
 loc={}
 for f in ('balance.json','state.json','intents.json','purchase_intents.json','refunds.json'):
  try:loc[f]=json.loads((p/f).read_text())
  except Exception:loc[f]={}
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 money={'credit_wei':ch.get('credit_wei') if isinstance(ch.get('credit_wei'),int) and ch.get('credit_wei')>0 else None,'balance_wei':find(loc,'balance_wei'),'gas_reserve_wei':find(loc,'gas_reserve_wei'),'pending_outgoing_wei':find(loc,'pending_outgoing_wei')}
 fees={'seller_bps':ch.get('market_fee_bps') if isinstance(ch.get('market_fee_bps'),int) and ch.get('market_fee_bps')>=0 else None,'seller_fixed':ch.get('network_fee_credits') if isinstance(ch.get('network_fee_credits'),int) and ch.get('network_fee_credits')>=0 else None,'buyer_bps':find(loc,'buyer_bps'),'buyer_fixed':find(loc,'buyer_fixed')}
 for g,o in (('money',money),('fees',fees)):
  for n,v in o.items():
   if v is None:er.append(g+'.'+n+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else (c.get('items',[]) if isinstance(c,dict) else []); cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 if not cat:er.append('catalog invalid or empty')
 units=[]
 if isinstance(inv.get('units'),list):
  for x in inv['units']:
   if isinstance(x,dict):
    y={q:x[q] for q in ('unit','sku','name','kind','cost','grade','expires_at','cert') if q in x};y['id']=x.get('unit');units.append(y)
 else:er.append('inventory.units unavailable')
 d=raw.get('demand');dem=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 if not isinstance(d,(list,dict)):er.append('demand invalid')
 nxt=rest.get('opens_at') if isinstance(rest.get('opens_at'),int) and rest.get('opens_at')>=now else None
 if nxt is None:er.append('next_supply_at unavailable or stale')
 objs=[inv,inv.get('restock'),rest,raw.get('forum')]
 vals={n:find(objs,[n]) for n in ('storage_due_credits','forum_due_credits','storage_per_day_bps','goods_hold_seconds')}
 for n,v in vals.items():
  if v is None or (n=='goods_hold_seconds' and v<1):er.append(n+' unavailable')
 launch={'capital_credits':inv.get('start') if isinstance(inv.get('start'),int) and inv.get('start')>=0 else None,'acquired_units':find(loc,'acquired_units'),'spent_credits':find(loc,'spent_credits')}
 for n,v in launch.items():
  if v is None:er.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':vals['storage_due_credits'],'forum_due_credits':vals['forum_due_credits'],'rules':{'storage_per_day_bps':vals['storage_per_day_bps'],'goods_hold_seconds':vals['goods_hold_seconds']},'next_supply_at':nxt,'catalog':cat,'units':units,'demand_signals':dem,'sales':[],'service':{'checked_at':now,'unresolved':er},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8');(p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'local':loc,'errors':er},ensure_ascii=False),encoding='utf8')
 return {'ok':not er,'errors':er,'catalog_count':len(cat),'unit_count':len(units),'raw_file':'state/shop/evidence_raw.json'}
