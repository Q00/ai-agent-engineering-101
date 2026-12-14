import json,time,httpx
from pathlib import Path
def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x);return v if v>=0 else None
 except:return None
def F(x,keys):
 if isinstance(x,dict):
  for k in keys:
   v=N(x.get(k))
   if v is not None:return v
  for z in x.values():
   v=F(z,keys)
   if v is not None:return v
 if isinstance(x,list):
  for z in x:
   v=F(z,keys)
   if v is not None:return v
 return None
def run(args,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};er=[]
 for n,path,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if a else {};r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e:raw[n]={'error':str(e)};er.append('http:'+n)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rs=D(raw.get('restock'));fo=D(raw.get('forum'));rpc={};bal=None
 try:
  r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();bal=N(D(rpc).get('result'))
 except Exception as e:er.append('rpc:'+str(e))
 if bal is None:er.append('balance_wei:unverified')
 gas=F(iv,['gas_reserve_wei']);pending=F(iv,['pending_outgoing_wei']);bb=F(iv,['buyer_bps']);bf=F(iv,['buyer_fixed']);sb=F(iv,['storage_per_day_bps']);hold=F(iv,['goods_hold_seconds']);sd=F(iv,['storage_due_credits','storage_due']);fd=F(fo,['forum_due_credits','due_credits']);acq=F(iv,['acquired_units','confirmed_units']);spent=F(iv,['spent_credits','confirmed_spent']);cap=F(iv,['capital_credits'])
 for k,v in {'gas_reserve_wei':gas,'pending_outgoing_wei':pending,'buyer_bps':bb,'buyer_fixed':bf,'storage_per_day_bps':sb,'goods_hold_seconds':hold,'storage_due_credits':sd,'forum_due_credits':fd,'acquired_units':acq,'spent_credits':spent}.items():
  if v is None or k=='goods_hold_seconds' and v<1:er.append('unverified:'+k)
 nxt=F(rs,['next_supply_at','opens_at'])
 if nxt is None or nxt<now:nxt=None;er.append('next_supply_at:unverified')
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else L(D(dm).get('signals'));want={str(x.get('sku')) for x in sig if isinstance(x,dict) and x.get('sku') is not None};units=[]
 for x in L(iv.get('units')):
  if not isinstance(x,dict) or x.get('unit') is None:continue
  want.add(str(x.get('sku')));c=D(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
 ca=raw.get('catalog');rows=ca if isinstance(ca,list) else L(D(ca).get('items'));catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not want or str(x['sku']) in want):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':sb,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(er))},'launch':{'capital_credits':cap,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}