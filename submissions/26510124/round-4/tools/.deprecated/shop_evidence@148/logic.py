import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def a(x): return x if isinstance(x,list) else []
def n(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None
def pick(*xs):
 for x in xs:
  if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
 return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}; r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rpc=ch.get('rpc')
 if isinstance(rpc,str) and rpc.startswith(('http://','https://')):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12); q.raise_for_status(); raw['rpc_balance']=q.json()
  except Exception as e: raw['rpc_balance']={'error':str(e)}; errors.append('rpc_balance: '+str(e))
 else: errors.append('chain.rpc unavailable')
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 rb=d(raw.get('rpc_balance')); hx=rb.get('result'); balance_wei=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 credit=n(ch.get('credit_wei'),True); im=d(inv.get('money')); cm=d(ch.get('money')); cf=d(ch.get('fees')); inf=d(inv.get('fees')); ir=d(inv.get('restock')); rs=d(raw.get('restock'))
 money={'credit_wei':credit,'balance_wei':balance_wei,'gas_reserve_wei':pick(inv.get('gas_reserve_wei'),im.get('gas_reserve_wei'),ch.get('gas_reserve_wei'),cm.get('gas_reserve_wei')),'pending_outgoing_wei':pick(inv.get('pending_outgoing_wei'),im.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'),cm.get('pending_outgoing_wei'))}
 fees={'seller_bps':pick(ch.get('market_fee_bps'),cf.get('seller_bps')),'seller_fixed':pick(ch.get('network_fee_credits'),cf.get('seller_fixed')),'buyer_bps':pick(ch.get('buyer_bps'),cf.get('buyer_bps'),inf.get('buyer_bps')),'buyer_fixed':pick(ch.get('buyer_fixed'),cf.get('buyer_fixed'),inf.get('buyer_fixed'))}
 for g,p in [(money,'money'),(fees,'fees')]:
  for k,v in g.items():
   if v is None: errors.append(p+'.'+k+' unavailable')
 c=raw.get('catalog'); rows=a(c) if isinstance(c,list) else a(d(c).get('items')); catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in a(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':n(x.get('cost')),'storage_cost':n(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
 rules={'storage_per_day_bps':pick(ir.get('storage_per_day_bps'),rs.get('storage_per_day_bps')),'goods_hold_seconds':pick(ir.get('goods_hold_seconds'),rs.get('goods_hold_seconds'))}; due={'storage_due_credits':pick(ir.get('storage_due_credits'),rs.get('storage_due_credits')),'forum_due_credits':pick(ir.get('forum_due_credits'),rs.get('forum_due_credits'))}; la=d(inv.get('launch')); launch={'capital_credits':pick(inv.get('capital_credits'),la.get('capital_credits')),'acquired_units':pick(inv.get('acquired_units'),la.get('acquired_units')),'spent_credits':pick(inv.get('spent_credits'),la.get('spent_credits'))}
 for g in (rules,due,launch):
  for k,v in g.items():
   if v is None: errors.append(k+' unavailable')
 ot=rs.get('opens_at'); nxt=ot if isinstance(ot,int) and ot>now else (now if rs.get('open') is True else None)
 if nxt is None: errors.append('next_supply_at unavailable')
 dm=raw.get('demand'); sig=a(dm) if isinstance(dm,list) else a(d(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
 t=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(t,encoding='utf-8'); (root/'observed.json').write_text(t,encoding='utf-8'); return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
