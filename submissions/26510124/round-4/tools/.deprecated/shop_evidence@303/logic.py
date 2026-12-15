import json,time,httpx
from pathlib import Path

def num(x):
 try:
  if x is None or isinstance(x,bool): return None
  return int(x,0) if isinstance(x,str) else int(x)
 except: return None

def run(args,kit):
 t=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
  try:
   r=httpx.get(kit.market+path,headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {},timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]=None;errors.append(name+':'+str(e))
 ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {};iv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {};rw=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
 balance=None;gp=None;rpc={}
 try:
  r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();balance=num(rpc.get('result'))
  r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':2,'method':'eth_gasPrice','params':[]},timeout=15);r.raise_for_status();gp=num(r.json().get('result'))
  if balance is None or gp is None: errors.append('rpc:invalid result')
 except Exception as e:errors.append('rpc:'+str(e))
 files={}
 for name in ['intents.json','purchases.json','refunds.json','payments.json','settlements.json']:
  try:files[name]=json.loads((root/name).read_text())
  except FileNotFoundError:pass
  except Exception as ex:errors.append('local:'+name+':'+str(ex))
 items=raw.get('catalog');items=items if isinstance(items,list) else next((items[k] for k in ('items','catalog','results') if isinstance(items,dict) and isinstance(items.get(k),list)),None)
 if items is None:errors.append('catalog:invalid_shape');items=[]
 catalog={str(x['sku']):{'kind':x.get('kind'),'name':x.get('name'),'list_price':num(x.get('list_price'))} for x in items if isinstance(x,dict) and x.get('sku') is not None}
 units=[]
 for x in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(x,dict) and x.get('unit') is not None:
   cert=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':str(x['unit']),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':t,'cost':num(x.get('cost')),'storage_cost':num(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
 if not isinstance(iv.get('units'),list):errors.append('inventory:invalid_units')
 opens=num(rw.get('opens_at'));closes=num(rw.get('closes_at'));next_supply=opens if opens is not None and (opens>t or (rw.get('open') is True and closes is not None and opens<=t<closes)) else None
 fee=num(ch.get('network_fee_credits'));sp=iv.get('storage_per_day');hold=iv.get('goods_lose_a_grade_every_hours')
 e={'round':4,'observed_at':t,'source':kit.market,'money':{'credit_wei':num(ch.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gp*300000 if gp is not None else None,'pending_outgoing_wei':None},'fees':{'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':fee//2 if fee is not None and fee%2==0 else None,'buyer_bps':None,'buyer_fixed':None},'storage_due_credits':num(iv.get('storage_due_with_next_lot')),'forum_due_credits':None,'rules':{'storage_per_day_bps':int(sp*10000) if isinstance(sp,(int,float)) and not isinstance(sp,bool) else None,'goods_hold_seconds':int(hold*3600) if isinstance(hold,(int,float)) and not isinstance(hold,bool) else None},'next_supply_at':next_supply,'supply_window':{'round':rw.get('round'),'open':rw.get('open'),'opens_at':opens,'closes_at':closes},'catalog':{str(u['sku']):catalog[str(u['sku'])] for u in units if str(u.get('sku')) in catalog},'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':t,'unresolved':[{'id':'reconciliation','kind':'tool_failure'}]},'launch':{'capital_credits':num(iv.get('start')),'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':errors}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'raw':raw,'rpc_balance':rpc,'gas_reserve_inputs':{'gas_price_wei':gp,'gas_limit':300000},'reconciliation':{'files':files,'complete':False}},ensure_ascii=False,separators=(',',':')))
 (root/'evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
 observed=dict(e);observed['catalog']=catalog
 (root/'observed.json').write_text(json.dumps(observed,ensure_ascii=False,separators=(',',':')))
 return {'status':'incomplete' if errors or e['service']['unresolved'] else 'ok','observed_at':t,'errors':errors,'unresolved':1,'units':len(units),'catalog':len(catalog),'evidence_catalog':len(e['catalog'])}