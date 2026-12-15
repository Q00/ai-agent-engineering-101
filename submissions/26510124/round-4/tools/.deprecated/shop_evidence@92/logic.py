import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); b=kit.market; raw={}; e=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for n,p,a in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(b+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as x: raw[n]={'error':type(x).__name__+': '+str(x)};e.append(n+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':b,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock'))
 cw=I(ch.get('credit_wei'),True); ib=I(inv.get('balance')); bal=ib*cw if ib is not None and cw is not None else None
 money={'credit_wei':cw,'balance_wei':bal,'gas_reserve_wei':I(first(inv.get('gas_reserve_wei'),D(inv.get('money')).get('gas_reserve_wei'))),'pending_outgoing_wei':I(first(inv.get('pending_outgoing_wei'),D(inv.get('money')).get('pending_outgoing_wei')))}
 fees={'seller_bps':I(first(ch.get('market_fee_bps'),inv.get('seller_bps'))),'seller_fixed':I(first(ch.get('network_fee_credits'),inv.get('seller_fixed'))),'buyer_bps':I(first(inv.get('buyer_bps'),D(inv.get('fees')).get('buyer_bps'))),'buyer_fixed':I(first(inv.get('buyer_fixed'),D(inv.get('fees')).get('buyer_fixed')))}
 for k,v in money.items():
  if v is None:e.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None:e.append('fees.'+k+' unavailable')
 cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else D(cr).get('items',[]); cat={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not cat:e.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(first(x.get('storage_cost'),c.get('storage_cost'))),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):e.append('inventory.units unavailable')
 candidate=first(rs.get('opens_at'),rs.get('next_supply_at')); nxt=candidate if isinstance(candidate,int) and candidate>now else None
 if nxt is None:e.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':I(first(inv.get('storage_per_day_bps'),D(inv.get('storage')).get('per_day_bps'))),'goods_hold_seconds':I(first(inv.get('goods_hold_seconds'),D(inv.get('storage')).get('goods_hold_seconds')),True)}
 due={'storage_due_credits':I(first(inv.get('storage_due_credits'),D(inv.get('charges')).get('storage_due_credits'))),'forum_due_credits':I(first(inv.get('forum_due_credits'),D(inv.get('charges')).get('forum_due_credits')))}
 launch={'capital_credits':I(inv.get('start')),'acquired_units':I(first(inv.get('acquired_units'),D(inv.get('launch')).get('acquired_units'))),'spent_credits':I(first(inv.get('spent_credits'),D(inv.get('launch')).get('spent_credits')))}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None:e.append(k+' unavailable')
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(e))},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(e)),'units':len(units),'catalog':len(cat),'observed_at':now}