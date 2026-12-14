import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=0 else None
 except: return None
def pick(*xs):
 for x in xs:
  v=I(x)
  if v is not None:return v
 return None
def run(a,kit):
 now=int(time.time());p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rs=D(raw.get('restock'));ac=D(iv.get('account'));st=D(iv.get('start'));ri=D(iv.get('restock'));rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=I(D(rpc).get('result'))
 except Exception as e: errs.append('rpc:'+str(e))
 if bal is None: errs.append('balance_wei:unverified')
 def field(name,*src):
  v=pick(*[D(x).get(name) for x in src])
  if v is None: errs.append('unverified:'+name)
  return v
 gas=field('gas_reserve_wei',iv,ac);pending=field('pending_outgoing_wei',iv,ac);bb=field('buyer_bps',iv,ac);bf=field('buyer_fixed',iv,ac)
 sb=field('storage_per_day_bps',iv,ri);hold=field('goods_hold_seconds',iv,ri);storage=field('storage_due_credits',iv,ri)
 capital=pick(iv.get('capital_credits'),st.get('capital_credits'),iv.get('balance')); acquired=pick(iv.get('acquired_units'),st.get('acquired_units'),ri.get('acquired_units')); spent=pick(iv.get('spent_credits'),st.get('spent_credits'),ri.get('spent_credits'))
 for k,v in [('capital_credits',capital),('acquired_units',acquired),('spent_credits',spent)]:
  if v is None: errs.append('unverified:'+k)
 forum=I(D(raw.get('forum')).get('due_credits'))
 if forum is None: errs.append('unverified:forum_due_credits')
 supply={'round':rs.get('round'),'now':rs.get('now'),'open':rs.get('open'),'opens_at':rs.get('opens_at'),'closes_at':rs.get('closes_at')}
 nxt=I(rs.get('opens_at'))
 if nxt is None: errs.append('next_supply_at:unverified')
 units=[]
 for u in iv.get('units',[]) if isinstance(iv.get('units'),list) else []:
  if isinstance(u,dict) and u.get('unit') is not None:
   c=D(u.get('cert'));units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':u.get('cost'),'storage_cost':u.get('storage_cost'),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 rows=raw.get('catalog') if isinstance(raw.get('catalog'),list) else D(raw.get('catalog')).get('items',[]);cat={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 dm=raw.get('demand');sig=dm if isinstance(dm,list) else D(dm).get('signals',[])
 e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':I(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sb,'goods_hold_seconds':hold},'next_supply_at':nxt,'supply_window':supply,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
 (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
