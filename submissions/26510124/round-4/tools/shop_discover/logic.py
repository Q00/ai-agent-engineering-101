import json,time,httpx
from pathlib import Path

def run(args,kit):
 b=kit.market; now=int(time.time()); o={'round':4,'observed_at':now,'source':b,'errors':[],'raw_responses':{},'money':{},'fees':{},'catalog':{},'units':[],'demand_signals':[],'service':{'unresolved':[]},'rules':{}}
 def req(method,path,auth=False,body=None):
  h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
  r=httpx.request(method,b+path,headers=h,json=body,timeout=20); r.raise_for_status(); return r.json()
 try:
  c=req('GET','/api/chain'); o['raw_responses']['chain']=c
  if isinstance(c.get('credit_wei'),int) and c['credit_wei']>0: o['money']['credit_wei']=c['credit_wei']
  if isinstance(c.get('market_fee_bps'),int): o['fees']['seller_bps']=c['market_fee_bps']
  if isinstance(c.get('network_fee_credits'),int): o['fees']['seller_fixed']=c['network_fee_credits']
 except Exception as e:o['errors'].append('chain: '+str(e))
 for key,path in [('catalog','/api/catalog'),('demand','/api/demand'),('restock','/api/restock'),('forum','/api/forum'),('supply_prices','/api/supply-prices')]:
  try:
   x=req('GET',path); o['raw_responses'][key]=x
   if key=='catalog':
    arr=x.get('skus',x) if isinstance(x,dict) else x
    if isinstance(arr,list): o['catalog']={str(v.get('sku')):v for v in arr if isinstance(v,dict) and v.get('sku')}
    elif isinstance(arr,dict): o['catalog']=arr
   elif key=='demand': o['demand_signals']=x if isinstance(x,list) else x.get('signals',x.get('demand',[]))
   elif key=='restock': o['next_supply_at']=x.get('opens_at') if isinstance(x,dict) and not x.get('open') else x.get('opens_at',now) if isinstance(x,dict) else None
  except Exception as e:o['errors'].append(key+': '+str(e))
 try:
  x=req('GET','/api/inventory',True); o['raw_responses']['inventory']=x
  if isinstance(x,dict):
   if isinstance(x.get('balance'),(int,float)): o['money']['balance_credits']=x['balance']
   arr=x.get('units',[])
   if isinstance(arr,list): o['units']=arr
 except Exception as e:o['errors'].append('inventory: '+str(e))
 Path('state/shop').mkdir(parents=True,exist_ok=True)
 Path('state/shop/observed.json').write_text(json.dumps(o,ensure_ascii=False,indent=2))
 valid=not o['errors']
 return {'ok':valid,'errors':o['errors'],'money':o['money'],'catalog_count':len(o['catalog']),'units':len(o['units']),'demand_count':len(o['demand_signals']),'next_supply_at':o.get('next_supply_at')}
