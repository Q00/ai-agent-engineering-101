import json,time,httpx
from pathlib import Path

def load(p):
 try:return json.loads(Path(p).read_text())
 except:return {}
def D(x):return x if isinstance(x,dict) else {}
def walk(x,key):
 if isinstance(x,dict):
  if key in x:return x[key]
  for v in x.values():
   z=walk(v,key)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=walk(v,key)
   if z is not None:return z
 return None
def integer(x,minimum=0):return x if isinstance(x,int) and not isinstance(x,bool) and x>=minimum else None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errors=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20);r.raise_for_status();raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)};errors.append(name+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 old=load(root/'evidence.json'); bal=load(root/'balance.json'); ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rst=D(raw.get('restock'))
 credit=integer(first(ch.get('credit_wei'),ch.get('creditWei')),1)
 invbal=integer(first(inv.get('balance'),inv.get('balance_credits')),0)
 oldmoney=D(old.get('money'))
 balance_wei=integer(bal.get('balance_wei'),0)
 if balance_wei is None and credit is not None and invbal is not None: balance_wei=invbal*credit
 money={'credit_wei':credit,'balance_wei':balance_wei,'gas_reserve_wei':integer(first(bal.get('gas_reserve_wei'),walk(inv,'gas_reserve_wei'),walk(rst,'gas_reserve_wei'),oldmoney.get('gas_reserve_wei')),0),'pending_outgoing_wei':integer(first(bal.get('pending_outgoing_wei'),walk(inv,'pending_outgoing_wei'),walk(rst,'pending_outgoing_wei'),oldmoney.get('pending_outgoing_wei')),0)}
 fees={'seller_bps':integer(first(ch.get('market_fee_bps'),ch.get('seller_bps')),0),'seller_fixed':integer(first(ch.get('network_fee_credits'),ch.get('seller_fixed')),0),'buyer_bps':integer(first(walk(inv,'buyer_bps'),walk(rst,'buyer_bps'),walk(old,'buyer_bps')),0),'buyer_fixed':integer(first(walk(inv,'buyer_fixed'),walk(rst,'buyer_fixed'),walk(old,'buyer_fixed')),0)}
 for k,v in dict(money,**fees).items():
  if v is None:errors.append(('money.' if k in money else 'fees.')+k+' unavailable')
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else D(cat).get('items',[]); catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog:errors.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':integer(first(x.get('storage_cost'),x.get('storage_due_credits'))),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):errors.append('inventory.units unavailable')
 nxt=first(rst.get('opens_at'),rst.get('next_supply_at'),walk(inv,'next_supply_at'))
 if not isinstance(nxt,int) or nxt<=now:errors.append('next_supply_at unavailable or stale')
 oldrules=D(old.get('rules')); rules={'storage_per_day_bps':integer(first(walk(inv,'storage_per_day_bps'),walk(rst,'storage_per_day_bps'),oldrules.get('storage_per_day_bps')),0),'goods_hold_seconds':integer(first(walk(inv,'goods_hold_seconds'),walk(rst,'goods_hold_seconds'),oldrules.get('goods_hold_seconds')),1)}
 due={'storage_due_credits':integer(first(walk(inv,'storage_due_credits'),walk(rst,'storage_due_credits'),old.get('storage_due_credits')),0),'forum_due_credits':integer(first(walk(inv,'forum_due_credits'),walk(rst,'forum_due_credits'),old.get('forum_due_credits')),0)}
 oldlaunch=D(old.get('launch')); launch={'capital_credits':integer(first(inv.get('start'),inv.get('capital_credits'),oldlaunch.get('capital_credits')),0),'acquired_units':integer(first(walk(inv,'acquired_units'),oldlaunch.get('acquired_units')),0),'spent_credits':integer(first(walk(inv,'spent_credits'),oldlaunch.get('spent_credits')),0)}
 for k,v in rules.items():
  if v is None:errors.append('rules.'+k+' unavailable')
 for k,v in due.items():
  if v is None:errors.append(k+' unavailable')
 for k,v in launch.items():
  if v is None:errors.append('launch.'+k+' unavailable')
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[])); errors=sorted(set(errors))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':errors,'units':len(units),'catalog':len(catalog),'observed_at':now}
