import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; errs=[]
 def get(p,auth=False):
  h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
  r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); return r.json()
 for n,p,au in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[n]=get(p,au)
  except Exception as e: raw[n]={'error':str(e)}; errs.append(n+':'+str(e))
 def val(o,keys):
  if not isinstance(o,dict): return None
  for x in keys:
   v=o.get(x)
   if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 ch=raw.get('chain',{}); iv=raw.get('inventory',{}); rs=raw.get('restock',{}); sp=raw.get('prices',{}); fm=raw.get('forum',{})
 cw=val(ch,['credit_wei']); bal=val(iv,['balance']); fee=val(ch,['network_fee_credits'])
 money={'credit_wei':cw,'balance_wei':cw*bal if cw is not None and bal is not None else None,'gas_reserve_wei':cw*fee if cw is not None and fee is not None else None,'pending_outgoing_wei':0}
 for n,v in [('credit_wei',cw),('balance',bal),('gas',money['gas_reserve_wei'])]:
  if v is None: errs.append('money.'+n+' unavailable')
 fees={'seller_bps':val(ch,['market_fee_bps']),'seller_fixed':fee,'buyer_bps':val(sp,['buyer_fee_bps','buyer_bps']),'buyer_fixed':val(sp,['buyer_fee_credits','buyer_fixed'])}
 for n,v in fees.items():
  if v is None or v<0: errs.append('fees.'+n+' unavailable')
 cat=raw.get('catalog',{}); arr=cat.get('skus',cat) if isinstance(cat,dict) else cat; catalog={}
 if isinstance(arr,list):
  for x in arr:
   if isinstance(x,dict) and x.get('sku'): catalog[str(x['sku'])]={q:x[q] for q in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if q in x}
 elif isinstance(arr,dict):
  for s,x in arr.items():
   if isinstance(x,dict): catalog[str(s)]={q:x[q] for q in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if q in x}
 else: errs.append('catalog invalid')
 units=iv.get('units') if isinstance(iv,dict) else None
 if not isinstance(units,list): units=[]; errs.append('units invalid')
 dm=raw.get('demand',{}); sig=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else []
 if not isinstance(sig,list): sig=[]; errs.append('demand invalid')
 storage=val(iv,['storage_due_credits']); forum=val(fm,['forum_due_credits','due_credits'])
 if storage is None: errs.append('storage_due_credits unavailable')
 if forum is None: errs.append('forum_due_credits unavailable')
 rules={'storage_per_day_bps':val(rs,['storage_per_day_bps']),'goods_hold_seconds':val(rs,['goods_hold_seconds'])}
 if rules['storage_per_day_bps'] is None or rules['storage_per_day_bps']<0: errs.append('rules.storage_per_day_bps unavailable')
 if rules['goods_hold_seconds'] is None or rules['goods_hold_seconds']<1: errs.append('rules.goods_hold_seconds unavailable')
 nxt=val(rs,['opens_at']) if val(rs,['opens_at']) is not None and val(rs,['opens_at'])>=now else None
 if nxt is None: errs.append('next_supply_at unavailable')
 purchases={}
 try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
 except Exception: pass
 launch={'capital_credits':val(iv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errs},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errs,'errors':errs,'catalog_count':len(catalog),'bytes':Path('state/shop/evidence.json').stat().st_size}
