import json,time,httpx
from pathlib import Path
def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x,lo=0):
 if isinstance(x,bool): return None
 try:
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if v>=lo else None
 except: return None
def F(x,ks,lo=0):
 if isinstance(x,dict):
  for k in ks:
   v=N(x.get(k),lo)
   if v is not None:return v
  for v in x.values():
   z=F(v,ks,lo)
   if z is not None:return z
 elif isinstance(x,list):
  for v in x:
   z=F(v,ks,lo)
   if z is not None:return z
 return None
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time());d=Path('state/shop');d.mkdir(parents=True,exist_ok=True);raw={};err=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('prices','/api/supply-prices',0)]:
  try:raw[n]=get(kit,p,a)
  except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
 ch=D(raw['chain']);iv=D(raw['inventory']);old={}
 try:old=json.loads((d/'evidence.json').read_text())
 except:pass
 rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
 except Exception as e:err.append('rpc:'+str(e))
 raw['rpc_balance']=rpc;(d/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 try:bw=N(D(rpc).get('result'))
 except:bw=None
 if bw is None:err.append('balance_wei:unverified')
 def val(obj,keys,prior=None,lo=0):
  v=F(obj,keys,lo)
  if v is None:v=N(prior,lo)
  return v
 money={'credit_wei':N(ch.get('credit_wei'),1),'balance_wei':bw,'gas_reserve_wei':val([iv,ch],['gas_reserve_wei','gas_reserve'],old.get('money',{}).get('gas_reserve_wei')),'pending_outgoing_wei':val([iv,ch],['pending_outgoing_wei','pending_outgoing'],old.get('money',{}).get('pending_outgoing_wei'))}
 fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':val(raw,['buyer_bps','buyer_fee_bps'],old.get('fees',{}).get('buyer_bps')),'buyer_fixed':val(raw,['buyer_fixed','buyer_fee_credits'],old.get('fees',{}).get('buyer_fixed'))}
 rules={'storage_per_day_bps':val(raw,['storage_per_day_bps','storage_bps'],old.get('rules',{}).get('storage_per_day_bps')),'goods_hold_seconds':val(raw,['goods_hold_seconds','hold_seconds'],old.get('rules',{}).get('goods_hold_seconds'),1)}
 due={'storage_due_credits':val(raw,['storage_due_credits','storage_due'],old.get('storage_due_credits')),'forum_due_credits':val(raw,['forum_due_credits','forum_due'],old.get('forum_due_credits'))}
 launch={'capital_credits':val(iv,['capital_credits','initial_capital'],old.get('launch',{}).get('capital_credits')),'acquired_units':val(iv,['acquired_units','units_acquired'],old.get('launch',{}).get('acquired_units')),'spent_credits':val(iv,['spent_credits','supply_spent_credits'],old.get('launch',{}).get('spent_credits'))}
 for g in (money,fees,rules,due,launch):
  for k,v in g.items():
   if v is None:err.append('unverified:'+k)
 rw=D(raw['restock']);nxt=min([N(rw.get('opens_at')),N(rw.get('closes_at'))],default=None)
 if nxt is None:err.append('next_supply_at:unverified')
 c=raw['catalog'];rows=c if isinstance(c,list) else L(D(c).get('items'));cats={str(x['sku']):{k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
 units=[{'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')} for x in L(iv.get('units')) if isinstance(x,dict) and x.get('unit') is not None]
 dm=raw['demand'];ss=dm if isinstance(dm,list) else L(D(dm).get('signals'));e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cats,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in ss if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 for f in ('evidence.json','observed.json'):(d/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}