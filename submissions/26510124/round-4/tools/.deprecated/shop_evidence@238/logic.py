import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x); return v if v>=0 else None
 except: return None
def scalar(x):
 if isinstance(x,dict):
  for k in ('credits','credit','amount','value','wei','seconds','bps'):
   if k in x:
    v=N(x[k])
    if v is not None:return v
 return N(x)
def find(names,*objs):
 if isinstance(names,str): names=(names,)
 for o in objs:
  if isinstance(o,dict):
   for name in names:
    if name in o:
     v=scalar(o[name])
     if v is not None:return v
   for v0 in o.values():
    if isinstance(v0,dict):
     v=find(names,v0)
     if v is not None:return v
  elif isinstance(o,list):
   for z in o:
    v=find(names,z)
    if v is not None:return v
 return None
def run(a,k):
 t=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for key,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();raw[key]=r.json()
  except Exception as e: raw[key]={'error':str(e)};errs.append('http:'+key)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));account=D(iv.get('account'));start=D(iv.get('start'));rest=D(iv.get('restock'));fees=D(iv.get('fees'));rules=D(iv.get('rules'));charges=iv.get('charges');forum=D(raw.get('forum'));rr=D(raw.get('restock'))
 rpc={};balance=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance=N(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 def F(label,names,*objs):
  v=find(names,*objs)
  if v is None: errs.append('unverified:'+label)
  return v
 gas=F('gas_reserve_wei',('gas_reserve_wei','gas_reserve','reserve_gas_wei'),iv,account)
 pending=F('pending_outgoing_wei',('pending_outgoing_wei','pending_outgoing','outgoing_pending_wei'),iv,account)
 bb=F('buyer_bps',('buyer_bps','buyer_fee_bps'),iv,account,fees);bf=F('buyer_fixed',('buyer_fixed','buyer_fee_credits'),iv,account,fees)
 sp=F('storage_per_day_bps',('storage_per_day_bps','storage_bps','storage_rate_bps'),iv,rest,rules)
 hold=F('goods_hold_seconds',('goods_hold_seconds','hold_seconds','goods_hold'),iv,rest,rules)
 storage=F('storage_due_credits',('storage_due_credits','storage_due','unpaid_storage_credits'),iv,charges,rest)
 forum_due=F('forum_due_credits',('forum_due_credits','forum_due','unpaid_forum_credits'),iv,charges,forum)
 capital=F('capital_credits',('capital_credits','initial_capital','starting_capital'),iv,start)
 acquired=F('acquired_units',('acquired_units','lifetime_acquired_units','total_acquired_units'),iv,start,rest)
 spent=F('spent_credits',('spent_credits','lifetime_spent_credits','total_spent_credits'),iv,start,rest)
 nxt=find(('opens_at','next_supply_at'),rest,rr)
 if nxt is None or nxt<=t: errs.append('next_supply_at:stale_or_unverified')
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog');rows=rows if isinstance(rows,list) else D(rows).get('items',[]);cat={}
 for x in rows[:96] if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 dm=raw.get('demand');signals=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':t,'source':k.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':t,'unresolved':sorted(set(errs))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':k.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for z in ('evidence.json','observed.json'):(root/z).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
