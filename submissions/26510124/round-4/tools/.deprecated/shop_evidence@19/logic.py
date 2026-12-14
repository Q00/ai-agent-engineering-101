import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; err=[]
 for n,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}; r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; err.append(n+':'+str(e))
 def get(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in x.values():
    q=get(v,keys)
    if q is not None:return q
  elif isinstance(x,list):
   for v in x:
    q=get(v,keys)
    if q is not None:return q
  return None
 def top(x,keys):
  if isinstance(x,dict):
   for z in keys:
    v=x.get(z)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 ch,iv,rs,pr,fo=raw.get('chain',{}),raw.get('inventory',{}),raw.get('restock',{}),raw.get('prices',{}),raw.get('forum',{})
 cw=get(ch,{'credit_wei'}); bal=top(iv,{'balance','balance_credits','credits'}); gas=get(ch,{'network_fee_credits'})
 money={'credit_wei':cw,'balance_wei':cw*bal if cw is not None and bal is not None else None,'gas_reserve_wei':cw*gas if cw is not None and gas is not None else None,'pending_outgoing_wei':0}
 for n,v in money.items():
  if v is None: err.append('money.'+n+' unavailable')
 fees={'seller_bps':get(ch,{'market_fee_bps'}),'seller_fixed':gas,'buyer_bps':get(pr,{'buyer_fee_bps','buyer_bps'}),'buyer_fixed':get(pr,{'buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'})}
 for n,v in fees.items():
  if v is None or v<0: err.append('fees.'+n+' unavailable')
 c=raw.get('catalog',{}); arr=c.get('skus',c) if isinstance(c,dict) else c
 if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
 catalog={}
 if isinstance(arr,list):
  for x in arr:
   if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 else: err.append('catalog invalid')
 units=iv.get('units') if isinstance(iv,dict) else None
 if not isinstance(units,list): err.append('units invalid'); units=[]
 units=[dict(x,id=x.get('id',x.get('unit')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
 d=raw.get('demand',{}); sig=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(sig,list): err.append('demand invalid'); sig=[]
 storage=get(iv,{'storage_due_credits','storage_due'})
 if storage is None: storage=get(pr,{'storage_due_credits','storage_due'})
 forum=get(fo,{'forum_due_credits','forum_due'})
 if forum is None: forum=get(iv,{'forum_due_credits','forum_due'})
 if storage is None: err.append('storage_due_credits unavailable')
 if forum is None: err.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':get(rs,{'storage_per_day_bps','storage_bps'}),'goods_hold_seconds':get(rs,{'goods_hold_seconds','hold_seconds'})}
 for n,v in rules.items():
  if v is None or (n=='goods_hold_seconds' and v<1) or (n=='storage_per_day_bps' and v<0): err.append('rules.'+n+' unavailable')
 op=top(rs,{'opens_at'}); cl=top(rs,{'closes_at'}); nxt=op if op is not None and op>now else (cl if cl is not None and cl>now else None)
 if nxt is None: err.append('next_supply_at unavailable')
 purchases={}
 try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
 except Exception: pass
 launch={'capital_credits':top(iv,{'start'}),'acquired_units':sum(x.get('status')=='confirmed' for x in purchases.values() if isinstance(x,dict)),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 e={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':err},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'ok':not err,'errors':err,'catalog_count':len(catalog),'unit_count':len(units)}
