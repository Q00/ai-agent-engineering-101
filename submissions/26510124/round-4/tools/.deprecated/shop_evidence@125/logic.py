import json,time,httpx
from pathlib import Path

def ints(x):
 return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+p,headers=h,timeout=12); r.raise_for_status(); raw[n]=r.json()
  except Exception as e:
   raw[n]={'error':str(e)}; errs.append(n+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
 inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
 rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 try: bal=json.loads((root/'balance.json').read_text())
 except Exception: bal={}
 credit=ints(chain.get('credit_wei')); balance=ints(bal.get('balance_wei'))
 if balance is None and ints(inv.get('balance')) is not None and credit is not None: balance=ints(inv.get('balance'))*credit
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':ints(chain.get('market_fee_bps')),'seller_fixed':ints(chain.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 for g,n in ((money,'money'),(fees,'fees')):
  for k,v in g.items():
   if v is None: errs.append(n+'.'+k+' unavailable')
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',[]) if isinstance(cat,dict) else [])
 d=raw.get('demand'); signals=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}; catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):
   catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]; il=inv.get('units')
 if not isinstance(il,list): errs.append('inventory.units unavailable'); il=[]
 for x in il:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=x.get('cert') if isinstance(x.get('cert'),dict) else {}
   units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':ints(x.get('cost')),'storage_cost':ints(x.get('storage_cost')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}; launch={'capital_credits':None,'acquired_units':None,'spent_credits':None}
 for g in (rules,due,launch):
  for k in g: errs.append(k+' unavailable')
 nxt=rest.get('opens_at') if isinstance(rest.get('opens_at'),int) and rest.get('opens_at')>now else None
 if nxt is None: errs.append('next_supply_at unavailable or not future')
 sales=old.get('sales',[]) if isinstance(old.get('sales'),list) else []
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':sales,'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
 s=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(s,encoding='utf-8'); (root/'observed.json').write_text(s,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}