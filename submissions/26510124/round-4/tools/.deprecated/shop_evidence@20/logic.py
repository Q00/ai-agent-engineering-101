import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 def val(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    q=val(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=val(v,keys)
    if q is not None:return q
  return None
 def top(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
 credit=val(ch,{'credit_wei'}); bal=top(inv,{'balance','balance_credits','credits'}); gas=val(ch,{'network_fee_credits'})
 money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':credit*gas if credit is not None and gas is not None else None,'pending_outgoing_wei':0}
 for n,v in money.items():
  if v is None: errors.append('money.'+n+' unavailable')
 fees={'seller_bps':val(ch,{'market_fee_bps'}),'seller_fixed':gas,'buyer_bps':val(pr,{'buyer_fee_bps','buyer_bps'}),'buyer_fixed':val(pr,{'buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'})}
 for n,v in fees.items():
  if v is None or v<0: errors.append('fees.'+n+' unavailable')
 c=raw.get('catalog',{}); arr=c.get('skus',c) if isinstance(c,dict) else c
 if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
 catalog={}
 if isinstance(arr,list):
  for x in arr:
   if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 else: errors.append('catalog invalid')
 units=inv.get('units') if isinstance(inv,dict) else None
 if not isinstance(units,list): errors.append('units invalid'); units=[]
 units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
 d=raw.get('demand',{}); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
 storage=val(inv,{'storage_due_credits','storage_due'}); storage=storage if storage is not None else val(pr,{'storage_due_credits','storage_due'})
 forum=val(fo,{'forum_due_credits','forum_due'}); forum=forum if forum is not None else val(inv,{'forum_due_credits','forum_due'})
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':val(rs,{'storage_per_day_bps','storage_bps'}),'goods_hold_seconds':val(rs,{'goods_hold_seconds','hold_seconds'})}
 for n,v in rules.items():
  if v is None or (n=='goods_hold_seconds' and v<1) or (n=='storage_per_day_bps' and v<0): errors.append('rules.'+n+' unavailable')
 op=top(rs,{'opens_at'}); cl=top(rs,{'closes_at'}); nxt=op if rs.get('open') is True and op is not None else (op if op is not None and op>now else None)
 if nxt is None: errors.append('next_supply_at unavailable')
 purchases={}
 try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
 except Exception: pass
 launch={'capital_credits':top(inv,{'start'}),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 e={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
