import json,time,httpx
from pathlib import Path

def run(a,k):
 base=k.market; now=int(time.time()); raw={}; errors=[]
 def get(p,auth=False):
  h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
  r=httpx.get(base+p,headers=h,timeout=20); r.raise_for_status(); return r.json()
 for n,p,au in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[n]=get(p,au)
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
 def find(o,keys):
  if isinstance(o,dict):
   for q in keys:
    v=o.get(q)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
   for v in o.values():
    z=find(v,keys)
    if z is not None:return z
  elif isinstance(o,list):
   for v in o:
    z=find(v,keys)
    if z is not None:return z
  return None
 def pick(keys,objs):
  for o in objs:
   z=find(o,keys)
   if z is not None:return z
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
 cw=find(ch,['credit_wei']); bal=find(inv,['balance','balance_credits','credits']); nf=find(ch,['network_fee_credits'])
 money={'credit_wei':cw,'balance_wei':cw*bal if cw is not None and bal is not None else None,'gas_reserve_wei':cw*nf if cw is not None and nf is not None else None,'pending_outgoing_wei':0}
 for n,v in [('credit_wei',cw),('balance',bal),('gas_reserve_wei',money['gas_reserve_wei'])]:
  if v is None: errors.append('money.'+n+' unavailable')
 fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':nf,'buyer_bps':pick(['buyer_fee_bps','buyer_bps'],[pr,rs,ch]),'buyer_fixed':pick(['buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'],[pr,rs,ch])}
 for n,v in fees.items():
  if v is None or v<0: errors.append('fees.'+n+' unavailable')
 c=raw.get('catalog',{}); arr=c.get('skus',c) if isinstance(c,dict) else c; catalog={}
 if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
 if isinstance(arr,list):
  for x in arr:
   if isinstance(x,dict) and x.get('sku'): catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 else: errors.append('catalog invalid')
 units=inv.get('units') if isinstance(inv,dict) else None
 if not isinstance(units,list): units=[]; errors.append('units invalid')
 d=raw.get('demand',{}); sig=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(sig,list): sig=[]; errors.append('demand invalid')
 storage=pick(['storage_due_credits','storage_due'],[inv,rs,pr]); forum=pick(['forum_due_credits','forum_due','due_credits'],[fo,inv,rs])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':pick(['storage_per_day_bps','storage_bps'],[rs,pr,inv]),'goods_hold_seconds':pick(['goods_hold_seconds','hold_seconds'],[rs,pr,inv])}
 for n,v,minimum in [('storage_per_day_bps',rules['storage_per_day_bps'],0),('goods_hold_seconds',rules['goods_hold_seconds'],1)]:
  if v is None or v<minimum: errors.append('rules.'+n+' unavailable')
 nxt=find(rs,['opens_at','next_supply_at','next_open_at'])
 if nxt is None: errors.append('next_supply_at unavailable')
 purchases={}
 try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
 except Exception: pass
 launch={'capital_credits':find(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 out={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'bytes':Path('state/shop/evidence.json').stat().st_size}
