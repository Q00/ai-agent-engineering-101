import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x); return v if v>=0 else None
 except: return None
def val(*xs):
 for x in xs:
  v=N(x)
  if v is not None:return v
 return None
def getfield(x,name):
 if isinstance(x,dict): return x.get(name)
 if isinstance(x,list):
  for y in x:
   if isinstance(y,dict) and name in y:return y[name]
 return None
def run(a,k):
 t=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for key,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();raw[key]=r.json()
  except Exception as e: raw[key]={'error':str(e)};err.append('http:'+key)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));ac=D(iv.get('account'));st=D(iv.get('start'));rs=D(iv.get('restock'));fee=D(iv.get('fees'));rule=D(iv.get('rules'));charge=iv.get('charges')
 rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=N(rpc.get('result'))
 except Exception:err.append('balance_wei:unverified')
 def F(name,*xs):
  v=val(*xs)
  if v is None:err.append('unverified:'+name)
  return v
 gas=F('gas_reserve_wei',iv.get('gas_reserve_wei'),ac.get('gas_reserve_wei'));pending=F('pending_outgoing_wei',iv.get('pending_outgoing_wei'),ac.get('pending_outgoing_wei'))
 bb=F('buyer_bps',iv.get('buyer_bps'),fee.get('buyer_bps'));bf=F('buyer_fixed',iv.get('buyer_fixed'),fee.get('buyer_fixed'))
 sp=F('storage_per_day_bps',iv.get('storage_per_day_bps'),rs.get('storage_per_day_bps'),rule.get('storage_per_day_bps'));hold=F('goods_hold_seconds',iv.get('goods_hold_seconds'),rs.get('goods_hold_seconds'),rule.get('goods_hold_seconds'))
 sd=F('storage_due_credits',iv.get('storage_due_credits'),getfield(charge,'storage_due_credits'));fd=F('forum_due_credits',iv.get('forum_due_credits'),getfield(charge,'forum_due_credits'),D(raw.get('forum')).get('due_credits'))
 cap=F('capital_credits',iv.get('capital_credits'),st.get('capital_credits'));acq=F('acquired_units',iv.get('acquired_units'),st.get('acquired_units'),rs.get('acquired_units'));spent=F('spent_credits',iv.get('spent_credits'),st.get('spent_credits'),rs.get('spent_credits'))
 nxt=val(rs.get('opens_at'),D(raw.get('restock')).get('opens_at'))
 if nxt is None or nxt<=t:err.append('next_supply_at:stale_or_unverified')
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog');rows=rows if isinstance(rows,list) else D(rows).get('items',[]);cat={}
 for x in rows[:96] if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':t,'source':k.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':t,'unresolved':sorted(set(err))},'launch':{'capital_credits':cap,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':k.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for z in ('evidence.json','observed.json'):(root/z).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
