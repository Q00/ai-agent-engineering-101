import json,time,httpx
from pathlib import Path

def load(p):
 try:return json.loads(Path(p).read_text())
 except:return {}
def obj(x):return x if isinstance(x,dict) else {}
def val(*xs):
 for x in xs:
  if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
 return None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None

def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errors=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=headers,timeout=20); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 old=load(root/'evidence.json'); balance=load(root/'balance.json'); chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); ir=obj(inv.get('restock')); rw=obj(raw.get('restock')); oldmoney=obj(old.get('money')); oldfees=obj(old.get('fees')); oldrules=obj(old.get('rules')); oldlaunch=obj(old.get('launch'))
 money={'credit_wei':val(chain.get('credit_wei'),chain.get('creditWei')),'balance_wei':val(balance.get('balance_wei')),'gas_reserve_wei':val(balance.get('gas_reserve_wei'),inv.get('gas_reserve_wei'),ir.get('gas_reserve_wei'),oldmoney.get('gas_reserve_wei')),'pending_outgoing_wei':val(balance.get('pending_outgoing_wei'),inv.get('pending_outgoing_wei'),ir.get('pending_outgoing_wei'),oldmoney.get('pending_outgoing_wei'))}
 fees={'seller_bps':val(chain.get('market_fee_bps'),chain.get('seller_bps')),'seller_fixed':val(chain.get('network_fee_credits'),chain.get('seller_fixed')),'buyer_bps':val(inv.get('buyer_bps'),ir.get('buyer_bps'),oldfees.get('buyer_bps')),'buyer_fixed':val(inv.get('buyer_fixed'),ir.get('buyer_fixed'),oldfees.get('buyer_fixed'))}
 for k,v in money.items():
  if v is None:errors.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None:errors.append('fees.'+k+' unavailable')
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else obj(cat).get('items',[]); catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog:errors.append('catalog invalid or empty')
 units=[]; rawunits=inv.get('units')
 for x in rawunits if isinstance(rawunits,list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=obj(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':val(x.get('cost')),'storage_cost':val(x.get('storage_cost'),x.get('storage_due_credits')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(rawunits,list):errors.append('inventory.units unavailable')
 next_supply=first(rw.get('opens_at'),rw.get('next_supply_at'),ir.get('opens_at'),ir.get('next_supply_at'))
 if not isinstance(next_supply,int) or next_supply<=now:errors.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':val(inv.get('storage_per_day_bps'),ir.get('storage_per_day_bps'),rw.get('storage_per_day_bps'),oldrules.get('storage_per_day_bps')),'goods_hold_seconds':val(inv.get('goods_hold_seconds'),ir.get('goods_hold_seconds'),rw.get('goods_hold_seconds'),oldrules.get('goods_hold_seconds'))}
 due={'storage_due_credits':val(inv.get('storage_due_credits'),ir.get('storage_due_credits'),old.get('storage_due_credits')),'forum_due_credits':val(inv.get('forum_due_credits'),ir.get('forum_due_credits'),old.get('forum_due_credits'))}
 launch={'capital_credits':val(inv.get('start'),inv.get('capital_credits'),oldlaunch.get('capital_credits')),'acquired_units':val(inv.get('acquired_units'),oldlaunch.get('acquired_units')),'spent_credits':val(inv.get('spent_credits'),oldlaunch.get('spent_credits'))}
 for k,v in rules.items():
  if v is None:errors.append('rules.'+k+' unavailable')
 for k,v in due.items():
  if v is None:errors.append(k+' unavailable')
 for k,v in launch.items():
  if v is None:errors.append('launch.'+k+' unavailable')
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else obj(dm).get('signals',obj(dm).get('events',[])); errors=sorted(set(errors))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 for name in ('evidence.json','observed.json'):(root/name).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':errors,'units':len(units),'catalog':len(catalog),'observed_at':now}
