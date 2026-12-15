import json,time,httpx
from pathlib import Path

def n(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None

def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   r=httpx.get(kit.market+path,headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {},timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as ex: raw[name]=None;errors.append(name+':'+str(ex))
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; win=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 rpc={}; bal=gas=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=n(rpc.get('result'))
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);q.raise_for_status();gas=n(q.json().get('result'))
 except Exception as ex: errors.append('rpc:'+str(ex))
 files={}; complete=True
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  p=root/fn
  if p.exists():
   try: files[fn]=json.loads(p.read_text())
   except Exception as ex: complete=False;errors.append('local:'+fn+':'+str(ex))
  else: files[fn]=[]
 if any(files[k] for k in files): complete=False
 cr=raw.get('catalog'); arr=cr if isinstance(cr,list) else (cr.get('items') if isinstance(cr,dict) else None); catalog={}
 if isinstance(arr,list):
  for x in arr:
   if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={'kind':x.get('kind'),'name':x.get('name'),'list_price':n(x.get('list_price'))}
 else: errors.append('catalog:invalid_shape')
 units=[]
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':n(x.get('cost')),'storage_cost':n(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 opens=n(win.get('opens_at')); closes=n(win.get('closes_at')); nxt=opens if win.get('open') is True and opens is not None and (closes is None or now<closes) else None
 if nxt is None: errors.append('restock:no_current_window')
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':n(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas*300000 if gas is not None else None,'pending_outgoing_wei':0 if complete else None},'fees':{'seller_bps':n(ch.get('market_fee_bps')),'seller_fixed':(n(ch.get('network_fee_credits'))//2 if n(ch.get('network_fee_credits')) is not None else None),'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':n(inv.get('storage_due_with_next_lot')),'forum_due_credits':0 if complete else None,'rules':{'storage_per_day_bps':int(inv.get('storage_per_day',0)*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(inv.get('goods_lose_a_grade_every_hours',0)*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'next_supply_at':nxt,'catalog':{str(u['sku']):catalog[str(u['sku'])] for u in units if str(u.get('sku')) in catalog},'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':([] if complete else [{'id':'reconciliation','kind':'tool_failure'}])},'launch':{'capital_credits':n(inv.get('start')),'acquired_units':0 if complete else None,'spent_credits':0 if complete else None},'operations_metrics':{},'errors':errors}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 (root/'evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')));(root/'observed.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'ok' if not errors and not e['service']['unresolved'] else 'incomplete','observed_at':now,'errors':errors,'unresolved':len(e['service']['unresolved']),'units':len(units),'catalog':len(catalog)}