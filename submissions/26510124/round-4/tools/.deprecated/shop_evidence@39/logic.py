import json,time,httpx
from pathlib import Path

def run(a,k):
 n=int(time.time()); b=k.market; raw={}; err=[]
 spec=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for name,path,auth in spec:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(b+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; err.append(name+' unavailable')
 def d(x,ks):
  if isinstance(x,dict):
   for z in ks:
    if isinstance(x.get(z),(int,float)) and not isinstance(x.get(z),bool): return int(x[z])
  return None
 def lst(x,ks):
  if isinstance(x,list): return x
  if isinstance(x,dict):
   for z in ks:
    if isinstance(x.get(z),list): return x[z]
  return None
 def local(file,key):
  try:
   x=json.loads(Path('state/shop/'+file).read_text()); v=x.get(key)
   return v if isinstance(v,int) and v>=0 else None
  except Exception:return None
 ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
 credit=d(ch,['credit_wei']); bal=local('balance.json','balance_wei')
 seller=d(ch,['market_fee_bps']); fixed=d(ch,['network_fee_credits'])
 cat=lst(raw.get('catalog'),['skus','items','catalog']) or []
 if not cat: err.append('catalog invalid or empty')
 catalog={}
 for x in cat:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ['kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds'] if z in x}
 u=lst(inv,['units'])
 if u is None: u=[]; err.append('units invalid')
 demand=lst(raw.get('demand'),['signals','demand_signals','events'])
 if demand is None: demand=[]; err.append('demand invalid')
 storage=d(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=d(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
 sp=d(inv,['storage_per_day_bps','storage_bps']); hold=d(inv,['goods_hold_seconds','hold_seconds'])
 nxt=d(rest,['opens_at','next_supply_at','next_open_at'])
 for label,v in [('money.credit_wei',credit),('money.balance_wei',bal),('fees.seller_bps',seller),('fees.seller_fixed',fixed),('fees.buyer_bps',d(raw.get('prices'),['buyer_bps','buyer_fee_bps'])),('fees.buyer_fixed',d(raw.get('prices'),['buyer_fixed','buyer_fee_credits'])),('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold),('next_supply_at',nxt)]:
  if v is None: err.append(label+' unavailable')
 gas=local('balance.json','gas_reserve_wei'); pending=local('balance.json','pending_outgoing_wei')
 if gas is None: err.append('money.gas_reserve_wei unavailable')
 if pending is None: err.append('money.pending_outgoing_wei unavailable')
 capital=d(inv,['start','initial_capital']);
 if capital is None: err.append('launch.capital_credits unavailable')
 launches={'capital_credits':capital,'acquired_units':None,'spent_credits':None}
 for z in ['acquired_units','spent_credits']:
  if launches[z] is None: err.append('launch.'+z+' unavailable')
 ev={'round':4,'observed_at':n,'source':b,'money':{'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':seller,'seller_fixed':fixed,'buyer_bps':d(raw.get('prices'),['buyer_bps','buyer_fee_bps']),'buyer_fixed':d(raw.get('prices'),['buyer_fixed','buyer_fee_credits'])},'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':u,'demand_signals':demand,'sales':[],'service':{'checked_at':n,'unresolved':err[:]},'launch':launches}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':n,'raw':raw,'errors':err},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not err,'errors':err,'catalog_count':len(catalog),'unit_count':len(u)}
