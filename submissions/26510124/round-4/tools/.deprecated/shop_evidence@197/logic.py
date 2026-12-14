import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x,lo=0):
 if x is None or isinstance(x,bool): return None
 try:
  v=int(x,0) if isinstance(x,str) else int(x); return v if v>=lo else None
 except: return None
def P(*xs):
 for x in xs:
  v=N(x)
  if v is not None:return v
 return None
def GET(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={};err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[n]=GET(kit,p,a)
  except Exception as e: raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw['chain']);inv=D(raw['inventory']);win=D(raw['restock']);fo=D(raw['forum']);rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
 except Exception as e:err.append('rpc:'+str(e))
 raw['rpc_balance']=rpc
 try: bal=int(D(rpc).get('result'),0)
 except: bal=None;err.append('balance_wei:unverified')
 try:old=json.loads((root/'evidence.json').read_text())
 except:old={}
 money={'credit_wei':N(ch.get('credit_wei'),1),'balance_wei':bal,'gas_reserve_wei':P(inv.get('gas_reserve_wei'),ch.get('gas_reserve_wei')),'pending_outgoing_wei':P(inv.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'))}
 fees={'seller_bps':P(ch.get('market_fee_bps')),'seller_fixed':P(ch.get('network_fee_credits')),'buyer_bps':P(ch.get('buyer_bps'),ch.get('buyer_fee_bps'),inv.get('buyer_bps')),'buyer_fixed':P(ch.get('buyer_fixed'),ch.get('buyer_fee_credits'),inv.get('buyer_fixed'))}
 rules={'storage_per_day_bps':P(inv.get('storage_per_day_bps'),inv.get('storage_bps'),win.get('storage_per_day_bps')),'goods_hold_seconds':P(inv.get('goods_hold_seconds'),inv.get('hold_seconds'),win.get('goods_hold_seconds'))}
 due={'storage_due_credits':P(inv.get('storage_due_credits'),inv.get('storage_due'),win.get('storage_due_credits')),'forum_due_credits':P(inv.get('forum_due_credits'),inv.get('forum_due'),fo.get('due_credits'))}
 launch={'capital_credits':P(inv.get('start'),inv.get('capital_credits')),'acquired_units':P(inv.get('acquired_units'),inv.get('acquired')),'spent_credits':P(inv.get('spent_credits'),inv.get('spent'))}
 for g in (money,fees,rules,due,launch):
  for k,v in g.items():
   if v is None:err.append('unverified:'+k)
 nxt=P(win.get('opens_at'),win.get('next_supply_at'))
 if nxt is None or nxt<now:err.append('next_supply_at:unverified');nxt=None
 cat=raw['catalog']; rows=cat if isinstance(cat,list) else L(D(cat).get('items'))
 dm=raw['demand']; sig=dm if isinstance(dm,list) else L(D(dm).get('signals'))
 wanted={str(x.get('sku')) for x in sig+L(inv.get('units')) if isinstance(x,dict) and x.get('sku') is not None}
 cs={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted): cs[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
  if len(cs)>=96:break
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cs,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cs)}