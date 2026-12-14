import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def pick(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errs=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
  except Exception as ex:
   raw[name]={'error':type(ex).__name__+': '+str(ex)}; errs.append(name+' unavailable')
 root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock'))
 credit=I(ch.get('credit_wei'),True); balance=I(inv.get('balance'))
 if balance is not None and credit is not None: balance*=credit
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 for k,v in money.items():
  if v is None: errs.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: errs.append('fees.'+k+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else D(c).get('items',[]); catalog={}
 if isinstance(rows,list):
  for x in rows:
   if isinstance(x,dict) and x.get('sku') is not None:
    catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog: errs.append('catalog invalid or empty')
 rawunits=inv.get('units'); units=[]
 if isinstance(rawunits,list):
  for x in rawunits:
   if not isinstance(x,dict) or x.get('unit') is None: continue
   cert=D(x.get('cert'))
   units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at') if isinstance(x.get('supplied_at'),int) else None,'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 else: errs.append('inventory.units unavailable')
 nxt=rest.get('opens_at')
 if not isinstance(nxt,int) or nxt<=now: nxt=None; errs.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}
 launch={'capital_credits':I(inv.get('start')),'acquired_units':None,'spent_credits':None}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None: errs.append(k+' unavailable')
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
 for fn in ('evidence.json','observed.json'):
  (root/fn).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(errs)),'units':len(units),'catalog':len(catalog),'observed_at':now}