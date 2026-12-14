import json,time,httpx
from pathlib import Path

def objs(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from objs(v)
 elif isinstance(x,list):
  for v in x: yield from objs(v)
def get(allx,keys,positive=False):
 for x in allx:
  for k in keys:
   v=x.get(k)
   if isinstance(v,int) and not isinstance(v,bool) and (v>=1 if positive else v>=0): return v
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
 for n,p,a in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(kit.market+p,headers=h,timeout=12); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 chain=raw.get('chain'); inv=raw.get('inventory'); rest=raw.get('restock'); forum=raw.get('forum')
 allx=list(objs(chain))+list(objs(inv))+list(objs(rest))+list(objs(forum))
 try: old=json.loads((root/'balance.json').read_text())
 except Exception: old={}
 credit=get(list(objs(chain)),['credit_wei'],True); balance=get(list(objs(old))+list(objs(inv)),['balance'])
 money={'credit_wei':credit,'balance_wei':get(list(objs(old)),['balance_wei']) if get(list(objs(old)),['balance_wei']) is not None else (balance*credit if balance is not None and credit is not None else None),'gas_reserve_wei':get(allx,['gas_reserve_wei','reserved_gas_wei','gas_reserve']),'pending_outgoing_wei':get(allx,['pending_outgoing_wei','pending_wei','outgoing_wei'])}
 fees={'seller_bps':get(allx,['market_fee_bps','seller_bps']),'seller_fixed':get(allx,['network_fee_credits','seller_fixed']),'buyer_bps':get(allx,['buyer_bps','buyer_fee_bps']),'buyer_fixed':get(allx,['buyer_fixed','buyer_fee_credits'])}
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else []); catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]; il=inv.get('units') if isinstance(inv,dict) else None
 for x in il if isinstance(il,list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=x.get('cert') if isinstance(x.get('cert'),dict) else {}; units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost') if isinstance(x.get('cost'),int) else None,'storage_cost':x.get('storage_cost') if isinstance(x.get('storage_cost'),int) else 0,'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 rules={'storage_per_day_bps':get(allx,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':get(allx,['goods_hold_seconds','hold_seconds','goods_hold'],True)}
 due={'storage_due_credits':get(allx,['storage_due_credits','storage_due','unpaid_storage_credits','storage_charges_due']),'forum_due_credits':get(allx,['forum_due_credits','forum_due','unpaid_forum_credits','forum_charges_due'])}
 launch={'capital_credits':get(allx,['capital_credits','initial_capital','starting_capital']),'acquired_units':get(allx,['acquired_units','total_acquired_units','units_acquired']),'spent_credits':get(allx,['spent_credits','total_spent_credits','credits_spent'])}
 for group,name in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,''),(launch,'')):
  for k,v in group.items():
   if v is None: errors.append((name+'.' if name else '')+k+' unavailable')
 nxt=get(list(objs(rest)),['opens_at','next_supply_at'],True)
 if nxt is None: errors.append('next_supply_at unavailable')
 demand=raw.get('demand'); signals=demand if isinstance(demand,list) else (demand.get('signals',[]) if isinstance(demand,dict) else [])
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}