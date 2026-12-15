import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def ls(x): return x if isinstance(x,list) else []
def integer(x,minimum=0):
 if isinstance(x,bool) or x is None:return None
 try:
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=minimum else None
 except:return None
def pick(*xs,minimum=0):
 for x in xs:
  v=integer(x,minimum)
  if v is not None:return v
 return None
def get(kit,path,auth=False):
 h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
 r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
 for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[name]=get(kit,path,auth)
  except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); win=d(raw.get('restock')); forum=d(raw.get('forum'))
 rpc={}
 try:
  u=ch.get('rpc'); addr=kit.address('shop')
  if not isinstance(u,str) or not addr: raise ValueError('rpc/address missing')
  q=httpx.post(u,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[addr,'latest']},timeout=15);q.raise_for_status();rpc=q.json()
 except Exception as e: errs.append('rpc:'+str(e))
 raw['rpc_balance']=rpc
 try: bal=int(d(rpc).get('result'),0)
 except: bal=None;errs.append('balance_wei:unverified')
 old={}
 try: old=json.loads((root/'evidence.json').read_text())
 except: pass
 money={'credit_wei':pick(ch.get('credit_wei'),minimum=1),'balance_wei':bal,'gas_reserve_wei':pick(inv.get('gas_reserve_wei'),ch.get('gas_reserve_wei')),'pending_outgoing_wei':pick(inv.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'))}
 fees={'seller_bps':pick(ch.get('market_fee_bps')),'seller_fixed':pick(ch.get('network_fee_credits')),'buyer_bps':pick(ch.get('buyer_bps'),ch.get('buyer_fee_bps'),inv.get('buyer_bps')),'buyer_fixed':pick(ch.get('buyer_fixed'),ch.get('buyer_fee_credits'),inv.get('buyer_fixed'))}
 rules={'storage_per_day_bps':pick(inv.get('storage_per_day_bps'),inv.get('storage_bps'),win.get('storage_per_day_bps')),'goods_hold_seconds':pick(inv.get('goods_hold_seconds'),inv.get('hold_seconds'),win.get('goods_hold_seconds'),1)}
 due={'storage_due_credits':pick(inv.get('storage_due_credits'),inv.get('storage_due'),win.get('storage_due_credits')),'forum_due_credits':pick(inv.get('forum_due_credits'),inv.get('forum_due'),forum.get('due_credits'))}
 launch={'capital_credits':pick(inv.get('start'),inv.get('capital_credits')),'acquired_units':pick(inv.get('acquired_units'),inv.get('acquired')),'spent_credits':pick(inv.get('spent_credits'),inv.get('spent'))}
 for group in (money,fees,rules,due,launch):
  for k,v in group.items():
   if v is None: errs.append('unverified:'+k)
 nxt=pick(win.get('opens_at'),win.get('next_supply_at'))
 if nxt is None or nxt<now: errs.append('next_supply_at:unverified');nxt=None
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else ls(d(cat).get('items')); catalogs={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None: catalogs[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in ls(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost',0),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 dm=raw.get('demand'); sig=dm if isinstance(dm,list) else ls(d(dm).get('signals'))
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalogs,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalogs)}