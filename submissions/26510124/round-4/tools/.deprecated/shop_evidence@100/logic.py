import json,time,httpx
from pathlib import Path
def D(x): return x if isinstance(x,dict) else {}
def N(x,p=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if p else x>=0) else None
def run(args,kit):
 now=int(time.time()); base=kit.market; root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); err=[]; raw={}
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 for n,path,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}; r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; err.append(n+' unavailable')
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
 c=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock'))
 try: z=json.loads((root/'balance.json').read_text()); z=D(z.get('result',z)); bal=N(z.get('balance_wei'))
 except Exception: bal=None
 if bal is None: err.append('money.balance_wei unavailable')
 credit=N(c.get('credit_wei'),True); money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':N(c.get('market_fee_bps')),'seller_fixed':N(c.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 for k,v in money.items():
  if v is None: err.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: err.append('fees.'+k+' unavailable')
 rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else D(rows).get('items',[]); cat={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not cat: err.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list): err.append('inventory.units unavailable')
 rules=D(rest.get('rules')); rr={'storage_per_day_bps':N(rules.get('storage_per_day_bps')),'goods_hold_seconds':N(rules.get('goods_hold_seconds'),True)}
 due={'storage_due_credits':N(rest.get('storage_due_credits')),'forum_due_credits':N(D(raw.get('forum')).get('due_credits'))}
 for k,v in dict(rr,**due).items():
  if v is None: err.append(k+' unavailable')
 lo=D(old.get('launch')); launch={'capital_credits':N(inv.get('start')) if inv.get('start') is not None else N(lo.get('capital_credits')),'acquired_units':N(lo.get('acquired_units')),'spent_credits':N(lo.get('spent_credits'))}
 for k,v in launch.items():
  if v is None: err.append('launch.'+k+' unavailable')
 op=N(rest.get('opens_at')); next_at=op
 if op is None or op<=now: err.append('next_supply_at unavailable or stale')
 d=raw.get('demand'); sig=d if isinstance(d,list) else D(d).get('signals',D(d).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rr,'next_supply_at':next_at,'catalog':cat,'units':units,'sales':old.get('sales',[]),'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat),'observed_at':now}
