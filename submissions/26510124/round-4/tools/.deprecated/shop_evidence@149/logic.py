import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None
def F(*xs):
 for x in xs:
  v=I(x)
  if v is not None:return v
 return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; err=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}; r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)}; err.append(name+': '+str(e))
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rpc=ch.get('rpc')
 if isinstance(rpc,str) and rpc.startswith(('http://','https://')):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12); q.raise_for_status(); raw['rpc_balance']=q.json()
  except Exception as e: raw['rpc_balance']={'error':str(e)}; err.append('rpc_balance: '+str(e))
 else: err.append('chain.rpc unavailable')
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
 rb=D(raw.get('rpc_balance')); hx=rb.get('result'); bal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 m0=D(inv.get('money')); cm=D(ch.get('money')); f0=D(inv.get('fees')); cf=D(ch.get('fees')); ri=D(inv.get('restock')); rs=D(raw.get('restock')); r0=D(inv.get('rules')); la0=D(inv.get('launch'))
 money={'credit_wei':F(ch.get('credit_wei'),inv.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':F(inv.get('gas_reserve_wei'),m0.get('gas_reserve_wei'),ch.get('gas_reserve_wei'),cm.get('gas_reserve_wei')),'pending_outgoing_wei':F(inv.get('pending_outgoing_wei'),m0.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'),cm.get('pending_outgoing_wei'))}
 fees={'seller_bps':F(ch.get('market_fee_bps'),cf.get('seller_bps')),'seller_fixed':F(ch.get('network_fee_credits'),cf.get('seller_fixed')),'buyer_bps':F(ch.get('buyer_bps'),cf.get('buyer_bps'),f0.get('buyer_bps')),'buyer_fixed':F(ch.get('buyer_fixed'),cf.get('buyer_fixed'),f0.get('buyer_fixed'))}
 z=raw.get('catalog'); rows=L(z) if isinstance(z,list) else L(D(z).get('items')); catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':F(x.get('storage_cost'),x.get('accrued_storage_credits')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list): err.append('inventory.units unavailable')
 rules={'storage_per_day_bps':F(r0.get('storage_per_day_bps'),ri.get('storage_per_day_bps'),inv.get('storage_per_day_bps')),'goods_hold_seconds':F(r0.get('goods_hold_seconds'),ri.get('goods_hold_seconds'),inv.get('goods_hold_seconds'))}
 due={'storage_due_credits':F(inv.get('storage_due_credits'),ri.get('storage_due_credits')),'forum_due_credits':F(inv.get('forum_due_credits'),ri.get('forum_due_credits'))}
 launch={'capital_credits':F(inv.get('capital_credits'),la0.get('capital_credits')),'acquired_units':F(inv.get('acquired_units'),la0.get('acquired_units')),'spent_credits':F(inv.get('spent_credits'),la0.get('spent_credits'))}
 for group,prefix in [(money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')]:
  for k,v in group.items():
   if v is None: err.append(prefix+'.'+k+' unavailable')
 nxt=F(rs.get('opens_at'),rs.get('next_supply_at'))
 if nxt is None and rs.get('open') is True:nxt=now
 if nxt is None:err.append('next_supply_at unavailable')
 try: old=json.loads((root/'evidence.json').read_text())
 except Exception: old={}
 dm=raw.get('demand'); sig=L(dm) if isinstance(dm,list) else L(D(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
 t=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(t,encoding='utf-8'); (root/'observed.json').write_text(t,encoding='utf-8'); return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
