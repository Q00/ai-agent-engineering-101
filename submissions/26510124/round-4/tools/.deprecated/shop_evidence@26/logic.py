import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 def ints(x,ks):
  if isinstance(x,dict):
   for z in ks:
    v=x.get(z)
    if isinstance(v,bool): continue
    if isinstance(v,int): return v
    if isinstance(v,str):
     try:return int(v)
     except:pass
   for v in x.values():
    q=ints(v,ks)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=ints(v,ks)
    if q is not None:return q
  return None
 def d(x): return x if isinstance(x,dict) else {}
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rs=d(raw.get('restock')); pr=raw.get('prices')
 credit=ints(ch,['credit_wei']); bal=ints(inv,['balance','balance_credits','credits']); fee=ints(ch,['network_fee_credits'])
 money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':credit*fee if credit is not None and fee is not None else None,'pending_outgoing_wei':0}
 for z,v in money.items():
  if v is None: errors.append('money.'+z+' unavailable')
 fees={'seller_bps':ints(ch,['market_fee_bps']),'seller_fixed':fee,'buyer_bps':ints(pr,['buyer_bps','buyer_fee_bps','buyer_market_fee_bps']),'buyer_fixed':ints(pr,['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for z,v in fees.items():
  if v is None or v<0: errors.append('fees.'+z+' unavailable')
 cat=raw.get('catalog'); arr=cat.get('skus',cat.get('items',cat)) if isinstance(cat,dict) else cat
 if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in arr.items()]
 if not isinstance(arr,list): arr=[]; errors.append('catalog invalid')
 catalog={}
 for x in arr:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 units=inv.get('units')
 if not isinstance(units,list): units=[]; errors.append('units invalid')
 units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
 dem=raw.get('demand'); sig=dem.get('signals',dem.get('demand_signals',dem.get('events',[]))) if isinstance(dem,dict) else []
 if not isinstance(sig,list): sig=[]; errors.append('demand invalid')
 storage=ints([inv,rs,pr],['storage_due_credits','storage_due','unpaid_storage','storage_charges_due']); forum=ints([inv,rs,raw.get('forum')],['forum_due_credits','forum_due','unpaid_forum','forum_charges_due'])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':ints(rs,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':ints(rs,['goods_hold_seconds','hold_seconds','goods_ttl_seconds'])}
 for z,v in rules.items():
  if v is None or (z=='goods_hold_seconds' and v<1) or (z=='storage_per_day_bps' and v<0): errors.append('rules.'+z+' unavailable')
 op=rs.get('opens_at') if isinstance(rs,dict) else None
 try: op=int(op)
 except: op=None
 nxt=op if op is not None and op>now else None
 if nxt is None: errors.append('next_supply_at unavailable')
 e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':{'capital_credits':ints(inv,['start','initial_capital']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
