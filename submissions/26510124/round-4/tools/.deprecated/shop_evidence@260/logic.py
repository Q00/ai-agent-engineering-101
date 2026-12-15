import json,time,httpx,datetime
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None
def get(o,keys):
 if isinstance(o,dict):
  for k in keys:
   if k in o:
    v=o[k]; n=N(v)
    if n is not None:return n
    if isinstance(v,dict):
     for q in ('credits','credit','amount','value','total','count','wei','seconds','bps','units'):
      n=N(v.get(q))
      if n is not None:return n
  for v in o.values():
   if isinstance(v,dict):
    n=get(v,keys)
    if n is not None:return n
 return None
def arr(x):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ('items','signals','units','data','results','catalog','demand'):
   if isinstance(x.get(k),list):return x[k]
 return []
def stamp(x):
 n=N(x)
 if n is not None:return n
 if isinstance(x,str):
  try:return int(datetime.datetime.fromisoformat(x.replace('Z','+00:00')).timestamp())
  except:pass
 return None
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e:raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw.get('chain'));inv=D(raw.get('inventory'));rest=D(raw.get('restock'));start=D(inv.get('start'))
 try:
  r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();bw=N(rpc.get('result'))
 except Exception:rpc={};bw=None;errs.append('balance_wei:unverified')
 def req(k,v,pos=False):
  if v is None or (pos and v<1):errs.append('unverified:'+k)
  return v
 cw=req('credit_wei',get(ch,('credit_wei','creditWei')),True)
 # A zero pending reservation is valid only after checking all durable local intent files.
 pending=None
 intents=[]
 for fn in ('purchase_intents.json','refunds.json','checkout.json','checkouts.json'):
  p=root/fn
  if p.exists():
   try:intents.append(json.loads(p.read_text(encoding='utf8')))
   except:errs.append('local_intent:'+fn)
 if not intents: pending=0
 else: pending=req('pending_outgoing_wei',get(inv,('pending_outgoing_wei','pendingOutgoingWei')))
 gas=req('gas_reserve_wei',get(inv,('gas_reserve_wei','gasReserveWei')))
 bb=req('buyer_bps',get(ch,('buyer_bps','buyerBps')));bf=req('buyer_fixed',get(ch,('buyer_fixed','buyerFixed')))
 sd=req('storage_due_credits',get(inv,('storage_due_credits','storageDueCredits')))
 fd=req('forum_due_credits',get(raw.get('forum'),('forum_due_credits','forumDueCredits')))
 sp=req('storage_per_day_bps',get(inv,('storage_per_day_bps','storagePerDayBps')));hold=req('goods_hold_seconds',get(inv,('goods_hold_seconds','goodsHoldSeconds')),True)
 cap=req('capital_credits',get(start,('capital_credits','initial_capital','received_capital','capital')));acq=req('acquired_units',get(start,('acquired_units','lifetime_acquired_units','acquired')));spent=req('spent_credits',get(start,('spent_credits','lifetime_spent_credits','spent')))
 nxt=stamp(rest.get('opens_at',rest.get('opensAt',rest.get('next_supply_at'))))
 if nxt is None or nxt<=now:errs.append('next_supply_at:stale_or_unverified');nxt=None
 cats={}
 for x in arr(raw.get('catalog')):
  if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in arr(inv.get('units')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cats,'units':units,'sales':[],'demand_signals':arr(raw.get('demand')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':cap,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
