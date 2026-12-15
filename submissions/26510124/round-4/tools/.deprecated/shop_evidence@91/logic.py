import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,p,a in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)};errs.append(n+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock'))
 credit=I(ch.get('credit_wei'),True); bal=I(inv.get('balance')); balance=bal*credit if bal is not None and credit is not None else None
 money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':I(first(inv.get('gas_reserve_wei'),D(inv.get('money')).get('gas_reserve_wei'))),'pending_outgoing_wei':I(first(inv.get('pending_outgoing_wei'),D(inv.get('money')).get('pending_outgoing_wei')))}
 fees={'seller_bps':I(first(ch.get('market_fee_bps'),inv.get('seller_bps'))),'seller_fixed':I(first(ch.get('network_fee_credits'),inv.get('seller_fixed'))),'buyer_bps':I(first(inv.get('buyer_bps'),D(inv.get('fees')).get('buyer_bps'))),'buyer_fixed':I(first(inv.get('buyer_fixed'),D(inv.get('fees')).get('buyer_fixed')))}
 for k,v in money.items():
  if v is None:errs.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None:errs.append('fees.'+k+' unavailable')
 cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else D(cr).get('items',[]); cat={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not cat:errs.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(first(x.get('storage_cost'),c.get('storage_cost'))),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):errs.append('inventory.units unavailable')
 nxt=first(rs.get('opens_at'),rs.get('next_supply_at')); openv=rs.get('open')
 if not isinstance(nxt,int) or (nxt<=now and openv is not True):errs.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':I(first(inv.get('storage_per_day_bps'),D(inv.get('storage')).get('per_day_bps'))),'goods_hold_seconds':I(first(inv.get('goods_hold_seconds'),D(inv.get('storage')).get('goods_hold_seconds')),True)}
 due={'storage_due_credits':I(first(inv.get('storage_due_credits'),D(inv.get('charges')).get('storage_due_credits'))),'forum_due_credits':I(first(inv.get('forum_due_credits'),D(inv.get('charges')).get('forum_due_credits')))}
 launch={'capital_credits':I(inv.get('start')),'acquired_units':I(first(inv.get('acquired_units'),D(inv.get('launch')).get('acquired_units'))),'spent_credits':I(first(inv.get('spent_credits'),D(inv.get('launch')).get('spent_credits')))}
 for group in (rules,due,launch):
  for k,v in group.items():
   if v is None:errs.append(k+' unavailable')
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(errs)),'units':len(units),'catalog':len(cat),'observed_at':now}