import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def num(x,lo=0):
 if isinstance(x,bool) or x is None:return None
 try:
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=lo else None
 except:return None
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
 for n,p,a in specs:
  try:raw[n]=get(kit,p,a)
  except Exception as e:raw[n]={'error':str(e)};errors.append('http:'+n)
 ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rw=D(raw.get('restock'))
 rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
 except Exception as e:errors.append('rpc:'+str(e))
 raw['rpc_balance']=rpc
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 try:bw=int(D(rpc).get('result'),0)
 except:bw=None;errors.append('balance_wei:unverified')
 old={}
 try:old=json.loads((root/'evidence.json').read_text())
 except:pass
 money={'credit_wei':num(ch.get('credit_wei'),1),'balance_wei':bw,'gas_reserve_wei':num(inv.get('gas_reserve_wei')),'pending_outgoing_wei':num(inv.get('pending_outgoing_wei'))}
 fees={'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':num(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
 rules={'storage_per_day_bps':None,'goods_hold_seconds':None}
 due={'storage_due_credits':None,'forum_due_credits':None}
 # Only durable, explicitly supplied lifetime counters are accepted; current inventory balance is not launch capital.
 launch={'capital_credits':num(inv.get('start')),'acquired_units':num(inv.get('acquired_units')),'spent_credits':num(inv.get('spent_credits'))}
 for group in (money,fees,rules,due,launch):
  for key,value in group.items():
   if value is None:errors.append('unverified:'+key)
 opens=num(rw.get('opens_at')); closes=num(rw.get('closes_at'))
 nxt=opens if opens is not None and opens>=now else None
 if nxt is None:errors.append('next_supply_at:unverified')
 cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else L(D(cat).get('items'))
 catalogs={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None:
   catalogs[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 units=[]
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 dm=raw.get('demand'); signals=dm if isinstance(dm,list) else L(D(dm).get('signals'))
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalogs,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in signals if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalogs)}