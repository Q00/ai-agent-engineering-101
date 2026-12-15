import json,time,httpx
from pathlib import Path

def iv(x):
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None

def run(args,kit):
 now=int(time.time());d=Path('state/shop');d.mkdir(parents=True,exist_ok=True);raw={};errs=[];received=None
 old={}
 try:old=json.loads((d/'evidence_raw.json').read_text())
 except Exception:pass
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   headers={'Cache-Control':'no-cache, no-store','Pragma':'no-cache'}
   if auth:headers['Authorization']='Bearer '+kit.token('shop')
   r=httpx.get(kit.market+path,headers=headers,params={'_fresh':str(time.time_ns())},timeout=12);r.raise_for_status();raw[name]=r.json()
   if name=='restock':received=time.time()
  except Exception as ex:raw[name]=None;errs.append(name+':'+str(ex))
 if isinstance(old.get('raw'),dict) and 'ledger' in old['raw']:raw['ledger']=old['raw']['ledger']
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {};inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {};win=raw.get('restock') if isinstance(raw.get('restock'),dict) else {};wallet=kit.address('shop');responses={};diagnostics={}
 for name,method,params in [('balance','eth_getBalance',[wallet,'latest']),('gas','eth_gasPrice',[]),('nonce_latest','eth_getTransactionCount',[wallet,'latest']),('nonce_pending','eth_getTransactionCount',[wallet,'pending'])]:
  attempts=[];value=None
  for i in range(3 if name=='gas' else 1):
   try:
    r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':i+1,'method':method,'params':params},timeout=10);r.raise_for_status();v=r.json();attempts.append(v)
    if not isinstance(v,dict) or iv(v.get('result')) is None:raise ValueError('missing or invalid RPC result')
    value=v;break
   except Exception as ex:
    if not attempts or attempts[-1] is not locals().get('v'):attempts.append({'transport_error':str(ex)})
  responses[name]=value;diagnostics[name]=attempts
  if value is None:errs.append('rpc:'+name+':missing or invalid RPC result')
 def val(n):return iv(responses[n].get('result')) if responses[n] else None
 files={}
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  p=d/fn
  if p.exists():
   try:files[fn]=json.loads(p.read_text())
   except Exception:files[fn]=None;errs.append('local:'+fn)
  else:files[fn]=None
 ca=raw.get('catalog');arr=ca if isinstance(ca,list) else ca.get('items') if isinstance(ca,dict) else None
 if not isinstance(arr,list):errs.append('catalog:invalid shape');arr=[]
 cat={str(x['sku']):{'kind':x.get('kind'),'name':x.get('name'),'list_price':iv(x.get('list_price'))} for x in arr if isinstance(x,dict) and x.get('sku') is not None}
 units=[]
 if not isinstance(inv.get('units'),list):errs.append('inventory:missing units')
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':iv(x.get('cost')),'storage_cost':iv(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 opens=iv(win.get('opens_at'));closes=iv(win.get('closes_at'));mn=iv(win.get('now'));isopen=win.get('open') is True;nxt=None
 if received is not None and mn is not None and opens is not None and closes is not None and opens<closes:
  if isopen and opens<=mn<closes:nxt=int(received)
  elif not isopen and mn<opens:nxt=int(received+opens-mn)
  else:errs.append('restock:invalid_window')
 else:errs.append('restock:missing_window')
 net=iv(ch.get('network_fee_credits'));gp=val('gas')
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':iv(ch.get('credit_wei')),'balance_wei':val('balance'),'gas_reserve_wei':gp*300000 if gp is not None else None,'pending_outgoing_wei':None},'gas_calculation':{'gas_price_wei':gp,'gas_limit_bound':300000},'fees':{'seller_bps':iv(ch.get('market_fee_bps')),'seller_fixed':net//2 if net is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':iv(inv.get('storage_due_with_next_lot')),'forum_due_credits':None,'rules':{'storage_per_day_bps':round(inv['storage_per_day']*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(inv['goods_lose_a_grade_every_hours']*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'supply_window':{'opens_at':opens,'closes_at':closes,'open':isopen},'next_supply_at':nxt,'catalog':{str(u['sku']):cat[str(u['sku'])] for u in units if str(u.get('sku')) in cat},'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':[{'id':'reconciliation','kind':'tool_failure'}]},'launch':{'capital_credits':iv(inv.get('start')),'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':errs}
 data={'observed_at':now,'restock_received_at':received,'raw':raw,'rpc_balance':responses['balance'],'rpc_wallet':wallet,'rpc_nonce_latest':responses['nonce_latest'],'rpc_nonce_pending':responses['nonce_pending'],'rpc_diagnostics':diagnostics,'reconciliation':{'files':files,'complete':False}}
 (d/'evidence_raw.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
 for f in ['evidence.json','observed.json']:(d/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete','observed_at':now,'errors':errs,'unresolved':1,'units':len(units),'catalog':len(cat),'nonce_latest':val('nonce_latest'),'nonce_pending':val('nonce_pending'),'gas_price_wei':gp,'gas_rpc_attempts':diagnostics['gas']}
