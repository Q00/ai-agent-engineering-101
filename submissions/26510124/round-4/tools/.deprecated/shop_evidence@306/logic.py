import json,time,httpx
from pathlib import Path

def iv(x):
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None

def run(args,kit):
 now=int(time.time());d=Path('state/shop');d.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for k,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   r=httpx.get(kit.market+p,headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {},timeout=15);r.raise_for_status();raw[k]=r.json()
  except Exception as ex:raw[k]=None;errs.append(k+':'+str(ex))
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {};inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {};win=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 bal=gp=None;rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=iv(rpc.get('result'))
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);q.raise_for_status();gp=iv(q.json().get('result'))
  if bal is None or gp is None:errs.append('rpc:missing result')
 except Exception as ex:errs.append('rpc:'+str(ex))
 files={}
 for fn in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  p=d/fn
  if p.exists():
   try:files[fn]=json.loads(p.read_text())
   except Exception:files[fn]=None;errs.append('local:'+fn)
  else:files[fn]=None
 # Local files alone do not establish complete chain and market history.
 complete=False
 ca=raw.get('catalog');arr=ca if isinstance(ca,list) else (ca.get('items') if isinstance(ca,dict) else None)
 if not isinstance(arr,list):errs.append('catalog:invalid shape');arr=[]
 cat={str(x.get('sku')):{'kind':x.get('kind'),'name':x.get('name'),'list_price':iv(x.get('list_price'))} for x in arr if isinstance(x,dict) and x.get('sku') is not None}
 units=[]
 if not isinstance(inv.get('units'),list):errs.append('inventory:missing units')
 for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   c=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':iv(x.get('cost')),'storage_cost':iv(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 opens=iv(win.get('opens_at'));closes=iv(win.get('closes_at'));is_open=win.get('open') is True
 if is_open and opens is not None and closes is not None and opens<=now<closes:nxt=now
 elif not is_open and opens is not None and opens>=now:nxt=opens
 else:nxt=None;errs.append('restock:invalid_or_stale_window')
 net=iv(ch.get('network_fee_credits'))
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':iv(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gp*300000 if gp is not None else None,'pending_outgoing_wei':None},'gas_calculation':{'gas_price_wei':gp,'gas_limit_bound':300000},'fees':{'seller_bps':iv(ch.get('market_fee_bps')),'seller_fixed':net//2 if net is not None else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':iv(inv.get('storage_due_with_next_lot')),'forum_due_credits':None,'rules':{'storage_per_day_bps':round(inv.get('storage_per_day')*10000) if isinstance(inv.get('storage_per_day'),(int,float)) else None,'goods_hold_seconds':int(inv.get('goods_lose_a_grade_every_hours')*3600) if isinstance(inv.get('goods_lose_a_grade_every_hours'),(int,float)) else None},'supply_window':{'opens_at':opens,'closes_at':closes,'open':is_open},'next_supply_at':nxt,'catalog':{str(u['sku']):cat[str(u['sku'])] for u in units if str(u.get('sku')) in cat},'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':[{'id':'reconciliation','kind':'tool_failure'}]},'launch':{'capital_credits':iv(inv.get('start')),'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':errs}
 (d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc,'reconciliation':{'files':files,'complete':complete}},ensure_ascii=False,separators=(',',':')))
 for f in ['evidence.json','observed.json']:(d/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete','observed_at':now,'errors':errs,'unresolved':len(e['service']['unresolved']),'units':len(units),'catalog':len(cat)}