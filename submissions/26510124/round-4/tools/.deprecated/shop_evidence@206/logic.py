import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def I(x,pos=False):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if (v>0 if pos else v>=0) else None
 except:return None
def pick(*xs):
 for x in xs:
  if x is not None:return x
def get(k,path,auth=False):
 h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
 r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:raw[name]=get(kit,path,auth)
  except Exception as e:raw[name]={'error':str(e)};errs.append('http:'+name)
 ch=D(raw['chain']);inv=D(raw['inventory']);rest=D(raw['restock']);forum=raw['forum'];rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=I(D(rpc).get('result'))
 except Exception as e:errs.append('rpc:'+str(e))
 if bal is None:errs.append('balance_wei:unverified')
 money={'credit_wei':I(ch.get('credit_wei'),True),'balance_wei':bal,'gas_reserve_wei':I(inv.get('gas_reserve_wei')),'pending_outgoing_wei':I(inv.get('pending_outgoing_wei'))}
 fees={'seller_bps':I(pick(ch.get('market_fee_bps'),ch.get('seller_bps'))),'seller_fixed':I(pick(ch.get('network_fee_credits'),ch.get('seller_fixed'))),'buyer_bps':I(inv.get('buyer_bps')),'buyer_fixed':I(inv.get('buyer_fixed'))}
 ir=D(inv.get('restock'));rules={'storage_per_day_bps':I(pick(inv.get('storage_per_day_bps'),ir.get('storage_per_day_bps'),rest.get('storage_per_day_bps'))),'goods_hold_seconds':I(pick(inv.get('goods_hold_seconds'),ir.get('goods_hold_seconds'),rest.get('goods_hold_seconds')))}
 due={'storage_due_credits':I(pick(inv.get('storage_due_credits'),ir.get('storage_due_credits'),rest.get('storage_due_credits'))),'forum_due_credits':I(pick(inv.get('forum_due_credits'),forum.get('forum_due_credits') if isinstance(forum,dict) else None))}
 launch={'capital_credits':I(pick(inv.get('start'),inv.get('capital_credits'))),'acquired_units':I(inv.get('acquired_units')),'spent_credits':I(inv.get('spent_credits'))}
 for group in (money,fees,rules,due,launch):
  for key,value in group.items():
   if value is None or (key=='goods_hold_seconds' and value<1):errs.append('unverified:'+key)
 nxt=pick(I(rest.get('next_supply_at')),I(rest.get('opens_at')),I(rest.get('closes_at')))
 if nxt is None or nxt<now: errs.append('next_supply_at:unverified')
 dm=raw['demand'];signals=dm if isinstance(dm,list) else L(D(dm).get('signals'));units=[];wanted=set()
 for x in signals:
  if isinstance(x,dict) and x.get('sku') is not None:wanted.add(str(x['sku']))
 for x in L(inv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:
   if x.get('sku') is not None:wanted.add(str(x['sku']))
   units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 cat=raw['catalog'];rows=cat if isinstance(cat,list) else L(D(cat).get('items'));catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):
   catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
  if len(catalog)>=96:break
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':[x for x in signals if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch,'operations_metrics':{}}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}