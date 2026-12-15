import json,time,httpx,datetime
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except Exception:return None
def stamp(x):
 n=num(x)
 if n is not None:return n
 if isinstance(x,str):
  try:return int(datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp())
  except Exception:return None
 return None
def value(o,keys):
 o=d(o)
 for k in keys:
  if k in o:
   v=o[k]
   if isinstance(v,dict):
    for q in ('credits','credit','amount','value','total','count','wei','seconds','bps'):
     n=num(v.get(q))
     if n is not None:return n
   else:
    n=num(v)
    if n is not None:return n
 return None
def listof(x,key):
 if isinstance(x,list):return x
 return x.get(key,[]) if isinstance(x,dict) and isinstance(x.get(key),list) else []
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 contracts=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in contracts:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); bal=d(inv.get('balance')); start=d(inv.get('start')); rules=d(inv.get('restock')); win=d(raw.get('restock')); rpc={}; balance_wei=None
 try:
  r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();balance_wei=num(rpc.get('result'))
 except Exception:errs.append('balance_wei:unverified')
 def req(k,v,positive=False):
  if v is None or (positive and v<1):errs.append('unverified:'+k)
  return v
 credit_wei=req('credit_wei',ch.get('credit_wei'),True)
 gas=req('gas_reserve_wei',inv.get('gas_reserve_wei',inv.get('gasReserveWei')))
 pending=req('pending_outgoing_wei',inv.get('pending_outgoing_wei',inv.get('pendingOutgoingWei')))
 buyer_bps=req('buyer_bps',ch.get('buyer_bps',ch.get('buyerBps')));buyer_fixed=req('buyer_fixed',ch.get('buyer_fixed',ch.get('buyerFixed')))
 storage=req('storage_per_day_bps',rules.get('storage_per_day_bps',rules.get('storagePerDayBps')))
 hold=req('goods_hold_seconds',rules.get('goods_hold_seconds',rules.get('goodsHoldSeconds')),True)
 storage_due=req('storage_due_credits',inv.get('storage_due_credits',inv.get('storageDueCredits')))
 forum_due=req('forum_due_credits',d(raw.get('forum')).get('forum_due_credits'))
 capital=req('capital_credits',value(start,('capital_credits','initial_capital','received_capital','capital')))
 acquired=req('acquired_units',value(start,('acquired_units','lifetime_acquired_units','acquired')))
 spent=req('spent_credits',value(start,('spent_credits','lifetime_spent_credits','spent')))
 nxt=stamp(win.get('opens_at',win.get('opensAt',win.get('next_supply_at'))))
 if nxt is None or nxt<=now:errs.append('next_supply_at:stale_or_unverified');nxt=None
 catalog={}
 for x in listof(raw.get('catalog'),'items') if isinstance(raw.get('catalog'),dict) else listof(raw.get('catalog'),'items'):
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in inv.get('units',[]):
  if isinstance(u,dict) and u.get('unit') is not None:
   cert=d(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':num(u.get('cost')),'storage_cost':num(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':credit_wei,'balance_wei':balance_wei,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':num(ch.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':raw.get('demand') if isinstance(raw.get('demand'),list) else d(raw.get('demand')).get('signals',[]),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
