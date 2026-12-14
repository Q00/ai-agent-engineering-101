import json,time,httpx
from pathlib import Path

def iv(x,pos=False):
 return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def rd(p):
 try:return json.loads(p.read_text())
 except Exception:return {}
def pick(ds,ks,pos=False):
 for d in ds:
  if isinstance(d,dict):
   for k in ks:
    v=iv(d.get(k),pos)
    if v is not None:return v
 return None
def run(a,k):
 now=int(time.time());base=k.market;raw={};err=[]
 for nm,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20);r.raise_for_status();raw[nm]=r.json()
  except Exception as e:raw[nm]={'error':type(e).__name__+': '+str(e)};err.append(nm+' unavailable')
 p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {};inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {};rw=raw.get('restock') if isinstance(raw.get('restock'),dict) else {};lb=rd(p/'balance.json');st=rd(p/'state.json');ints=rd(p/'intents.json')
 cw=iv(ch.get('credit_wei'));bc=iv(inv.get('balance'));bw=iv(lb.get('balance_wei'))
 if bw is None and cw is not None and bc is not None:bw=bc*cw
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':iv(lb.get('gas_reserve_wei')),'pending_outgoing_wei':iv(lb.get('pending_outgoing_wei'))}
 for q,v in money.items():
  if v is None:err.append('money.'+q+' unavailable')
 fees={'seller_bps':iv(ch.get('market_fee_bps')),'seller_fixed':iv(ch.get('network_fee_credits')),'buyer_bps':pick([st,inv],['buyer_bps']),'buyer_fixed':pick([st,inv],['buyer_fixed'])}
 for q,v in fees.items():
  if v is None:err.append('fees.'+q+' unavailable')
 ca=raw.get('catalog');rows=ca if isinstance(ca,list) else ca.get('items',[]) if isinstance(ca,dict) else [];catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 if not catalog:err.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':x.get('grade_observed_at'),'cost':iv(x.get('cost')),'storage_cost':None,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):err.append('inventory.units unavailable')
 rules={'storage_per_day_bps':pick([inv,rw,st],['storage_per_day_bps']),'goods_hold_seconds':pick([inv,rw,st],['goods_hold_seconds'],True)}
 due={'storage_due_credits':pick([inv,rw,st],['storage_due_credits']),'forum_due_credits':pick([inv,rw,st],['forum_due_credits'])}
 for q,v in {**rules,**due}.items():
  if v is None:err.append(q+' unavailable')
 nxt=iv(rw.get('opens_at'))
 if nxt is None or nxt<now:err.append('next_supply_at unavailable or stale')
 launch={'capital_credits':iv(inv.get('start')),'acquired_units':pick([st,ints],['acquired_units']),'spent_credits':pick([st,ints],['spent_credits'])}
 for q,v in launch.items():
  if v is None:err.append('launch.'+q+' unavailable')
 d=raw.get('demand');sig=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
 err=sorted(set(err));ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':err},'launch':launch}
 (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8');(p/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':err,'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf8')
 return {'ok':not err,'errors':err,'catalog_count':len(catalog),'unit_count':len(units)}
