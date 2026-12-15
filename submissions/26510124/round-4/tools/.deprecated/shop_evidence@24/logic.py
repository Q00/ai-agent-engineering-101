import json,time,httpx
from pathlib import Path

def run(a,k):
 base=k.market; now=int(time.time()); raw={}; errors=[]
 for n,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 def integer(v):
  if isinstance(v,bool): return None
  if isinstance(v,int): return v
  if isinstance(v,float) and v.is_integer(): return int(v)
  if isinstance(v,str) and v.strip().lstrip('-').isdigit(): return int(v.strip())
  return None
 def find(x,keys):
  if isinstance(x,dict):
   for z in keys:
    q=integer(x.get(z))
    if q is not None:return q
   for v in x.values():
    q=find(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=find(v,keys)
    if q is not None:return q
  return None
 def asdict(x): return x if isinstance(x,dict) else {}
 ch=asdict(raw.get('chain')); inv=asdict(raw.get('inventory')); rs=asdict(raw.get('restock'))
 credit=find(ch,['credit_wei']); balance=find(inv,['balance','balance_credits','credits']); net=find(ch,['network_fee_credits'])
 money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*net if credit is not None and net is not None else None,'pending_outgoing_wei':0}
 for z,v in money.items():
  if v is None: errors.append('money.'+z+' unavailable')
 fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':net,'buyer_bps':find(raw.get('prices'),['buyer_bps','buyer_fee_bps','buyer_market_fee_bps']),'buyer_fixed':find(raw.get('prices'),['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for z,v in fees.items():
  if v is None or v<0: errors.append('fees.'+z+' unavailable')
 c=raw.get('catalog'); arr=c.get('skus',c.get('items',c)) if isinstance(c,dict) else c
 if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
 if not isinstance(arr,list): errors.append('catalog invalid'); arr=[]
 catalog={}
 for x in arr:
  if isinstance(x,dict) and x.get('sku') is not None:
   catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 units=inv.get('units')
 if not isinstance(units,list): errors.append('units invalid'); units=[]
 units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
 d=raw.get('demand'); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
 storage=find([inv,raw.get('prices'),rs],['storage_due_credits','storage_due','storage_charges_due','unpaid_storage'])
 forum=find([raw.get('forum'),inv,rs],['forum_due_credits','forum_due','forum_charges_due','unpaid_forum'])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':find(rs,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':find(rs,['goods_hold_seconds','hold_seconds','goods_ttl_seconds'])}
 for z,v in rules.items():
  if v is None or (z=='storage_per_day_bps' and v<0) or (z=='goods_hold_seconds' and v<1): errors.append('rules.'+z+' unavailable')
 op=find(rs,['next_supply_at','opens_at']); nxt=op if op is not None and (rs.get('open') is True or op>now) else None
 if nxt is None: errors.append('next_supply_at unavailable')
 purchases={}
 try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
 except Exception: pass
 launch={'capital_credits':find(inv,['start','initial_capital']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
