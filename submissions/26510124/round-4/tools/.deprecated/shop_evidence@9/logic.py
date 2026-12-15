import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; err=[]
 def req(p,auth=False):
  h={'Authorization':'Bearer '+k.token('shop')} if auth else {}; r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); return r.json()
 for n,p,au in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[n]=req(p,au)
  except Exception as e: raw[n]={'error':str(e)}; err.append(n+':'+str(e))
 def integer(o,keys):
  if not isinstance(o,dict): return None
  for q in keys:
   v=o.get(q)
   if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 ch=raw.get('chain',{}); iv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
 cw=integer(ch,['credit_wei']); bc=integer(iv,['balance']); gas=integer(ch,['network_fee_credits'])
 money={'credit_wei':cw,'balance_wei':cw*bc if cw is not None and bc is not None else None,'gas_reserve_wei':cw*gas if cw is not None and gas is not None else None,'pending_outgoing_wei':None}
 if money['balance_wei'] is None:err.append('money.balance_wei unavailable')
 if money['gas_reserve_wei'] is None:err.append('money.gas_reserve_wei unavailable')
 def read(fn):
  try:
   x=json.loads(Path('state/shop/'+fn).read_text()); return x if isinstance(x,dict) else {}
  except Exception:return {}
 pu,rf=read('purchases.json'),read('refunds.json'); pend=sum(1 for x in list(pu.values())+list(rf.values()) if isinstance(x,dict) and x.get('status') in ('paying','uncertain_payment'))
 money['pending_outgoing_wei']=pend*cw if cw is not None else None
 fees={'seller_bps':integer(ch,['market_fee_bps']),'seller_fixed':integer(ch,['network_fee_credits']),'buyer_bps':integer(ch,['buyer_fee_bps','buyer_bps']), 'buyer_fixed':integer(ch,['buyer_fee_credits','buyer_fixed'])}
 for q,v in fees.items():
  if v is None or v<0:err.append('fees.'+q+' unavailable')
 ca=raw.get('catalog',{}); ar=ca.get('skus',ca) if isinstance(ca,dict) else ca; catalog={}
 if isinstance(ar,list): pairs=[(str(x.get('sku')),x) for x in ar if isinstance(x,dict) and x.get('sku')]
 elif isinstance(ar,dict): pairs=[(str(s),x) for s,x in ar.items() if isinstance(x,dict)]
 else:pairs=[];err.append('catalog invalid')
 for s,x in pairs[:96]: catalog[s]={q:x[q] for q in ('sku','kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 units=iv.get('units') if isinstance(iv,dict) else None
 if not isinstance(units,list):units=[];err.append('units invalid')
 dm=raw.get('demand',{}); sig=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else dm
 if not isinstance(sig,list):sig=[];err.append('demand invalid')
 rules={'storage_per_day_bps':integer(rs,['storage_per_day_bps']),'goods_hold_seconds':integer(rs,['goods_hold_seconds'])}
 for q,v in rules.items():
  if v is None or v<(1 if q.endswith('seconds') else 0):err.append('rules.'+q+' unavailable')
 storage=integer(rs,['storage_due_credits']);
 if storage is None: storage=integer(iv,['storage_due_credits'])
 forum_due=integer(rs,['forum_due_credits']);
 if forum_due is None: forum_due=integer(fo,['due_credits'])
 op=rs.get('open') if isinstance(rs,dict) else None; opened=integer(rs,['opens_at']); closed=integer(rs,['closes_at'])
 if op is True: nxt=now
 elif isinstance(opened,int) and opened>=now: nxt=opened
 else: nxt=None
 for q,v in [('storage_due_credits',storage),('forum_due_credits',forum_due),('next_supply_at',nxt)]:
  if v is None or v<0:err.append(q+' unavailable')
 launch={'capital_credits':integer(iv,['start']),'acquired_units':sum(1 for x in pu.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in pu.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'rules':rules,'storage_due_credits':storage,'forum_due_credits':forum_due,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':err},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return {'ok':not err,'errors':err,'bytes':Path('state/shop/evidence.json').stat().st_size,'catalog_count':len(catalog)}
