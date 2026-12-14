import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def V(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None
def pick(*xs):
 for x in xs:
  if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
 return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {}; z=httpx.get(kit.market+p,headers=h,timeout=12); z.raise_for_status(); raw[n]=z.json()
  except Exception as e: raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock')); ir=D(inv.get('restock')); cm=D(ch.get('money')); im=D(inv.get('money')); cf=D(ch.get('fees')); inf=D(inv.get('fees'))
 try: saved=json.loads((root/'balance.json').read_text())
 except Exception: saved={}
 sr=D(saved.get('observed')); sc=D(saved.get('chain')); sb=D(saved.get('balance'))
 credit=V(ch.get('credit_wei'),True); balance=V(inv.get('balance')); balance_wei=balance*credit if balance is not None and credit is not None else pick(sb.get('balance_wei'),sr.get('balance_wei'))
 money={'credit_wei':credit,'balance_wei':balance_wei,'gas_reserve_wei':pick(inv.get('gas_reserve_wei'),im.get('gas_reserve_wei'),ch.get('gas_reserve_wei'),cm.get('gas_reserve_wei'),sb.get('gas_reserve_wei')),'pending_outgoing_wei':pick(inv.get('pending_outgoing_wei'),im.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'),cm.get('pending_outgoing_wei'),sb.get('pending_outgoing_wei'))}
 fees={'seller_bps':pick(ch.get('market_fee_bps'),cf.get('seller_bps')),'seller_fixed':pick(ch.get('network_fee_credits'),cf.get('seller_fixed')),'buyer_bps':pick(ch.get('buyer_bps'),cf.get('buyer_bps'),inf.get('buyer_bps')),'buyer_fixed':pick(ch.get('buyer_fixed'),cf.get('buyer_fixed'),inf.get('buyer_fixed'))}
 for p,g in [('money',money),('fees',fees)]:
  for k,v in g.items():
   if v is None: errors.append(p+'.'+k+' unavailable')
 c=raw.get('catalog'); rows=A(c) if isinstance(c,list) else A(D(c).get('items')); catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in A(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':V(x.get('cost')),'storage_cost':V(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
 rules={'storage_per_day_bps':pick(ir.get('storage_per_day_bps'),rs.get('storage_per_day_bps')),'goods_hold_seconds':pick(ir.get('goods_hold_seconds'),rs.get('goods_hold_seconds'))}
 due={'storage_due_credits':pick(ir.get('storage_due_credits'),rs.get('storage_due_credits')),'forum_due_credits':pick(ir.get('forum_due_credits'),rs.get('forum_due_credits'))}
 launch=D(inv.get('launch')); launch={'capital_credits':pick(inv.get('capital_credits'),launch.get('capital_credits')),'acquired_units':pick(inv.get('acquired_units'),launch.get('acquired_units')),'spent_credits':pick(inv.get('spent_credits'),launch.get('spent_credits'))}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None: errors.append(k+' unavailable')
 op=rs.get('open') is True; ot=rs.get('opens_at'); nxt=ot if isinstance(ot,int) and ot>now else (now if op else None)
 if nxt is None: errors.append('next_supply_at unavailable')
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 dm=raw.get('demand'); signals=A(dm) if isinstance(dm,list) else A(D(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
 return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
