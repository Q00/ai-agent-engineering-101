import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None
def pick(*xs):
 for x in xs:
  if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
 return None
def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}; q=httpx.get(kit.market+p,headers=h,timeout=12); q.raise_for_status(); raw[n]=q.json()
  except Exception as e: raw[n]={'error':str(e)}; err.append(n+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock')); r=D(inv.get('restock')); cm=D(ch.get('money')); cf=D(ch.get('fees')); im=D(inv.get('money')); inf=D(inv.get('fees'))
 cw=N(ch.get('credit_wei'),True); bal=N(inv.get('balance'))
 money={'credit_wei':cw,'balance_wei':bal*cw if cw is not None and bal is not None else None,'gas_reserve_wei':pick(inv.get('gas_reserve_wei'),im.get('gas_reserve_wei'),ch.get('gas_reserve_wei'),cm.get('gas_reserve_wei')),'pending_outgoing_wei':pick(inv.get('pending_outgoing_wei'),im.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'),cm.get('pending_outgoing_wei'))}
 fees={'seller_bps':pick(ch.get('market_fee_bps'),cf.get('seller_bps')),'seller_fixed':pick(ch.get('network_fee_credits'),cf.get('seller_fixed')),'buyer_bps':pick(ch.get('buyer_bps'),cf.get('buyer_bps'),inf.get('buyer_bps')),'buyer_fixed':pick(ch.get('buyer_fixed'),cf.get('buyer_fixed'),inf.get('buyer_fixed'))}
 for p,g in [('money',money),('fees',fees)]:
  for k,v in g.items():
   if v is None: err.append(p+'.'+k+' unavailable')
 c=raw.get('catalog'); rows=A(c) if isinstance(c,list) else A(D(c).get('items')); cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   z=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':z.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list): err.append('inventory.units unavailable')
 rules={'storage_per_day_bps':pick(r.get('storage_per_day_bps'),rs.get('storage_per_day_bps')),'goods_hold_seconds':pick(r.get('goods_hold_seconds'),rs.get('goods_hold_seconds'))}
 due={'storage_due_credits':pick(r.get('storage_due_credits'),rs.get('storage_due_credits')),'forum_due_credits':pick(r.get('forum_due_credits'),rs.get('forum_due_credits'))}
 launch={'capital_credits':pick(inv.get('capital_credits'),D(inv.get('launch')).get('capital_credits')),'acquired_units':pick(inv.get('acquired_units'),D(inv.get('launch')).get('acquired_units')),'spent_credits':pick(inv.get('spent_credits'),D(inv.get('launch')).get('spent_credits'))}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None: err.append(k+' unavailable')
 op=rs.get('open') is True; ot=rs.get('opens_at'); nxt=ot if isinstance(ot,int) and ot>now else (now if op else None)
 if nxt is None: err.append('next_supply_at unavailable')
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 dm=raw.get('demand'); sig=A(dm) if isinstance(dm,list) else A(D(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 t=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(t,encoding='utf-8'); (root/'observed.json').write_text(t,encoding='utf-8'); return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat)}
