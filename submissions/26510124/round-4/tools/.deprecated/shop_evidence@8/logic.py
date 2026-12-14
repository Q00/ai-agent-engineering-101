import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; err=[]
 def req(p,auth=False):
  h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
  r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); return r.json()
 for n,p,au in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[n]=req(p,au)
  except Exception as e: raw[n]={'error':str(e)}; err.append(n+':'+str(e))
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
 ch,iv,rs,pr,fo=raw.get('chain',{}),raw.get('inventory',{}),raw.get('restock',{}),raw.get('prices',{}),raw.get('forum',{})
 cw=find(ch,['credit_wei']); bc=find(iv,['balance']); gas=find(ch,['network_fee_credits','gas_reserve_credits'])
 money={'credit_wei':cw,'balance_wei':cw*bc if cw is not None and bc is not None else None,'gas_reserve_wei':cw*gas if cw is not None and gas is not None else None,'pending_outgoing_wei':None}
 for q in ('balance_wei','gas_reserve_wei'):
  if money[q] is None:err.append('money.'+q+' unavailable')
 def read(fn):
  try:
   x=json.loads(Path('state/shop/'+fn).read_text()); return x if isinstance(x,dict) else {}
  except Exception:return {}
 pu,rf=read('purchases.json'),read('refunds.json'); pend=sum(1 for x in list(pu.values())+list(rf.values()) if isinstance(x,dict) and x.get('status') in ('paying','uncertain_payment'))
 money['pending_outgoing_wei']=pend*cw if cw is not None else None
 fees={'seller_bps':find(ch,['market_fee_bps','seller_bps']),'seller_fixed':find(ch,['network_fee_credits','seller_fixed']),'buyer_bps':find(ch,['buyer_fee_bps','buyer_bps','buyer_fee_basis_points']) or find(pr,['buyer_fee_bps','buyer_bps','buyer_fee_basis_points']),'buyer_fixed':find(ch,['buyer_fee_credits','buyer_fixed']) or find(pr,['buyer_fee_credits','buyer_fixed'])}
 for q,v in fees.items():
  if v is None or v<0:err.append('fees.'+q+' unavailable')
 ca=raw.get('catalog',{}); ar=ca.get('skus',ca) if isinstance(ca,dict) else ca; catalog={}
 items=ar if isinstance(ar,list) else list(ar.items()) if isinstance(ar,dict) else []
 for z in items[:96]:
  x=z if isinstance(z,dict) else z[1]; s=x.get('sku') if isinstance(x,dict) else z[0]
  if s is not None and isinstance(x,dict): catalog[str(s)]={q:x[q] for q in ('sku','kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 units=iv.get('units',[]) if isinstance(iv,dict) else []
 if not isinstance(units,list):units=[];err.append('units invalid')
 dm=raw.get('demand',{}); sig=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else dm
 if not isinstance(sig,list):sig=[];err.append('demand invalid')
 rules={'storage_per_day_bps':find(rs,['storage_per_day_bps','storage_bps']),'goods_hold_seconds':find(rs,['goods_hold_seconds','hold_seconds'])}
 for q,v in rules.items():
  if v is None or v<(1 if q.endswith('seconds') else 0):err.append('rules.'+q+' unavailable')
 storage=find(rs,['storage_due_credits']) or find(iv,['storage_due_credits']); forum=find(rs,['forum_due_credits']) or find(fo,['due_credits']); nxt=find(rs,['opens_at','next_supply_at'])
 for q,v in [('storage_due_credits',storage),('forum_due_credits',forum),('next_supply_at',nxt)]:
  if v is None or v<0:err.append(q+' unavailable')
 launch={'capital_credits':bc,'acquired_units':sum(1 for x in pu.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in pu.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'rules':rules,'storage_due_credits':storage,'forum_due_credits':forum,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':err},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return {'ok':not err,'errors':err,'bytes':Path('state/shop/evidence.json').stat().st_size,'catalog_count':len(catalog)}
