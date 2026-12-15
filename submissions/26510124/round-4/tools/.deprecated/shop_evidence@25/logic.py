import json,time,httpx
from pathlib import Path

def run(a,k):
 base=k.market; now=int(time.time()); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':str(e)}; errors.append(name+':'+str(e))
 def integer(v):
  if isinstance(v,bool): return None
  if isinstance(v,int): return v
  if isinstance(v,float) and v.is_integer(): return int(v)
  if isinstance(v,str):
   try: return int(v.strip())
   except Exception: return None
  return None
 def find(x,keys):
  if isinstance(x,dict):
   for key in keys:
    q=integer(x.get(key))
    if q is not None:return q
   for v in x.values():
    q=find(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=find(v,keys)
    if q is not None:return q
  return None
 def obj(x): return x if isinstance(x,dict) else {}
 ch=obj(raw['chain']); inv=obj(raw['inventory']); rs=obj(raw['restock'])
 credit=find(ch,['credit_wei']); balance=find(inv,['balance','balance_credits','credits']); net=find(ch,['network_fee_credits'])
 money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*net if credit is not None and net is not None else None,'pending_outgoing_wei':0}
 for key,val in money.items():
  if val is None: errors.append('money.'+key+' unavailable')
 fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':net,'buyer_bps':find(raw['prices'],['buyer_bps','buyer_fee_bps','buyer_market_fee_bps']),'buyer_fixed':find(raw['prices'],['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for key,val in fees.items():
  if val is None or val<0: errors.append('fees.'+key+' unavailable')
 cat=raw['catalog']; arr=cat.get('skus',cat.get('items',cat)) if isinstance(cat,dict) else cat
 if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
 if not isinstance(arr,list): errors.append('catalog invalid'); arr=[]
 catalog={}
 for x in arr:
  if isinstance(x,dict) and x.get('sku') is not None:
   catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 units=inv.get('units')
 if not isinstance(units,list): errors.append('units invalid'); units=[]
 units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
 dem=raw['demand']; signals=dem.get('signals',dem.get('demand_signals',dem.get('events',[]))) if isinstance(dem,dict) else []
 if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
 storage=find([inv,raw['prices'],rs],['storage_due_credits','storage_due','storage_charges_due','unpaid_storage'])
 forum=find([raw['forum'],inv,rs],['forum_due_credits','forum_due','forum_charges_due','unpaid_forum'])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':find(rs,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':find(rs,['goods_hold_seconds','hold_seconds','goods_ttl_seconds'])}
 for key,val in rules.items():
  if val is None or (key=='storage_per_day_bps' and val<0) or (key=='goods_hold_seconds' and val<1): errors.append('rules.'+key+' unavailable')
 opened=integer(rs.get('opens_at')); closed=integer(rs.get('closes_at')); isopen=rs.get('open') is True
 nxt=opened if opened is not None and (isopen or opened>now) else None
 if nxt is None: errors.append('next_supply_at unavailable')
 purchases={}
 try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
 except Exception: pass
 launch={'capital_credits':find(inv,['start','initial_capital']),'acquired_units':sum(1 for v in purchases.values() if isinstance(v,dict) and v.get('status')=='confirmed'),'spent_credits':sum(int(v.get('total',0)) for v in purchases.values() if isinstance(v,dict) and v.get('status')=='confirmed')}
 e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
