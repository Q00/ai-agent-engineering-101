import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=headers,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as ex:
   raw[name]={'error':type(ex).__name__+': '+str(ex)}; errors.append(name+' unavailable')
 root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=D(raw.get('chain')); inv=D(raw.get('inventory')); win=D(raw.get('restock'))
 credit=N(chain.get('credit_wei'),True); balance_credits=N(inv.get('balance'))
 balance_wei=balance_credits*credit if balance_credits is not None and credit is not None else None
 money={'credit_wei':credit,'balance_wei':balance_wei,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':N(chain.get('market_fee_bps')),'seller_fixed':N(chain.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 for k,v in money.items():
  if v is None: errors.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: errors.append('fees.'+k+' unavailable')
 catalog={}
 c=raw.get('catalog'); rows=c if isinstance(c,list) else D(c).get('items')
 if isinstance(rows,list):
  for item in rows:
   if isinstance(item,dict) and item.get('sku') is not None:
    catalog[str(item['sku'])]={k:item[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in item}
 if not catalog: errors.append('catalog invalid or empty')
 units=[]
 raw_units=inv.get('units')
 if isinstance(raw_units,list):
  for item in raw_units:
   if not isinstance(item,dict) or item.get('unit') is None: continue
   cert=D(item.get('cert'))
   units.append({'id':item['unit'],'sku':item.get('sku'),'kind':item.get('kind'),'grade':item.get('grade'),'grade_observed_at':now,'cost':N(item.get('cost')),'storage_cost':None,'available':None,'supplied_at':None,'supply_grade':cert.get('grade'),'expires_at':item.get('expires_at')})
 else: errors.append('inventory.units unavailable')
 opens=win.get('opens_at'); opens=N(opens)
 next_supply_at=opens
 if opens is None: errors.append('next_supply_at unavailable')
 elif opens<=now: errors.append('next_supply_at stale')
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}
 due={'storage_due_credits':None,'forum_due_credits':None}
 launch={'capital_credits':N(inv.get('start')),'acquired_units':None,'spent_credits':None}
 for group in (rules,due,launch):
  for key,val in group.items():
   if val is None: errors.append(key+' unavailable')
 demand=raw.get('demand'); signals=demand if isinstance(demand,list) else D(demand).get('signals',D(demand).get('events',[]))
 evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':next_supply_at,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 for filename in ('evidence.json','observed.json'):
  (root/filename).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(errors)),'units':len(units),'catalog':len(catalog),'observed_at':now}