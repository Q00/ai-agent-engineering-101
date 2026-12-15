import json,time,httpx
from pathlib import Path

def load(p):
 try:return json.loads(Path(p).read_text())
 except Exception:return {}
def nn(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pp(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errors=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 d=Path('state/shop'); d.mkdir(parents=True,exist_ok=True)
 oldraw=load(d/'evidence.json'); oldb=load(d/'balance.json'); olds=load(d/'state.json')
 (d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; iv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
 cw=pp(ch.get('credit_wei')); bc=nn(iv.get('balance')); bw=nn(oldb.get('balance_wei'))
 if bw is None and cw is not None and bc is not None:bw=bc*cw
 om=oldraw.get('money') if isinstance(oldraw.get('money'),dict) else {}; os=oldraw.get('fees') if isinstance(oldraw.get('fees'),dict) else {}
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':nn(first(oldb.get('gas_reserve_wei'),om.get('gas_reserve_wei'))),'pending_outgoing_wei':nn(first(oldb.get('pending_outgoing_wei'),om.get('pending_outgoing_wei')))}
 fees={'seller_bps':nn(ch.get('market_fee_bps')),'seller_fixed':nn(ch.get('network_fee_credits')),'buyer_bps':nn(first(olds.get('buyer_bps'),os.get('buyer_bps'))),'buyer_fixed':nn(first(olds.get('buyer_fixed'),os.get('buyer_fixed')))}
 for k,v in dict(money,**fees).items():
  if v is None:errors.append(('money.' if k in money else 'fees.')+k+' unavailable')
 cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else cr.get('items',[]) if isinstance(cr,dict) else []; catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog:errors.append('catalog invalid or empty')
 units=[]; src=iv.get('units')
 if not isinstance(src,list):errors.append('inventory.units unavailable')
 else:
  for x in src:
   if isinstance(x,dict) and x.get('unit') is not None:
    cert=x.get('cert') if isinstance(x.get('cert'),dict) else {}
    units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nn(x.get('cost')),'storage_cost':nn(first(x.get('storage_cost'),x.get('storage_due_credits'))),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 rr=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}; nxt=first(pp(rr.get('opens_at')),pp(rr.get('next_supply_at')))
 if nxt is None or nxt<=now:errors.append('next_supply_at unavailable or stale')
 oo=oldraw.get('rules') if isinstance(oldraw.get('rules'),dict) else {}; od=oldraw
 rules={'storage_per_day_bps':nn(first(iv.get('storage_per_day_bps'),rr.get('storage_per_day_bps'),oo.get('storage_per_day_bps'))),'goods_hold_seconds':pp(first(iv.get('goods_hold_seconds'),rr.get('goods_hold_seconds'),oo.get('goods_hold_seconds')))}
 due={'storage_due_credits':nn(first(iv.get('storage_due_credits'),rr.get('storage_due_credits'),od.get('storage_due_credits'))),'forum_due_credits':nn(first(iv.get('forum_due_credits'),rr.get('forum_due_credits'),od.get('forum_due_credits')))}
 for k,v in dict(rules,**due).items():
  if v is None:errors.append(('rules.' if k in rules else '')+k+' unavailable')
 ol=oldraw.get('launch') if isinstance(oldraw.get('launch'),dict) else {}; sl=olds.get('launch') if isinstance(olds.get('launch'),dict) else {}
 launch={'capital_credits':nn(first(iv.get('start'),ol.get('capital_credits'))),'acquired_units':nn(first(sl.get('acquired_units'),ol.get('acquired_units'))),'spent_credits':nn(first(sl.get('spent_credits'),ol.get('spent_credits')))}
 for k,v in launch.items():
  if v is None:errors.append('launch.'+k+' unavailable')
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else dm.get('signals',dm.get('events',[])) if isinstance(dm,dict) else []
 errors=sorted(set(errors)); ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':oldraw.get('sales',[]),'demand_signals':signals,'service':{'checked_at':now,'unresolved':errors},'launch':launch}
 (d/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); (d/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':errors,'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
