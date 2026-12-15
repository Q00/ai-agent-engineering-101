import json,time,httpx
from pathlib import Path

def run(args,kit):
 b=kit.market; now=int(time.time()); raw={}; errors=[]
 def get(path,auth=False):
  h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
  r=httpx.get(b+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('inventory','/api/inventory',True)]
 for k,p,a in specs:
  try: raw[k]=get(p,a)
  except Exception as e: raw[k]={'error':str(e)}; errors.append(k+': '+str(e))
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); cat=raw.get('catalog',{}); dem=raw.get('demand',{}); rs=raw.get('restock',{})
 if not isinstance(ch,dict) or not isinstance(inv,dict): errors.append('chain/inventory not objects')
 cw=ch.get('credit_wei') if isinstance(ch,dict) else None
 bal=inv.get('balance') if isinstance(inv,dict) else None
 money={'credit_wei':cw,'balance_wei':None,'balance_credits':bal,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 if isinstance(cw,int) and cw>0 and isinstance(bal,(int,float)) and bal>=0: money['balance_wei']=int(bal*cw)
 else: errors.append('verified inventory balance or credit_wei missing')
 fees={}
 if isinstance(ch,dict) and isinstance(ch.get('market_fee_bps'),int) and ch['market_fee_bps']>=0: fees['seller_bps']=ch['market_fee_bps']
 else: errors.append('seller_bps missing')
 if isinstance(ch,dict) and isinstance(ch.get('network_fee_credits'),int) and ch['network_fee_credits']>=0: fees['seller_fixed']=ch['network_fee_credits']
 else: errors.append('seller_fixed missing')
 errors += ['buyer_bps missing','buyer_fixed missing','storage_per_day_bps missing','goods_hold_seconds missing','storage_due_credits missing','forum_due_credits missing']
 arr=cat.get('skus',cat) if isinstance(cat,dict) else cat
 if isinstance(arr,list): catalog={str(x.get('sku')):x for x in arr if isinstance(x,dict) and x.get('sku')}
 elif isinstance(arr,dict): catalog=arr
 else: catalog={}; errors.append('catalog shape invalid')
 units=inv.get('units') if isinstance(inv,dict) else None
 if not isinstance(units,list): units=[]; errors.append('inventory units invalid')
 signals=dem.get('signals',dem.get('demand_signals',dem.get('events',[]))) if isinstance(dem,dict) else dem
 if not isinstance(signals,list): signals=[]; errors.append('demand shape invalid')
 next_supply=rs.get('opens_at') if isinstance(rs,dict) else None
 if not isinstance(next_supply,int): errors.append('next_supply_at missing')
 out={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'rules':{},'storage_due_credits':None,'forum_due_credits':None,'next_supply_at':next_supply,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'service':{'checked_at':now,'unresolved':[]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False,indent=2))
 Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
 return {'ok':not errors,'errors':errors,'money':money,'catalog_count':len(catalog),'unit_count':len(units),'demand_count':len(signals)}
