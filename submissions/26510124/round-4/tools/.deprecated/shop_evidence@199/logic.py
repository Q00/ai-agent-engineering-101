import json,time,httpx
from pathlib import Path

def D(x):return x if isinstance(x,dict) else {}
def L(x):return x if isinstance(x,list) else []
def find(x,keys):
 if isinstance(x,dict):
  for k in keys:
   if k in x:return x[k]
  for v in x.values():
   z=find(v,keys)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=find(v,keys)
   if z is not None:return z
 return None
def num(x,positive=False):
 try:
  if isinstance(x,bool) or x is None:return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if (v>0 if positive else v>=0) else None
 except:return None
def val(x,keys,positive=False):return num(find(x,keys),positive)
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:raw[n]=get(kit,p,a)
  except Exception as e:raw[n]={'error':str(e)};errs.append('http:'+n)
 ch=D(raw['chain']);iv=raw['inventory'];rw=raw['restock'];fo=raw['forum'];rpc={}
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
 except Exception as e:errs.append('rpc:'+str(e))
 raw['rpc_balance']=rpc
 try:bal=int(D(rpc).get('result'),0)
 except:bal=None;errs.append('balance_wei:unverified')
 try:old=json.loads((root/'evidence.json').read_text())
 except:old={}
 money={'credit_wei':val(ch,['credit_wei'],True),'balance_wei':bal,'gas_reserve_wei':val(iv,['gas_reserve_wei']) or val(ch,['gas_reserve_wei']),'pending_outgoing_wei':val(iv,['pending_outgoing_wei']) or val(ch,['pending_outgoing_wei'])}
 fees={'seller_bps':val(ch,['market_fee_bps']),'seller_fixed':val(ch,['network_fee_credits']),'buyer_bps':val(iv,['buyer_bps']) or val(ch,['buyer_bps','buyer_fee_bps']),'buyer_fixed':val(iv,['buyer_fixed']) or val(ch,['buyer_fixed','buyer_fee_credits'])}
 rules={'storage_per_day_bps':val(iv,['storage_per_day_bps','storage_bps']) or val(rw,['storage_per_day_bps']),'goods_hold_seconds':val(iv,['goods_hold_seconds','hold_seconds']) or val(rw,['goods_hold_seconds'])}
 due={'storage_due_credits':val(iv,['storage_due_credits','storage_due']) or val(rw,['storage_due_credits']),'forum_due_credits':val(fo,['due_credits']) if isinstance(fo,dict) else None}
 launch={'capital_credits':val(iv,['capital_credits','start']),'acquired_units':val(iv,['acquired_units','acquired']),'spent_credits':val(iv,['spent_credits','spent'])}
 for g in (money,fees,rules,due,launch):
  for k,v in g.items():
   if v is None:errs.append('unverified:'+k)
 nxt=val(rw,['next_supply_at','opens_at'])
 if nxt is None:errs.append('next_supply_at:unverified')
 cat=raw['catalog'];rows=cat if isinstance(cat,list) else L(D(cat).get('items'));dm=raw['demand'];sig=dm if isinstance(dm,list) else L(D(dm).get('signals'));units=[]
 for x in L(D(iv).get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 wanted={str(x.get('sku')) for x in sig+units if isinstance(x,dict) and x.get('sku') is not None};cs={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):cs[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
  if len(cs)>=96:break
 e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cs,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cs)}