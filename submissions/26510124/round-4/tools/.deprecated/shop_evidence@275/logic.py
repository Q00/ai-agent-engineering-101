import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
 if isinstance(x,bool) or x is None:return None
 try:return int(x,0) if isinstance(x,str) else int(x)
 except:return None
def deep(x,ks):
 if isinstance(x,dict):
  for k in ks:
   if k in x:
    z=num(x[k])
    if z is not None:return z
  for v in x.values():
   z=deep(v,ks)
   if z is not None:return z
 if isinstance(x,list):
  for v in x:
   z=deep(v,ks)
   if z is not None:return z
 return None
def items(x,ks):
 if isinstance(x,list):return x
 if isinstance(x,dict):
  for k in ks:
   if isinstance(x.get(k),list):return x[k]
 return []
def run(args,kit):
 t=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
 for n,p,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
  try:
   h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
   r=httpx.get(kit.market+p,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)};errs.append('http:'+n)
 ch=d(raw.get('chain')); inv=d(raw.get('inventory')); st=inv.get('start'); bal=inv.get('balance'); rw=raw.get('restock')
 rpc={}; bw=None
 try:
  q=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bw=num(rpc.get('result'))
 except Exception: errs.append('balance_wei:unverified')
 def val(name,x,positive=False):
  if x is None or (positive and x<1):errs.append('unverified:'+name)
  return x
 e={'round':4,'observed_at':t,'source':kit.market,'money':{'credit_wei':val('credit_wei',deep(ch,{'credit_wei','creditWei'}),True),'balance_wei':bw,'gas_reserve_wei':val('gas_reserve_wei',deep(bal,{'gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'})),'pending_outgoing_wei':val('pending_outgoing_wei',deep(bal,{'pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing'}))},'fees':{'seller_bps':deep(ch,{'market_fee_bps','marketFeeBps'}),'seller_fixed':deep(ch,{'network_fee_credits','networkFeeCredits'}),'buyer_bps':val('buyer_bps',deep(ch,{'buyer_bps','buyerBps'})),'buyer_fixed':val('buyer_fixed',deep(ch,{'buyer_fixed','buyerFixed'}))},'storage_due_credits':val('storage_due_credits',deep(bal,{'storage_due_credits','storageDueCredits','storage_due'})),'forum_due_credits':val('forum_due_credits',deep(raw.get('forum'),{'forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits','due_credits'})),'rules':{'storage_per_day_bps':val('storage_per_day_bps',deep(rw,{'storage_per_day_bps','storagePerDayBps'})),'goods_hold_seconds':val('goods_hold_seconds',deep(rw,{'goods_hold_seconds','goodsHoldSeconds'}),True)},'next_supply_at':deep(rw,{'opens_at','opensAt','next_supply_at','nextSupplyAt'}),'catalog':{},'units':[],'sales':[],'demand_signals':items(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':t,'unresolved':sorted(set(errs))},'launch':{'capital_credits':val('capital_credits',deep(st,{'capital_credits','capitalCredits','initial_capital','received_capital'})),'acquired_units':val('acquired_units',deep(st,{'acquired_units','acquiredUnits','lifetime_acquired_units'})),'spent_credits':val('spent_credits',deep(st,{'spent_credits','spentCredits','lifetime_spent_credits'}))},'operations_metrics':{}}
 for x in items(raw.get('catalog'),('catalog','items','data','results')):
  if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
 for u in items(inv,('units','items','data','results')):
  if isinstance(u,dict) and u.get('unit') is not None:
   c=d(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':t,'cost':num(u.get('cost')),'storage_cost':num(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
 if e['next_supply_at'] is None or e['next_supply_at']<=t: errs.append('next_supply_at:stale_or_unverified');e['next_supply_at']=None
 e['service']['unresolved']=sorted(set(errs));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':t,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
 for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
 return {'status':'ok','observed_at':t,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}