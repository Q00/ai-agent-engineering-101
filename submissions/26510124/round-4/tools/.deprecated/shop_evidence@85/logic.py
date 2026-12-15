import json,time,httpx
from pathlib import Path

def read(p):
 try:return json.loads(Path(p).read_text())
 except Exception:return {}
def d(x): return x if isinstance(x,dict) else {}
def pos(x,zero=False):
 return x if isinstance(x,int) and not isinstance(x,bool) and (x>=0 if zero else x>=1) else None
def pick(*xs):
 for x in xs:
  if x is not None:return x
 return None

def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e:
   raw[n]={'error':type(e).__name__+': '+str(e)}; errs.append(n+' unavailable')
 root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); win=d(raw.get('restock')); old=read(root/'evidence.json'); bal=read(root/'balance.json')
 cw=pos(pick(ch.get('credit_wei'),ch.get('creditWei'))); bw=pos(bal.get('balance_wei'),True)
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':pos(bal.get('gas_reserve_wei'),True),'pending_outgoing_wei':pos(bal.get('pending_outgoing_wei'),True)}
 fees={'seller_bps':pos(pick(ch.get('market_fee_bps'),ch.get('seller_bps')),True),'seller_fixed':pos(pick(ch.get('network_fee_credits'),ch.get('seller_fixed')),True),'buyer_bps':None,'buyer_fixed':None}
 for k,v in money.items():
  if v is None: errs.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: errs.append('fees.'+k+' unavailable')
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else d(cat).get('items',[])
 catalog={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not catalog: errs.append('catalog invalid or empty')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=d(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':pos(x.get('cost'),True),'storage_cost':pos(x.get('storage_cost'),True),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list): errs.append('inventory.units unavailable')
 nxt=pos(pick(win.get('opens_at'),win.get('next_supply_at')))
 if nxt is None or nxt<=now: errs.append('next_supply_at unavailable or stale')
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}
 due={'storage_due_credits':None,'forum_due_credits':None}
 launch={'capital_credits':pos(inv.get('start'),True),'acquired_units':None,'spent_credits':None}
 for k in list(rules)+list(due): errs.append(k+' unavailable')
 for k in launch:
  if launch[k] is None: errs.append('launch.'+k+' unavailable')
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else d(dm).get('signals',d(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
 (root/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 (root/'observed.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(errs)),'units':len(units),'catalog':len(catalog),'observed_at':now}
