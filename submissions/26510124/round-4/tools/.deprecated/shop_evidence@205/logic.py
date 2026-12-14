import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def ls(x): return x if isinstance(x,list) else []
def n(x,pos=False):
 try:
  if x is None or isinstance(x,bool): return None
  v=int(x,0) if isinstance(x,str) else int(x)
  return v if (v>0 if pos else v>=0) else None
 except: return None
def pick(*a):
 for x in a:
  if x is not None:return x
def get(k,p,a=False):
 h={'Authorization':'Bearer '+k.token('shop')} if a else {}
 r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
 t=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
 for key,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try: raw[key]=get(kit,path,auth)
  except Exception as e: raw[key]={'error':str(e)};errors.append('http:'+key)
 ch=d(raw['chain']);iv=d(raw['inventory']);rw=d(raw['restock']);fo=raw['forum'];rpc={};bal=None
 try:
  q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=n(d(rpc).get('result'))
 except Exception as e: errors.append('rpc:'+str(e))
 if bal is None:errors.append('balance_wei:unverified')
 old={}
 try:old=json.loads((root/'evidence.json').read_text())
 except:pass
 money={'credit_wei':n(ch.get('credit_wei'),True),'balance_wei':bal,'gas_reserve_wei':pick(iv.get('gas_reserve_wei'),iv.get('gas_reserve'),ch.get('gas_reserve_wei'),d(old.get('money')).get('gas_reserve_wei')),'pending_outgoing_wei':pick(iv.get('pending_outgoing_wei'),iv.get('pending_outgoing'),d(old.get('money')).get('pending_outgoing_wei'))}
 fees={'seller_bps':pick(n(ch.get('market_fee_bps')),n(ch.get('seller_bps'))),'seller_fixed':pick(n(ch.get('network_fee_credits')),n(ch.get('seller_fixed'))),'buyer_bps':pick(iv.get('buyer_bps'),iv.get('buyer_fee_bps'),d(old.get('fees')).get('buyer_bps')),'buyer_fixed':pick(iv.get('buyer_fixed'),iv.get('buyer_fee_credits'),d(old.get('fees')).get('buyer_fixed'))}
 rr=d(iv.get('restock'));rules={'storage_per_day_bps':pick(iv.get('storage_per_day_bps'),rr.get('storage_per_day_bps'),rw.get('storage_per_day_bps'),d(old.get('rules')).get('storage_per_day_bps')),'goods_hold_seconds':pick(iv.get('goods_hold_seconds'),rr.get('goods_hold_seconds'),rw.get('goods_hold_seconds'),d(old.get('rules')).get('goods_hold_seconds'))}
 due={'storage_due_credits':pick(iv.get('storage_due_credits'),rr.get('storage_due_credits'),rw.get('storage_due_credits'),d(old).get('storage_due_credits')),'forum_due_credits':pick(iv.get('forum_due_credits'),fo.get('forum_due_credits') if isinstance(fo,dict) else None,d(old).get('forum_due_credits'))}
 launch={'capital_credits':pick(iv.get('start'),iv.get('capital_credits'),d(old.get('launch')).get('capital_credits')),'acquired_units':pick(iv.get('acquired_units'),d(old.get('launch')).get('acquired_units')),'spent_credits':pick(iv.get('spent_credits'),d(old.get('launch')).get('spent_credits'))}
 for g in (money,fees,rules,due,launch):
  for k,v in g.items():
   if v is None or (k=='goods_hold_seconds' and v<1):errors.append('unverified:'+k)
 nxt=pick(n(rw.get('opens_at')),n(rw.get('closes_at')),n(rw.get('next_supply_at')))
 if nxt is None:errors.append('next_supply_at:unverified')
 cat=raw['catalog'];rows=cat if isinstance(cat,list) else ls(d(cat).get('items'));dm=raw['demand'];sig=dm if isinstance(dm,list) else ls(d(dm).get('signals'));units=[]
 for x in ls(iv.get('units')):
  if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':t,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
 wanted={str(x.get('sku')) for x in sig+units if isinstance(x,dict) and x.get('sku') is not None};catalog={}
 for x in rows:
  if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
  if len(catalog)>=96:break
 e={'round':4,'observed_at':t,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':t,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
 (root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}