import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def pick(o,names):
 if isinstance(o,dict):
  for n in names:
   if n in o:
    v=o[n]
    if isinstance(v,dict):
     for q in ('credits','amount','value','wei'):
      if q in v and N(v[q]) is not None:return N(v[q])
    if N(v) is not None:return N(v)
 return None
def run(a,k):
 t=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};bad=[]
 for key,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();raw[key]=r.json()
  except Exception as e:raw[key]={'error':str(e)};bad.append('http:'+key)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));bal=D(iv.get('balance'));start=D(iv.get('start'));rest=D(iv.get('restock'));rules=D(iv.get('rules'));fees=D(iv.get('fees'));charges=iv.get('charges');forum=D(raw.get('forum'));rr=D(raw.get('restock'))
 rpc={};balance_wei=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance_wei=N(rpc.get('result'))
 except Exception:bad.append('balance_wei:unverified')
 def F(label,objs,names):
  v=None
  for o in objs:
   v=pick(o,names)
   if v is not None:break
  if v is None:bad.append('unverified:'+label)
  return v
 gas=F('gas_reserve_wei',[iv,bal],['gas_reserve_wei','gas_reserve']);pending=F('pending_outgoing_wei',[iv,bal],['pending_outgoing_wei','pending_outgoing'])
 bb=F('buyer_bps',[iv,fees],['buyer_bps']);bf=F('buyer_fixed',[iv,fees],['buyer_fixed'])
 sp=F('storage_per_day_bps',[iv,rest,rules],['storage_per_day_bps','storage_bps']);hold=F('goods_hold_seconds',[iv,rest,rules],['goods_hold_seconds','hold_seconds'])
 storage=F('storage_due_credits',[charges,iv,rest],['storage_due_credits','storage_due']);forum_due=F('forum_due_credits',[charges,forum],['forum_due_credits','forum_due'])
 capital=F('capital_credits',[start],['capital_credits','initial_capital']);acq=F('acquired_units',[start],['acquired_units','lifetime_acquired_units']);spent=F('spent_credits',[start],['spent_credits','lifetime_spent_credits'])
 nxt=pick(rest,['opens_at','next_supply_at']) or pick(rr,['opens_at','next_supply_at'])
 if nxt is None or nxt<=t:bad.append('next_supply_at:stale_or_unverified')
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog');rows=rows if isinstance(rows,list) else D(rows).get('items',[]);cat={}
 for x in rows[:96] if isinstance(rows,list) else []:
  if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
 dm=raw.get('demand');signals=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':t,'source':k.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':balance_wei,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':t,'unresolved':sorted(set(bad))},'launch':{'capital_credits':capital,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':k.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for z in ('evidence.json','observed.json'):(root/z).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
