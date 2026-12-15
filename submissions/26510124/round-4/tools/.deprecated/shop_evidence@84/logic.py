import json,time,httpx
from pathlib import Path

def load(p):
 try:return json.loads(Path(p).read_text())
 except Exception:return {}
def nn(x):return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pp(x):return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def obj(*xs):
 for x in xs:
  if isinstance(x,dict):return x
 return {}
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errors=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20);r.raise_for_status();raw[name]=r.json()
  except Exception as e:raw[name]={'error':type(e).__name__+': '+str(e)};errors.append(name+' unavailable')
 d=Path('state/shop');d.mkdir(parents=True,exist_ok=True);old=load(d/'evidence.json');bal=load(d/'balance.json');state=load(d/'state.json')
 (d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=obj(raw.get('chain'));iv=obj(raw.get('inventory'));ir=obj(iv.get('restock'));rr=obj(raw.get('restock'));of=obj(iv.get('fees'));ol=obj(iv.get('launch'));oo=obj(old.get('rules'));om=obj(old.get('money'));os=obj(old.get('fees'));oldl=obj(old.get('launch'));sl=obj(state.get('launch'))
 cw=pp(first(ch.get('credit_wei'),ch.get('creditWei')));credits=nn(first(iv.get('balance'),iv.get('balance_credits')));bw=nn(bal.get('balance_wei'))
 if bw is None and cw is not None and credits is not None:bw=credits*cw
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':nn(first(bal.get('gas_reserve_wei'),iv.get('gas_reserve_wei'),ir.get('gas_reserve_wei'),om.get('gas_reserve_wei'))),'pending_outgoing_wei':nn(first(bal.get('pending_outgoing_wei'),iv.get('pending_outgoing_wei'),ir.get('pending_outgoing_wei'),om.get('pending_outgoing_wei')))}
 fees={'seller_bps':nn(first(ch.get('market_fee_bps'),ch.get('seller_bps'))),'seller_fixed':nn(first(ch.get('network_fee_credits'),ch.get('seller_fixed'))),'buyer_bps':nn(first(of.get('buyer_bps'),iv.get('buyer_bps'),ch.get('buyer_bps'),os.get('buyer_bps'))),'buyer_fixed':nn(first(of.get('buyer_fixed'),iv.get('buyer_fixed'),ch.get('buyer_fixed'),os.get('buyer_fixed')))}
 for k,v in dict(money,**fees).items():
  if v is None:errors.append(('money.' if k in money else 'fees.')+k+' unavailable')
 cr=raw.get('catalog');rows=cr if isinstance(cr,list) else cr.get('items',[]) if isinstance(cr,dict) else [];catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog:errors.append('catalog invalid or empty')
 units=[]
 for x in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=obj(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nn(x.get('cost')),'storage_cost':nn(first(x.get('storage_cost'),x.get('storage_due_credits'))),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(iv.get('units'),list):errors.append('inventory.units unavailable')
 nxt=first(pp(rr.get('opens_at')),pp(rr.get('next_supply_at')),pp(ir.get('opens_at')),pp(ir.get('next_supply_at')))
 if nxt is None or nxt<=now:errors.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':nn(first(iv.get('storage_per_day_bps'),ir.get('storage_per_day_bps'),rr.get('storage_per_day_bps'),oo.get('storage_per_day_bps'))),'goods_hold_seconds':pp(first(iv.get('goods_hold_seconds'),ir.get('goods_hold_seconds'),rr.get('goods_hold_seconds'),oo.get('goods_hold_seconds')))}
 due={'storage_due_credits':nn(first(iv.get('storage_due_credits'),ir.get('storage_due_credits'),rr.get('storage_due_credits'),old.get('storage_due_credits'))),'forum_due_credits':nn(first(iv.get('forum_due_credits'),ir.get('forum_due_credits'),old.get('forum_due_credits')))}
 for k,v in dict(rules,**due).items():
  if v is None:errors.append(('rules.' if k in rules else '')+k+' unavailable')
 launch={'capital_credits':nn(first(iv.get('start'),ol.get('capital_credits'),oldl.get('capital_credits'))),'acquired_units':nn(first(ol.get('acquired_units'),sl.get('acquired_units'),oldl.get('acquired_units'))),'spent_credits':nn(first(ol.get('spent_credits'),sl.get('spent_credits'),oldl.get('spent_credits')))}
 for k,v in launch.items():
  if v is None:errors.append('launch.'+k+' unavailable')
 dm=raw.get('demand');signals=dm if isinstance(dm,list) else dm.get('signals',dm.get('events',[])) if isinstance(dm,dict) else []
 errors=sorted(set(errors));ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':signals,'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 (d/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8');(d/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':errors,'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
