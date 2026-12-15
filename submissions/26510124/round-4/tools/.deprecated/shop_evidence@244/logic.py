import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def num(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def nested(x,names):
 if isinstance(x,dict):
  for n in names:
   if n in x:
    v=x[n]
    if isinstance(v,dict):
     for q in ('credits','amount','value','wei','count'): 
      z=num(v.get(q))
      if z is not None:return z
    else:
     z=num(v)
     if z is not None:return z
  for v in x.values():
   z=nested(v,names)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=nested(v,names)
   if z is not None:return z
 return None
def items(x):
 if isinstance(x,list): return x
 if isinstance(x,dict):
  for k in ('items','catalog','products','goods','data'):
   if k in x:return items(x[k])
 return [x] if isinstance(x,dict) and x.get('sku') is not None else []
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 contracts=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in contracts:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rw=D(raw.get('restock'));bal=None;rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=num(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 def req(label,src,names,positive=False):
  v=nested(src,names)
  if v is None or (positive and v<1): errs.append('unverified:'+label)
  return v
 gas=req('gas_reserve_wei',[iv],['gas_reserve_wei','gas_reserve']);pending=req('pending_outgoing_wei',[iv],['pending_outgoing_wei','pending_outgoing']);bb=req('buyer_bps',[iv],['buyer_bps','buyer_fee_bps']);bf=req('buyer_fixed',[iv],['buyer_fixed','buyer_fee_credits']);storage=req('storage_due_credits',[iv],['storage_due_credits','storage_due']);forum=req('forum_due_credits',[iv],['forum_due_credits','forum_due']);rate=req('storage_per_day_bps',[iv],['storage_per_day_bps','storage_bps']);hold=req('goods_hold_seconds',[iv],['goods_hold_seconds','hold_seconds'],True)
 capital=num(iv.get('balance'))
 if capital is None: errs.append('unverified:capital_credits')
 start=D(iv.get('start')); acquired=num(start.get('acquired_units')); spent=num(start.get('spent_credits'))
 if acquired is None: errs.append('unverified:acquired_units')
 if spent is None: errs.append('unverified:spent_credits')
 opens=num(rw.get('opens_at')); closes=num(rw.get('closes_at')); nxt=opens if opens is not None and opens>now else None
 if nxt is None: errs.append('next_supply_at:stale_or_unverified')
 cat={}
 for x in items(raw.get('catalog'))[:96]:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':num(u.get('cost')),'storage_cost':num(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':num(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':num(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':rate,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'restock_window':{'open':rw.get('open'),'opens_at':opens,'closes_at':closes},'inventory_balance':iv.get('balance'),'inventory_start':iv.get('start')},ensure_ascii=False),encoding='utf8')
 for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
