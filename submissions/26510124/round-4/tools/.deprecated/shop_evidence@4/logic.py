import json,time,httpx
from pathlib import Path

def run(a,k):
 b=k.market; now=int(time.time()); raw={}; errors=[]
 def get(path,auth=False):
  h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
  r=httpx.get(b+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
 for n,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[n]=get(p,auth)
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
 ch=raw.get('chain',{}); iv=raw.get('inventory',{}); ca=raw.get('catalog',{}); dm=raw.get('demand',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{})
 if not isinstance(ch,dict) or not isinstance(iv,dict): errors.append('chain/inventory invalid')
 cw=ch.get('credit_wei') if isinstance(ch,dict) else None; bal=iv.get('balance') if isinstance(iv,dict) else None
 money={'credit_wei':cw,'balance_wei':int(bal*cw) if isinstance(cw,int) and cw>0 and isinstance(bal,(int,float)) and bal>=0 else None,'balance_credits':bal,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 if money['balance_wei'] is None: errors.append('balance conversion unavailable')
 # Reservations/intent evidence is local and append-only; unknown values remain invalid and block action.
 purchases={}; refunds={}
 for fn,key in [('purchases.json','purchases'),('refunds.json','refunds')]:
  try:
   x=json.loads(Path('state/shop/'+fn).read_text()); locals()[key]=x if isinstance(x,dict) else {}
  except Exception: pass
 pending=0
 for x in list(purchases.values())+list(refunds.values()):
  if isinstance(x,dict) and x.get('status') in ('paying','uncertain_payment'): pending+=1
 if isinstance(cw,int) and cw>0: money['pending_outgoing_wei']=pending
 else: errors.append('pending outgoing cannot reconcile')
 gas=ch.get('network_fee_credits') if isinstance(ch,dict) else None
 if isinstance(gas,int) and gas>=0 and isinstance(cw,int) and cw>0: money['gas_reserve_wei']=gas*cw
 else: errors.append('gas reserve unavailable')
 fees={}
 for src,dst in [('market_fee_bps','seller_bps'),('network_fee_credits','seller_fixed')]:
  if isinstance(ch,dict) and isinstance(ch.get(src),int) and ch[src]>=0: fees[dst]=ch[src]
  else: errors.append(dst+' missing')
 for x in ('buyer_bps','buyer_fixed'):
  if isinstance(ch.get(x),int) and ch[x]>=0: fees[x]=ch[x]
  else: errors.append(x+' missing')
 arr=ca.get('skus',ca) if isinstance(ca,dict) else ca; catalog={}
 if isinstance(arr,list):
  for x in arr:
   if isinstance(x,dict) and x.get('sku'): catalog[str(x['sku'])]={z:x[z] for z in ('sku','kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 elif isinstance(arr,dict):
  for sku,x in list(arr.items())[:96]: catalog[str(sku)]={z:x[z] for z in ('sku','kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if isinstance(x,dict) and z in x}
 else: errors.append('catalog invalid')
 units=iv.get('units',[]) if isinstance(iv,dict) else []
 if not isinstance(units,list): units=[]; errors.append('units invalid')
 signals=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else dm
 if not isinstance(signals,list): signals=[]; errors.append('demand invalid')
 launch={'capital_credits':iv.get('start'),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
 for key in launch:
  if not isinstance(launch[key],int) or launch[key]<0: errors.append('launch.'+key+' unavailable')
 rules={'storage_per_day_bps':rs.get('storage_per_day_bps'),'goods_hold_seconds':rs.get('goods_hold_seconds')}
 for key in rules:
  if not isinstance(rules[key],int) or rules[key]<1: errors.append('rules.'+key+' unavailable')
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'rules':rules,'storage_due_credits':rs.get('storage_due_credits'),'forum_due_credits':rs.get('forum_due_credits'),'next_supply_at':rs.get('opens_at'),'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
 for key in ('storage_due_credits','forum_due_credits','next_supply_at'):
  if not isinstance(out[key],int) or out[key]<0: errors.append(key+' unavailable')
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
 Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'bytes':Path('state/shop/evidence.json').stat().st_size,'catalog_count':len(catalog)}
