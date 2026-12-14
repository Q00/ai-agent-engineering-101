import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def nonneg(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pos(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None
def first(objs,keys,positive=False):
 for obj in objs:
  if isinstance(obj,dict):
   for k in keys:
    v=obj.get(k); z=pos(v) if positive else nonneg(v)
    if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=d(raw.get('chain')); inv=d(raw.get('inventory')); rest=d(raw.get('restock')); forum=d(raw.get('forum'))
 try: old=json.loads((root/'balance.json').read_text())
 except Exception: old={}
 credit=pos(chain.get('credit_wei')); balance=nonneg(old.get('balance_wei'))
 if balance is None: balance=nonneg(inv.get('balance'))
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':first([old,inv],['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':first([old,inv],['pending_outgoing_wei','pending_wei'])}
 fees={'seller_bps':first([chain],['market_fee_bps','seller_bps']),'seller_fixed':first([chain],['network_fee_credits','seller_fixed']),'buyer_bps':first([chain,inv],['buyer_bps','buyer_fee_bps']),'buyer_fixed':first([chain,inv],['buyer_fixed','buyer_fee_credits'])}
 for k,v in money.items():
  if v is None: errors.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: errors.append('fees.'+k+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else d(c).get('items',d(c).get('catalog',[])); catalog={}
 if not isinstance(rows,list): errors.append('catalog unavailable')
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]; il=inv.get('units')
 if not isinstance(il,list): errors.append('inventory.units unavailable'); il=[]
 for x in il:
  if not isinstance(x,dict) or x.get('unit') is None: continue
  cert=d(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nonneg(x.get('cost')),'storage_cost':nonneg(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 rules={'storage_per_day_bps':first([inv,rest,forum],['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':first([inv,rest,forum],['goods_hold_seconds','hold_seconds'],True)}
 due={'storage_due_credits':first([inv,rest,forum],['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':first([inv,rest,forum],['forum_due_credits','forum_due','unpaid_forum_credits'])}
 launch={'capital_credits':first([inv,rest],['capital_credits','initial_capital','starting_capital']),'acquired_units':first([inv,rest],['acquired_units','total_acquired_units']),'spent_credits':first([inv,rest],['spent_credits','total_spent_credits'])}
 for group in (rules,due,launch):
  for k,v in group.items():
   if v is None: errors.append(k+' unavailable')
 nxt=None
 if isinstance(rest,dict) and isinstance(rest.get('opens_at'),int) and rest.get('opens_at')>now: nxt=rest['opens_at']
 if nxt is None: errors.append('next_supply_at unavailable')
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':raw.get('demand') if isinstance(raw.get('demand'),list) else d(raw.get('demand')).get('signals',[]),'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}