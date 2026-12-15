import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
 def find(x,keys):
  if isinstance(x,dict):
   for key in keys:
    v=x.get(key)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    z=find(v,keys)
    if z is not None:return z
  elif isinstance(x,list):
   for v in x:
    z=find(v,keys)
    if z is not None:return z
  return None
 def future(x,keys):
  vals=[]
  def walk(v):
   if isinstance(v,dict):
    for key in keys:
     z=v.get(key)
     if isinstance(z,(int,float)) and not isinstance(z,bool) and int(z)>now: vals.append(int(z))
    for q in v.values(): walk(q)
   elif isinstance(v,list):
    for q in v: walk(q)
  walk(x); return min(vals) if vals else None
 def balwei():
  try:
   z=json.loads(Path('state/shop/balance.json').read_text()); v=z.get('balance_wei')
   return v if isinstance(v,int) and v>=0 else None
  except Exception:return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 credit=find(ch,['credit_wei']); net=find(ch,['network_fee_credits']); bw=balwei()
 if credit is None: errors.append('money.credit_wei unavailable')
 if net is None: errors.append('seller_fixed unavailable')
 if bw is None: errors.append('money.balance_wei unavailable; run shop_bank_balance')
 gas=credit*net if credit is not None and net is not None else None
 if gas is None: errors.append('money.gas_reserve_wei unavailable')
 fees={'seller_bps':find(ch,['market_fee_bps','seller_bps']),'seller_fixed':net,'buyer_bps':find(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for n,v in fees.items():
  if v is None or v<0: errors.append('fees.'+n+' unavailable')
 ib=find(inv,['balance','balance_credits','credits'])
 if ib is None: errors.append('inventory balance unavailable')
 c=raw.get('catalog'); items=c.get('skus',c.get('items')) if isinstance(c,dict) else c
 if isinstance(items,dict): items=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in items.items()]
 if not isinstance(items,list): items=[]; errors.append('catalog invalid')
 catalog={}
 for x in items:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 units=inv.get('units') if isinstance(inv,dict) else None
 if not isinstance(units,list): units=[]; errors.append('units invalid')
 d=raw.get('demand'); sig=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(sig,list): sig=[]; errors.append('demand invalid')
 storage=find(inv,['storage_due_credits','storage_due','unpaid_storage','accrued_storage_credits']); forum=find(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum','accrued_forum_credits'])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 sp=find(raw,['storage_per_day_bps','storage_bps','storage_rate_bps']); hold=find(raw,['goods_hold_seconds','hold_seconds','goods_ttl_seconds']); nxt=future(rest,['next_supply_at','next_open_at','opens_at'])
 if sp is None or sp<0: errors.append('rules.storage_per_day_bps unavailable')
 if hold is None or hold<1: errors.append('rules.goods_hold_seconds unavailable')
 if nxt is None: errors.append('next_supply_at unavailable or not future')
 ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':bw,'gas_reserve_wei':gas,'pending_outgoing_wei':0},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':{'capital_credits':find(inv,['start','initial_capital']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':errors[:]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
