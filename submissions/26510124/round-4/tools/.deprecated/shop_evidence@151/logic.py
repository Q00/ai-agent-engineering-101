import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def l(x): return x if isinstance(x,list) else []
def i(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0) else None
def pick(*xs):
 for x in xs:
  v=i(x)
  if v is not None:return v
 return None

def run(args,kit):
 now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};er=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {};r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[name]=r.json()
  except Exception as e:raw[name]={'error':str(e)};er.append(name+': '+str(e))
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rpc=ch.get('rpc')
 if isinstance(rpc,str) and rpc.startswith(('http://','https://')):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);q.raise_for_status();raw['rpc_balance']=q.json()
  except Exception as e:raw['rpc_balance']={'error':str(e)};er.append('rpc_balance: '+str(e))
 else:er.append('chain.rpc unavailable')
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 rb=d(raw.get('rpc_balance'));hx=rb.get('result');chain_bal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
 cw=i(ch.get('credit_wei'),True); im=d(inv.get('money'));ir=d(inv.get('restock'));rs=d(raw.get('restock')); fees=d(inv.get('fees'));cf=d(ch.get('fees'));rules=d(inv.get('rules'));la=d(inv.get('launch'))
 bal=i(inv.get('balance')); balwei=chain_bal
 if bal is not None and cw is not None: balwei=bal*cw
 money={'credit_wei':cw,'balance_wei':balwei,'gas_reserve_wei':pick(inv.get('gas_reserve_wei'),im.get('gas_reserve_wei'),ch.get('gas_reserve_wei')),'pending_outgoing_wei':pick(inv.get('pending_outgoing_wei'),im.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'))}
 money['balance_wei']=balwei
 f={'seller_bps':pick(ch.get('market_fee_bps'),cf.get('seller_bps')),'seller_fixed':pick(ch.get('network_fee_credits'),cf.get('seller_fixed')),'buyer_bps':pick(ch.get('buyer_bps'),cf.get('buyer_bps'),fees.get('buyer_bps')),'buyer_fixed':pick(ch.get('buyer_fixed'),cf.get('buyer_fixed'),fees.get('buyer_fixed'))}
 z=raw.get('catalog');rows=l(z) if isinstance(z,list) else l(d(z).get('items'));cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
 units=[]
 for x in l(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   c=d(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':i(x.get('cost')),'storage_cost':pick(x.get('storage_cost'),x.get('accrued_storage_credits')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(inv.get('units'),list):er.append('inventory.units unavailable')
 due={'storage_due_credits':pick(inv.get('storage_due_credits'),ir.get('storage_due_credits'),ir.get('storage_due')),'forum_due_credits':pick(inv.get('forum_due_credits'),ir.get('forum_due_credits'),ir.get('forum_due'))}
 ru={'storage_per_day_bps':pick(rules.get('storage_per_day_bps'),ir.get('storage_per_day_bps')),'goods_hold_seconds':pick(rules.get('goods_hold_seconds'),ir.get('goods_hold_seconds'))}
 launch={'capital_credits':pick(inv.get('capital_credits'),la.get('capital_credits')),'acquired_units':pick(inv.get('acquired_units'),la.get('acquired_units')),'spent_credits':pick(inv.get('spent_credits'),la.get('spent_credits'))}
 for g,n in [(money,'money'),(f,'fees'),(ru,'rules'),(due,'due'),(launch,'launch')]:
  for k,v in g.items():
   if v is None:er.append(n+'.'+k+' unavailable')
 nxt=pick(rs.get('next_supply_at'));open_now=rs.get('open') is True
 if nxt is None and not open_now:er.append('next_supply_at unavailable')
 if nxt is not None and nxt<=now: nxt=None;er.append('next_supply_at stale')
 try:old=json.loads((p/'evidence.json').read_text())
 except Exception:old={}
 dm=raw.get('demand');sig=l(dm) if isinstance(dm,list) else l(d(dm).get('signals'))
 ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':f,**due,'rules':ru,'next_supply_at':nxt,'catalog':cat,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(er))},'launch':launch}
 t=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(t,encoding='utf8');(p/'observed.json').write_text(t,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(cat)}
