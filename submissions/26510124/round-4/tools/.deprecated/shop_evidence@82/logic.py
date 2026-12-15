import json,time,httpx
from pathlib import Path

def load(p):
 try:return json.loads(Path(p).read_text())
 except Exception:return {}
def n(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def p(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None
def first(*xs):
 for x in xs:
  if x is not None:return x
 return None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; err=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':type(e).__name__+': '+str(e)}; err.append(name+' unavailable')
 d=Path('state/shop'); d.mkdir(parents=True,exist_ok=True)
 (d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; iv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
 oldb=load(d/'balance.json'); olds=load(d/'state.json'); oldlaunch=olds.get('launch') if isinstance(olds.get('launch'),dict) else {}
 cw=p(ch.get('credit_wei')); bc=n(iv.get('balance')); bw=n(oldb.get('balance_wei'))
 if bw is None and cw is not None and bc is not None: bw=bc*cw
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':n(first(oldb.get('gas_reserve_wei'),iv.get('gas_reserve_wei'))),'pending_outgoing_wei':n(first(oldb.get('pending_outgoing_wei'),iv.get('pending_outgoing_wei')))}
 fees={'seller_bps':n(ch.get('market_fee_bps')),'seller_fixed':n(ch.get('network_fee_credits')),'buyer_bps':n(first(olds.get('buyer_bps'),iv.get('buyer_bps'))),'buyer_fixed':n(first(olds.get('buyer_fixed'),iv.get('buyer_fixed')))}
 for k,v in money.items():
  if v is None:err.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None:err.append('fees.'+k+' unavailable')
 cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else cr.get('items',[]) if isinstance(cr,dict) else []; cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not cat:err.append('catalog invalid or empty')
 units=[]; src=iv.get('units')
 if not isinstance(src,list):err.append('inventory.units unavailable')
 else:
  for x in src:
   if isinstance(x,dict) and x.get('unit') is not None:
    c=x.get('cert') if isinstance(x.get('cert'),dict) else {}
    units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':n(x.get('cost')),'storage_cost':n(first(x.get('storage_cost'),x.get('storage_due_credits'))),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 rr=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 nxt=first(p(rr.get('opens_at')),p(rr.get('next_supply_at')))
 if nxt is None:err.append('next_supply_at unavailable')
 rules={'storage_per_day_bps':n(first(iv.get('storage_per_day_bps'),rr.get('storage_per_day_bps'),iv.get('storage_bps'),olds.get('storage_per_day_bps'))),'goods_hold_seconds':p(first(iv.get('goods_hold_seconds'),rr.get('goods_hold_seconds'),iv.get('hold_seconds'),olds.get('goods_hold_seconds')))}
 due={'storage_due_credits':n(first(iv.get('storage_due_credits'),rr.get('storage_due_credits'),olds.get('storage_due_credits'))),'forum_due_credits':n(first(iv.get('forum_due_credits'),raw.get('forum_due_credits'),olds.get('forum_due_credits')))}
 for k,v in rules.items():
  if v is None:err.append('rules.'+k+' unavailable')
 for k,v in due.items():
  if v is None:err.append(k+' unavailable')
 launch={'capital_credits':n(first(iv.get('start'),oldlaunch.get('capital_credits'))),'acquired_units':n(oldlaunch.get('acquired_units')),'spent_credits':n(oldlaunch.get('spent_credits'))}
 for k,v in launch.items():
  if v is None:err.append('launch.'+k+' unavailable')
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else dm.get('signals',dm.get('events',[])) if isinstance(dm,dict) else []
 err=sorted(set(err)); ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':err},'launch':launch}
 (d/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); (d/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':err,'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
 return {'ok':not err,'errors':err,'catalog_count':len(cat),'unit_count':len(units)}
