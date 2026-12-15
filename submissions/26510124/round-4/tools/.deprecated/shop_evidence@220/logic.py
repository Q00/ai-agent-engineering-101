import json,time,httpx
from pathlib import Path
def d(x):return x if isinstance(x,dict) else {}
def n(x):
 try:
  if x is None or isinstance(x,bool):return None
  v=int(x,0) if isinstance(x,str) else int(x);return v if v>=0 else None
 except:return None
def pick(o,ks):
 if isinstance(o,dict):
  for k in ks:
   v=n(o.get(k))
   if v is not None:return v
 return None
def run(a,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};u=[]
 for nm,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   r=httpx.get(kit.market+path,headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {},timeout=15);r.raise_for_status();raw[nm]=r.json()
  except Exception as e:raw[nm]={'error':str(e)};u.append('http:'+nm)
 ch=d(raw.get('chain'));iv=d(raw.get('inventory'));st=d(iv.get('start'));rr=d(iv.get('restock'));rs=d(raw.get('restock'));fo=d(raw.get('forum'));rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=n(d(rpc).get('result'))
 except Exception as e:u.append('rpc:'+str(e))
 if bal is None:u.append('balance_wei:unverified')
 vals={'gas_reserve_wei':pick(iv,['gas_reserve_wei']),'pending_outgoing_wei':pick(iv,['pending_outgoing_wei']),'buyer_bps':pick(iv,['buyer_bps']),'buyer_fixed':pick(iv,['buyer_fixed']),'storage_per_day_bps':pick(iv,['storage_per_day_bps']),'goods_hold_seconds':pick(iv,['goods_hold_seconds']),'storage_due_credits':pick(iv,['storage_due_credits','storage_due']),'forum_due_credits':pick(fo,['forum_due_credits','due_credits']),'capital_credits':pick(st,['capital_credits','credits']),'acquired_units':pick(st,['acquired_units','confirmed_units']),'spent_credits':pick(st,['spent_credits','confirmed_spent'])}
 for k,v in vals.items():
  if v is None or k=='goods_hold_seconds' and v<1:u.append('unverified:'+k)
 nxt=pick(rs,['opens_at','next_supply_at'])
 if nxt is None or nxt<now:nxt=None;u.append('next_supply_at:unverified')
 units=[]
 for x in iv.get('units',[]):
  if not isinstance(x,dict) or x.get('unit') is None:continue
  c=d(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 cat=raw.get('catalog');rows=cat if isinstance(cat,list) else d(cat).get('items',[]);catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else d(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':n(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':vals['gas_reserve_wei'],'pending_outgoing_wei':vals['pending_outgoing_wei']},'fees':{'seller_bps':n(ch.get('market_fee_bps')),'seller_fixed':n(ch.get('network_fee_credits')),'buyer_bps':vals['buyer_bps'],'buyer_fixed':vals['buyer_fixed']},'storage_due_credits':vals['storage_due_credits'],'forum_due_credits':vals['forum_due_credits'],'rules':{'storage_per_day_bps':vals['storage_per_day_bps'],'goods_hold_seconds':vals['goods_hold_seconds']},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(u))},'launch':{'capital_credits':vals['capital_credits'],'acquired_units':vals['acquired_units'],'spent_credits':vals['spent_credits']},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}