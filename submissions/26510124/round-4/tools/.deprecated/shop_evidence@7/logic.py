import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; errors=[]
 def get(p,auth=False):
  h={'Authorization':'Bearer '+k.token('shop')} if auth else {}; r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); return r.json()
 for n,p,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try: raw[n]=get(p,auth)
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
 def find(obj,keys):
  if isinstance(obj,dict):
   for key in keys:
    if key in obj and isinstance(obj[key],(int,float)) and not isinstance(obj[key],bool): return int(obj[key])
   for v in obj.values():
    z=find(v,keys)
    if z is not None:return z
  elif isinstance(obj,list):
   for v in obj:
    z=find(v,keys)
    if z is not None:return z
  return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rst=raw.get('restock',{}); pr=raw.get('prices',{}); frm=raw.get('forum',{})
 credit=find(ch,['credit_wei']); bal=find(inv,['balance']); gas=find(ch,['network_fee_credits','gas_reserve_credits'])
 money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':credit*gas if credit is not None and gas is not None else None,'pending_outgoing_wei':0 if credit is not None else None}
 if money['balance_wei'] is None: errors.append('balance conversion unavailable')
 if money['gas_reserve_wei'] is None: errors.append('gas reserve unavailable')
 fees={'seller_bps':find(ch,['market_fee_bps','seller_bps']), 'seller_fixed':find(ch,['network_fee_credits','seller_fixed']), 'buyer_bps':find(pr,['buyer_fee_bps','buyer_bps','buyer_fee_basis_points']), 'buyer_fixed':find(pr,['buyer_fee_credits','buyer_fixed'])}
 for n,v in fees.items():
  if v is None or v<0: errors.append('fees.'+n+' unavailable')
 def local(fn):
  try:
   x=json.loads(Path('state/shop/'+fn).read_text()); return x if isinstance(x,dict) else {}
  except Exception:return {}
 purchases=local('purchases.json'); refunds=local('refunds.json')
 pending=sum(1 for x in list(purchases.values())+list(refunds.values()) if isinstance(x,dict) and x.get('status') in ('paying','uncertain_payment'))
 money['pending_outgoing_wei']=pending*credit if credit is not None else None
 cat=raw.get('catalog',{}); arr=cat.get('skus',cat) if isinstance(cat,dict) else cat; compact={}
 if isinstance(arr,list): pairs=((str(x.get('sku')),x) for x in arr if isinstance(x,dict) and x.get('sku'))
 elif isinstance(arr,dict): pairs=((str(s),x) for s,x in arr.items() if isinstance(x,dict))
 else:pairs=[]; errors.append('catalog invalid')
 for s,x in list(pairs)[:96]: compact[s]={q:x[q] for q in ('sku','kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 units=inv.get('units',[]) if isinstance(inv,dict) else []
 if not isinstance(units,list):units=[];errors.append('units invalid')
 d=raw.get('demand',{}); sig=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else d
 if not isinstance(sig,list):sig=[];errors.append('demand invalid')
 rules={'storage_per_day_bps':find(rst,['storage_per_day_bps','storage_bps']), 'goods_hold_seconds':find(rst,['goods_hold_seconds','hold_seconds'])}
 for n,v in rules.items():
  if v is None or v<1:errors.append('rules.'+n+' unavailable')
 storage=find(rst,['storage_due_credits'])
 if storage is None:storage=find(inv,['storage_due_credits'])
 forum_due=find(rst,['forum_due_credits'])
 if forum_due is None:forum_due=find(frm,['due_credits'])
 nxt=find(rst,['opens_at','next_supply_at'])
 for n,v in [('storage_due_credits',storage),('forum_due_credits',forum_due),('next_supply_at',nxt)]:
  if v is None or v<0:errors.append(n+' unavailable')
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'rules':rules,'storage_due_credits':storage,'forum_due_credits':forum_due,'next_supply_at':nxt,'catalog':compact,'units':units,'demand_signals':sig,'sales':[],'launch':{'capital_credits':find(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')},'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'bytes':Path('state/shop/evidence.json').stat().st_size,'catalog_count':len(compact)}
