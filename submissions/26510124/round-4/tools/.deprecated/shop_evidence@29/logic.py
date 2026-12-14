import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
  except Exception as ex:
   raw[name]={'error':str(ex)}; errors.append(name+':'+str(ex))
 def num(x,keys):
  if isinstance(x,dict):
   for key in keys:
    v=x.get(key)
    if isinstance(v,bool): continue
    if isinstance(v,int): return v
    if isinstance(v,float) and v.is_integer(): return int(v)
    if isinstance(v,str):
     try:return int(v.strip())
     except ValueError: pass
   for v in x.values():
    q=num(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=num(v,keys)
    if q is not None:return q
  return None
 def d(x): return x if isinstance(x,dict) else {}
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rest=d(raw.get('restock'))
 sources=[ch,inv,rest,raw.get('prices'),raw.get('forum')]
 credit=num(ch,['credit_wei']); balance=num(inv,['balance','balance_credits','credits']); network=num(ch,['network_fee_credits'])
 money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*network if credit is not None and network is not None else None,'pending_outgoing_wei':0}
 for key,v in money.items():
  if v is None: errors.append('money.'+key+' unavailable')
 fees={'seller_bps':num(ch,['market_fee_bps','seller_bps']),'seller_fixed':network,'buyer_bps':num(sources,['buyer_bps','buyer_fee_bps','buyer_market_fee_bps']),'buyer_fixed':num(sources,['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for key,v in fees.items():
  if v is None or v<0: errors.append('fees.'+key+' unavailable')
 cat=raw.get('catalog'); items=cat.get('skus',cat.get('items',cat)) if isinstance(cat,dict) else cat
 if isinstance(items,dict): items=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in items.items()]
 if not isinstance(items,list): items=[]; errors.append('catalog invalid')
 catalog={}
 for x in items:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 units=inv.get('units')
 if not isinstance(units,list): units=[]; errors.append('units invalid')
 units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
 dm=raw.get('demand'); signals=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else []
 if not isinstance(signals,list): signals=[]; errors.append('demand invalid')
 storage=num(sources,['storage_due_credits','storage_due','unpaid_storage','storage_charges_due','storage_due_total','accrued_storage_credits']); forum=num(sources,['forum_due_credits','forum_due','unpaid_forum','forum_charges_due','forum_due_total','accrued_forum_credits'])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':num(sources,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':num(sources,['goods_hold_seconds','hold_seconds','goods_ttl_seconds'])}
 for key,v in rules.items():
  if v is None or (key=='storage_per_day_bps' and v<0) or (key=='goods_hold_seconds' and v<1): errors.append('rules.'+key+' unavailable')
 nxt=num(rest,['next_supply_at','next_open_at'])
 if nxt is None:
  op=num(rest,['opens_at'])
  if op is not None and op>now: nxt=op
 if nxt is None: errors.append('next_supply_at unavailable')
 e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':{'capital_credits':num(inv,['start','initial_capital']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
