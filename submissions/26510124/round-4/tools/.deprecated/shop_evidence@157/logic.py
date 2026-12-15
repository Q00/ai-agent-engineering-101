import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def arr(x): return x if isinstance(x,list) else []
def valid(x,positive=False): return isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0)
def seek(x,names,positive=False):
 if isinstance(x,dict):
  for k in names:
   if valid(x.get(k),positive): return x[k]
  for v in x.values():
   z=seek(v,names,positive)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=seek(v,names,positive)
   if z is not None:return z
 return None
def getjson(base,path,token=None):
 h={} if token is None else {'Authorization':'Bearer '+token}
 r=httpx.get(base+path,headers=h,timeout=12);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:raw[n]=getjson(kit.market,path,kit.token('shop') if auth else None)
  except Exception as e:raw[n]={'error':str(e)};errs.append(n+': '+str(e))
 ch=d(raw['chain'])
 try:
  r=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
 except Exception as e:raw['rpc_balance']={'error':str(e)};errs.append('rpc_balance: '+str(e))
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 rb=d(raw['rpc_balance']);hx=rb.get('result');onchain=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 inv=d(raw['inventory']);rest=d(raw['restock']);
 cw=seek(ch,['credit_wei'],True);ib=seek(inv,['balance']);
 money={'credit_wei':cw,'balance_wei':ib*cw if valid(ib) and cw is not None else onchain,'gas_reserve_wei':seek(raw,['gas_reserve_wei']),'pending_outgoing_wei':seek(raw,['pending_outgoing_wei'])}
 fees={'seller_bps':seek(raw,['seller_bps','market_fee_bps']),'seller_fixed':seek(raw,['seller_fixed','network_fee_credits']),'buyer_bps':seek(raw,['buyer_bps']),'buyer_fixed':seek(raw,['buyer_fixed'])}
 c=raw['catalog']; rows=arr(c) if isinstance(c,list) else arr(d(c).get('items'))+arr(d(c).get('catalog'))
 cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in arr(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=d(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost') if valid(x.get('cost')) else None,'storage_cost':seek(x,['storage_cost','accrued_storage_credits']),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):errs.append('inventory.units unavailable')
 rules={'storage_per_day_bps':seek(raw,['storage_per_day_bps']),'goods_hold_seconds':seek(raw,['goods_hold_seconds'],True)}
 due={'storage_due_credits':seek(raw,['storage_due_credits','storage_due']),'forum_due_credits':seek(raw,['forum_due_credits','forum_due'])}
 launch={'capital_credits':seek(inv,['capital_credits']),'acquired_units':seek(inv,['acquired_units']),'spent_credits':seek(inv,['spent_credits'])}
 nxt=None
 for x in (rest.get('opens_at'),rest.get('next_supply_at'),d(raw['supply_prices']).get('next_supply_at')):
  if isinstance(x,int) and x>now:nxt=x;break
 for group,name in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
  for k,v in group.items():
   if v is None:errs.append(name+'.'+k+' unavailable')
 if nxt is None:errs.append('next_supply_at unavailable')
 try:old=json.loads((p/'evidence.json').read_text())
 except Exception:old={}
 dm=raw['demand'];signals=arr(dm) if isinstance(dm,list) else arr(d(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
 s=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(s,encoding='utf8');(p/'observed.json').write_text(s,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat)}