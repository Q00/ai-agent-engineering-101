import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def run(args,kit):
 now=int(time.time()); base=kit.market; raw={}; err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
   r=httpx.get(base+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
  except Exception as x: raw[n]={'error':type(x).__name__+': '+str(x)}; err.append(n+' unavailable')
 root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock'))
 cw=I(ch.get('credit_wei'),True); b=I(inv.get('balance')); bw=b*cw if b is not None and cw is not None else None
 money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':None,'pending_outgoing_wei':None}
 fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 for k,v in money.items():
  if v is None: err.append('money.'+k+' unavailable')
 for k,v in fees.items():
  if v is None: err.append('fees.'+k+' unavailable')
 c=raw.get('catalog'); rows=c if isinstance(c,list) else D(c).get('items',[]); cat={}
 for x in rows if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 if not cat: err.append('catalog invalid or empty')
 units=[]
 if isinstance(inv.get('units'),list):
  for x in inv['units']:
   if isinstance(x,dict) and x.get('unit') is not None:
    cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':None,'available':True,'supplied_at':None,'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 else: err.append('inventory.units unavailable')
 nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) and rs.get('opens_at')>=1 else None
 if nxt is None: err.append('next_supply_at unavailable')
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}; launch={'capital_credits':I(inv.get('start')),'acquired_units':None,'spent_credits':None}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None: err.append(k+' unavailable')
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
 return {'status':'ok','errors':sorted(set(err)),'units':len(units),'catalog':len(cat),'observed_at':now}