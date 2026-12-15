import json,time,httpx
from pathlib import Path

def iv(x):
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None

def run(args,kit):
 now=int(time.time());d=Path('state/shop');d.mkdir(parents=True,exist_ok=True);raw={};errs=[];received=None
 for k,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Cache-Control':'no-cache, no-store','Pragma':'no-cache'}
   if auth:h['Authorization']='Bearer '+kit.token('shop')
   r=httpx.get(kit.market+p,headers=h,params={'_fresh':str(time.time_ns())},timeout=15);r.raise_for_status();raw[k]=r.json()
   if k=='restock':received=time.time()
  except Exception as ex:raw[k]=None;errs.append(k+':'+str(ex))
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {};inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {};win=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 bal=gp=None;rpc={};latest=None;pending=None;wallet=kit.address('shop')
 for name,method,params,ident in [('balance','eth_getBalance',[wallet,'latest'],1),('gas','eth_gasPrice',[],2),('nonce_latest','eth_getTransactionCount',[wallet,'latest'],3),('nonce_pending','eth_getTransactionCount',[wallet,'pending'],4)]:
  try:
   r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':ident,'method':method,'params':params},timeout=15);r.raise_for_status();v=r.json()
   if not isinstance(v,dict) or iv(v.get('result')) is None:raise ValueError('missing or invalid RPC result')
   if name=='balance':rpc=v;bal=iv(v['result'])
   elif name=='gas':gp=iv(v['result'])
   elif name=='nonce_latest':latest=v
   else:pending=v
  except Exception as ex:errs.append('rpc:'+name+':'+str(ex))
 files={}
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  p=d/fn
  if p.exists():
   try:files[fn]=json.loads(p.read_text())
   except Exception:files[fn]=None;errs.append('local:'+fn)
  else:files[fn]=None
 ca=raw.get('catalog');arr=ca if isinstance(ca,list) else (ca.get('items') if isinstance(ca,dict) else None)
 if not isinstance(arr,list):errs.append('catalog:invalid shape');arr=[]
 cat={str(x.get('sku')):{'kind':x.get('kind'),'name':x.get('name'),'list_price':iv(x.get('list_price'))} for x in arr if isinstance(x,dict) and x.get('sku') is not None}
 units=[]
 if not isinstance(inv.get('units'),list):errs.append('inventory:missing units')
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':iv(x.get('cost')),'storage_cost':iv(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 opens=iv(win.get('opens_at'));closes=iv(win.get('closes_at'));market_now=iv(win.get('now'));is_open=win.get('open') is True;nxt=None
 if received is not None and market_now is not None and opens is not None and closes is not None and opens<closes:
  if is_open and opens<=market_now<closes:nxt=int(received)
  elif not is_open and market_now<opens:nxt=int(received+opens-market_now)
  else:errs.append('restock:invalid_window')
 else:errs.append('restock:missing_window')
 net=iv(ch.get('network_fee_credits'))
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':iv(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gp*300000 if gp is not None else None,'pending_outgoing_wei':None},'gas_calculation':{'gas_price_wei':gp,'gas_limit_bound':300000},'fees':{'seller_bps':iv(ch.get('market_fee_bps')),'seller_fixed':net//2 if net is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':iv(inv.get('storage_due_with_next_lot')),'forum_due_credits':None,'rules':{'storage_per_day_bps':round(inv.get('storage_per_day')*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(inv.get('goods_lose_a_grade_every_hours')*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'supply_window':{'opens_at':opens,'closes_at':closes,'open':is_open},'next_supply_at':nxt,'catalog':{str(u['sku']):cat[str(u['sku'])] for u in units if str(u.get('sku')) in cat},'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':[{'id':'reconciliation','kind':'tool_failure'}]},'launch':{'capital_credits':iv(inv.get('start')),'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':errs}
 (d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'restock_received_at':received,'raw':raw,'rpc_balance':rpc,'rpc_wallet':wallet,'rpc_nonce_latest':latest,'rpc_nonce_pending':pending,'reconciliation':{'files':files,'complete':False}},ensure_ascii=False,separators=(',',':')))
 for f in ['evidence.json','observed.json']:(d/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete','observed_at':now,'errors':errs,'unresolved':len(e['service']['unresolved']),'units':len(units),'catalog':len(cat),'nonce_latest':iv(latest.get('result')) if latest else None,'nonce_pending':iv(pending.get('result')) if pending else None}
