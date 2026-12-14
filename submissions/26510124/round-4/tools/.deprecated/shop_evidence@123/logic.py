import json,time,httpx
from pathlib import Path

def integer(x,positive=False):
 return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
 for name,path,auth in specs:
  try:
   headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=headers,timeout=12); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
 inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
 rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 try: bal=json.loads((root/'balance.json').read_text())
 except Exception: bal={}
 credit=integer(chain.get('credit_wei'),True)
 balance=integer(bal.get('balance_wei'))
 if balance is None:
  credits=integer(inv.get('balance'))
  if credits is not None and credit is not None: balance=credits*credit
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':integer(chain.get('market_fee_bps')),'seller_fixed':integer(chain.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 for k,v in money.items():
  if v is None: errors.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: errors.append('fees.'+k+' unavailable')
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else [])
 demand=raw.get('demand')
 if isinstance(demand,list): signals=demand
 elif isinstance(demand,dict): signals=demand.get('signals',demand.get('events',[]))
 else: signals=[]
 wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
 catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):
   catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 il=inv.get('units')
 if isinstance(il,list):
  for x in il:
   if isinstance(x,dict) and x.get('unit') is not None:
    cert=x.get('cert') if isinstance(x.get('cert'),dict) else {}
    units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':integer(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 else:
  errors.append('inventory.units unavailable')
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}
 due={'storage_due_credits':None,'forum_due_credits':None}
 previous_launch=old.get('launch') if isinstance(old.get('launch'),dict) else {}
 launch={k:integer(previous_launch.get(k)) for k in ('capital_credits','acquired_units','spent_credits')}
 for k in rules: errors.append(k+' unavailable')
 for k in due: errors.append(k+' unavailable')
 for k,v in launch.items():
  if v is None: errors.append(k+' unavailable')
 nxt=integer(rest.get('opens_at'),True)
 if nxt is None: errors.append('next_supply_at unavailable')
 sales=old.get('sales') if isinstance(old.get('sales'),list) else []
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':sales,'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
 (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}