import json,time,httpx
from pathlib import Path

def walk(x):
 if isinstance(x,dict):
  yield x
  for v in x.values(): yield from walk(v)
 elif isinstance(x,list):
  for v in x: yield from walk(v)
def find(xs,keys,pos=False):
 for x in xs:
  for k in keys:
   v=x.get(k) if isinstance(x,dict) else None
   if isinstance(v,int) and not isinstance(v,bool) and (v>=1 if pos else v>=0): return v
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
 allx=list(walk(chain))+list(walk(inv))+list(walk(rest))+list(walk(forum))
 try: old=json.loads((root/'balance.json').read_text())
 except Exception: old={}
 credit=find(list(walk(chain)),['credit_wei'],True); bal=find(list(walk(inv)),['balance'])
 bw=old.get('balance_wei') if isinstance(old.get('balance_wei'),int) else (bal*credit if bal is not None and credit is not None else None)
 money={'credit_wei':credit,'balance_wei':bw,'gas_reserve_wei':find(allx,['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':find(allx,['pending_outgoing_wei','pending_wei'])}
 fees={'seller_bps':find(allx,['market_fee_bps','seller_bps']),'seller_fixed':find(allx,['network_fee_credits','seller_fixed']),'buyer_bps':find(allx,['buyer_bps','buyer_fee_bps']),'buyer_fixed':find(allx,['buyer_fixed','buyer_fee_credits'])}
 demand=raw.get('demand'); signals=demand if isinstance(demand,list) else (demand.get('signals',[]) if isinstance(demand,dict) else [])
 skus={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',cat.get('catalog',[])) if isinstance(cat,dict) else []); catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None and (not skus or str(x['sku']) in skus): catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]; il=inv.get('units') if isinstance(inv,dict) else []
 for x in il if isinstance(il,list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=x.get('cert') if isinstance(x.get('cert'),dict) else {}; units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost') if isinstance(x.get('cost'),int) else None,'storage_cost':x.get('storage_cost') if isinstance(x.get('storage_cost'),int) else None,'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 rules={'storage_per_day_bps':find(allx,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':find(allx,['goods_hold_seconds','hold_seconds'],True)}
 due={'storage_due_credits':find(allx,['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':find(allx,['forum_due_credits','forum_due','unpaid_forum_credits'])}
 launch={'capital_credits':find(allx,['capital_credits','initial_capital']),'acquired_units':find(allx,['acquired_units','total_acquired_units']),'spent_credits':find(allx,['spent_credits','total_spent_credits'])}
 for group,name in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,''),(launch,'')):
  for k,v in group.items():
   if v is None: errors.append((name+'.' if name else '')+k+' unavailable')
 nxt=find(list(walk(rest)),['opens_at','next_supply_at'],True)
 if nxt is None: errors.append('next_supply_at unavailable')
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}