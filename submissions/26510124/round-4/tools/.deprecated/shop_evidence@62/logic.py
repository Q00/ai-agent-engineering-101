import json,time,httpx
from pathlib import Path

def integer(v,positive=False):
 return isinstance(v,int) and not isinstance(v,bool) and (v>0 if positive else v>=0)

def pick(objs,keys):
 for o in objs:
  if isinstance(o,dict):
   for key in keys:
    v=o.get(key)
    if integer(v): return v
 return None

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 calls=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in calls:
  try:
   headers={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=headers,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 local={}
 for fn in ('balance.json','state.json','intents.json','purchase_intents.json','refunds.json'):
  try: local[fn]=json.loads((p/fn).read_text())
  except Exception: local[fn]={}
 inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
 chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
 rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 sources=[inv,inv.get('restock'),chain,rest,raw.get('forum')]+list(local.values())
 money={'credit_wei':chain.get('credit_wei') if integer(chain.get('credit_wei'),True) else None,'balance_wei':pick(local.values(),['balance_wei']),'gas_reserve_wei':pick(local.values(),['gas_reserve_wei']),'pending_outgoing_wei':pick(local.values(),['pending_outgoing_wei'])}
 for key,val in money.items():
  if val is None: errors.append('money.'+key+' unavailable')
 fees={'seller_bps':chain.get('market_fee_bps') if integer(chain.get('market_fee_bps')) else None,'seller_fixed':chain.get('network_fee_credits') if integer(chain.get('network_fee_credits')) else None,'buyer_bps':pick(local.values(),['buyer_bps']),'buyer_fixed':pick(local.values(),['buyer_fixed'])}
 for key,val in fees.items():
  if val is None: errors.append('fees.'+key+' unavailable')
 catalog_raw=raw.get('catalog'); rows=catalog_raw if isinstance(catalog_raw,list) else (catalog_raw.get('items',[]) if isinstance(catalog_raw,dict) else [])
 catalog={}
 for row in rows:
  if isinstance(row,dict) and row.get('sku') is not None: catalog[str(row['sku'])]={key:row[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in row}
 if not catalog: errors.append('catalog invalid or empty')
 raw_units=inv.get('units'); units=[]
 if isinstance(raw_units,list):
  for row in raw_units:
   if isinstance(row,dict):
    unit=dict(row); unit['id']=row.get('unit',row.get('id')); units.append(unit)
 else: errors.append('inventory.units unavailable')
 demand=raw.get('demand'); demand=demand if isinstance(demand,list) else (demand.get('signals',demand.get('events',[])) if isinstance(demand,dict) else [])
 if not isinstance(raw.get('demand'),(list,dict)): errors.append('demand invalid')
 next_supply=rest.get('opens_at') if integer(rest.get('opens_at'),True) and rest.get('opens_at')>=now else None
 if next_supply is None: errors.append('next_supply_at unavailable or stale')
 storage=pick(sources,['storage_due_credits']); forum_due=pick(sources,['forum_due_credits']); storage_rate=pick(sources,['storage_per_day_bps']); hold=pick(sources,['goods_hold_seconds'])
 for key,val in [('storage_due_credits',storage),('forum_due_credits',forum_due),('rules.storage_per_day_bps',storage_rate),('rules.goods_hold_seconds',hold)]:
  if val is None or (key.endswith('goods_hold_seconds') and val<1): errors.append(key+' unavailable')
 launch={'capital_credits':inv.get('start') if integer(inv.get('start')) else None,'acquired_units':pick(local.values(),['acquired_units']),'spent_credits':pick(local.values(),['spent_credits'])}
 for key,val in launch.items():
  if val is None: errors.append('launch.'+key+' unavailable')
 evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_rate,'goods_hold_seconds':hold},'next_supply_at':next_supply,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'local':local,'errors':errors},ensure_ascii=False),encoding='utf-8')
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units),'raw_file':'state/shop/evidence_raw.json'}
