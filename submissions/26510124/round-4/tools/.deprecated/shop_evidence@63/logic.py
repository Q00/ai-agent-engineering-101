import json,time,httpx
from pathlib import Path

def ints(x,k):
 if isinstance(x,dict):
  v=x.get(k)
  if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
  for z in x.values():
   q=ints(z,k)
   if q is not None:return q
 if isinstance(x,list):
  for z in x:
   q=ints(z,k)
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
 for f in ['balance.json','state.json','intents.json','purchase_intents.json','refunds.json']:
  try:loc[f]=json.loads((p/f).read_text())
  except Exception:loc[f]={}
 inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 allx=[inv,ch,rest,raw.get('forum')]+list(loc.values())
 money={'credit_wei':ch.get('credit_wei') if isinstance(ch.get('credit_wei'),int) and ch.get('credit_wei')>0 else None,'balance_wei':ints(loc,'balance_wei'),'gas_reserve_wei':ints(loc,'gas_reserve_wei'),'pending_outgoing_wei':ints(loc,'pending_outgoing_wei')}
 fees={'seller_bps':ch.get('market_fee_bps') if isinstance(ch.get('market_fee_bps'),int) else None,'seller_fixed':ch.get('network_fee_credits') if isinstance(ch.get('network_fee_credits'),int) else None,'buyer_bps':ints(loc,'buyer_bps'),'buyer_fixed':ints(loc,'buyer_fixed')}
 for group,obj in [('money',money),('fees',fees)]:
  for n,v in obj.items():
   if v is None:er.append(group+'.'+n+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else (c.get('items',[]) if isinstance(c,dict) else []); cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={q:x[q] for q in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if q in x}
 if not cat:er.append('catalog invalid or empty')
 us=inv.get('units'); units=[]
 if isinstance(us,list):
  for x in us:
   if isinstance(x,dict):
    y=dict(x);y['id']=x.get('unit',x.get('id'));units.append(y)
 else:er.append('inventory.units unavailable')
 d=raw.get('demand'); dem=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 if not isinstance(d,(list,dict)):er.append('demand invalid')
 nxt=rest.get('opens_at') if isinstance(rest.get('opens_at'),int) and rest.get('opens_at')>=now else None
 if nxt is None:er.append('next_supply_at unavailable or stale')
 vals=[inv,inv.get('restock') if isinstance(inv.get('restock'),dict) else {},raw.get('forum')]
 storage=next((ints(x,'storage_due_credits') for x in vals if ints(x,'storage_due_credits') is not None),None); forum=next((ints(x,'forum_due_credits') for x in vals if ints(x,'forum_due_credits') is not None),None); rate=next((ints(x,'storage_per_day_bps') for x in vals if ints(x,'storage_per_day_bps') is not None),None); hold=next((ints(x,'goods_hold_seconds') for x in vals if ints(x,'goods_hold_seconds') is not None),None)
 for n,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',rate),('rules.goods_hold_seconds',hold)]:
  if v is None or (n.endswith('goods_hold_seconds') and v<1):er.append(n+' unavailable')
 launch={'capital_credits':inv.get('start') if isinstance(inv.get('start'),int) else None,'acquired_units':ints(loc,'acquired_units'),'spent_credits':ints(loc,'spent_credits')}
 for n,v in launch.items():
  if v is None:er.append('launch.'+n+' unavailable')
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':rate,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'demand_signals':dem,'sales':[],'service':{'checked_at':now,'unresolved':er},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8');(p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'local':loc,'errors':er},ensure_ascii=False),encoding='utf8')
 return {'ok':not er,'errors':er,'catalog_count':len(cat),'unit_count':len(units),'raw_file':'state/shop/evidence_raw.json'}
