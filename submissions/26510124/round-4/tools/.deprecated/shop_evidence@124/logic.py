import json,time,httpx
from pathlib import Path

def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def val(xs,keys,pos=False):
 for x in xs:
  for k in keys:
   v=x.get(k) if isinstance(x,dict) else None
   if isinstance(v,int) and not isinstance(v,bool) and (v>=1 if pos else v>=0): return v
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
 for n,p,a in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(kit.market+p,headers=h,timeout=12); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errs.append(n+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=raw.get('chain'); inv=raw.get('inventory'); rest=raw.get('restock'); forum=raw.get('forum'); allx=list(walk(inv))+list(walk(rest))+list(walk(forum)); cx=list(walk(chain))
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 try: bal=json.loads((root/'balance.json').read_text())
 except Exception: bal={}
 cw=val(cx,['credit_wei'],True); bw=val(list(walk(bal)),['balance_wei']); cr=val(list(walk(inv)),['balance'])
 if bw is None and cr is not None and cw is not None: bw=cr*cw
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':val(allx,['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':val(allx,['pending_outgoing_wei','pending_wei'])}
 fees={'seller_bps':val(cx,['market_fee_bps','seller_bps']),'seller_fixed':val(cx,['network_fee_credits','seller_fixed']),'buyer_bps':val(allx,['buyer_bps','buyer_fee_bps']),'buyer_fixed':val(allx,['buyer_fixed','buyer_fee_credits'])}
 for g,p in ((money,'money'),(fees,'fees')):
  for k,v in g.items():
   if v is None: errs.append(p+'.'+k+' unavailable')
 d=raw.get('demand'); signals=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
 wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}; cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else []); catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted): catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]; il=inv.get('units') if isinstance(inv,dict) else None
 if isinstance(il,list):
  for x in il:
   if isinstance(x,dict) and x.get('unit') is not None:
    cc=x.get('cert') if isinstance(x.get('cert'),dict) else {}; units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost') if isinstance(x.get('cost'),int) else None,'storage_cost':x.get('storage_cost') if isinstance(x.get('storage_cost'),int) else None,'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cc.get('grade'),'expires_at':x.get('expires_at')})
 else: errs.append('inventory.units unavailable')
 rules={'storage_per_day_bps':val(allx,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':val(allx,['goods_hold_seconds','hold_seconds'],True)}; due={'storage_due_credits':val(allx,['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':val(allx,['forum_due_credits','forum_due','unpaid_forum_credits'])}
 launch={'capital_credits':val(allx,['capital_credits','initial_capital','starting_capital']),'acquired_units':val(allx,['acquired_units','total_acquired_units']),'spent_credits':val(allx,['spent_credits','total_spent_credits'])}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None: errs.append(k+' unavailable')
 nxt=val(list(walk(rest)),['opens_at','next_supply_at'],True)
 if nxt is None: errs.append('next_supply_at unavailable')
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
 s=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(s,encoding='utf-8'); (root/'observed.json').write_text(s,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}