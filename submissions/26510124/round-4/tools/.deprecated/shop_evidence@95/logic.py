import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def find(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x and x[k] is not None:return x[k]
  for v in x.values():
   z=find(v,keys)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=find(v,keys)
   if z is not None:return z
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(base+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as x:raw[n]={'error':type(x).__name__+': '+str(x)};err.append(n+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));rs=D(raw.get('restock'))
 cw=I(ch.get('credit_wei'),True); credits=I(inv.get('balance')); bw=credits*cw if credits is not None and cw is not None else None
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':I(find(inv,('gas_reserve_wei','gasReserveWei'))),'pending_outgoing_wei':I(find(inv,('pending_outgoing_wei','pendingOutgoingWei')))}
 fees={'seller_bps':I(find({'c':ch,'i':inv},('seller_bps','market_fee_bps'))),'seller_fixed':I(find({'c':ch,'i':inv},('seller_fixed','network_fee_credits'))),'buyer_bps':I(find(inv,('buyer_bps','buyer_fee_bps'))),'buyer_fixed':I(find(inv,('buyer_fixed','buyer_fee_credits')))}
 for k,v in {**money,**fees}.items():
  if v is None:err.append(('money.' if k in money else 'fees.')+k+' unavailable')
 c=raw.get('catalog');rows=c if isinstance(c,list) else D(c).get('items',[]);cat={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not cat:err.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(find(x,('storage_cost','allocated_storage_cost'))),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):err.append('inventory.units unavailable')
 nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) else None
 if nxt is None:err.append('next_supply_at unavailable')
 elif nxt<=now:err.append('next_supply_at stale')
 rules={'storage_per_day_bps':I(find(inv,('storage_per_day_bps','storage_rate_bps'))),'goods_hold_seconds':I(find(inv,('goods_hold_seconds','hold_seconds')),True)}
 due={'storage_due_credits':I(find(inv,('storage_due_credits','storage_due'))),'forum_due_credits':I(find(inv,('forum_due_credits','forum_due')))}
 launch={'capital_credits':I(find(inv,('start','capital_credits'))),'acquired_units':I(find(inv,('acquired_units','launch_acquired_units'))),'spent_credits':I(find(inv,('spent_credits','launch_spent_credits')))}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None:err.append(k+' unavailable')
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(err)),'units':len(units),'catalog':len(cat),'observed_at':now}