import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); b=k.market; raw={}; errs=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for n,p,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(b+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
  except Exception as e: raw[n]={'error':str(e)}; errs.append(n+' unavailable')
 def val(o,ks):
  if isinstance(o,dict):
   for x in ks:
    v=o.get(x)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 ch=raw.get('chain',{}); iv=raw.get('inventory',{}); rs=raw.get('restock',{})
 cw=val(ch,['credit_wei']); bal=val(iv,['balance']); net=val(ch,['network_fee_credits']); rpc=ch.get('rpc') if isinstance(ch,dict) else None
 balwei=None; gas=None
 if cw is None: errs.append('money.credit_wei unavailable')
 if bal is None: errs.append('money.balance_credits unavailable')
 if not rpc: errs.append('chain.rpc unavailable')
 if cw is not None and rpc and k.address('shop'):
  try:
   q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=20); q.raise_for_status(); j=q.json(); z=j.get('result'); balwei=int(z,16) if isinstance(z,str) else None
  except Exception: errs.append('wallet balance RPC unavailable')
 if balwei is None: errs.append('money.balance_wei unavailable')
 if cw is not None and net is not None: gas=cw*net
 else: errs.append('money.gas_reserve_wei unavailable')
 fees={'seller_bps':val(ch,['market_fee_bps']),'seller_fixed':net,'buyer_bps':val(raw.get('prices'),['buyer_bps','buyer_fee_bps']),'buyer_fixed':val(raw.get('prices'),['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for n,v in fees.items():
  if v is None or v<0: errs.append('fees.'+n+' unavailable')
 c=raw.get('catalog'); it=c.get('skus',c.get('items')) if isinstance(c,dict) else c
 if isinstance(it,dict): it=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in it.items()]
 if not isinstance(it,list): errs.append('catalog invalid'); it=[]
 cat={}
 for x in it:
  if isinstance(x,dict) and x.get('sku') is not None: cat[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 units=iv.get('units') if isinstance(iv,dict) else None
 if not isinstance(units,list): errs.append('units invalid'); units=[]
 d=raw.get('demand'); sig=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(sig,list): errs.append('demand invalid'); sig=[]
 storage=val(iv,['storage_due_credits','storage_due','unpaid_storage']); forum=val(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
 if storage is None: errs.append('storage_due_credits unavailable')
 if forum is None: errs.append('forum_due_credits unavailable')
 sp=val(rs,['storage_per_day_bps']); hold=val(rs,['goods_hold_seconds']); nxt=val(rs,['next_supply_at','next_open_at','opens_at'])
 if sp is None or sp<0: errs.append('rules.storage_per_day_bps unavailable')
 if hold is None or hold<1: errs.append('rules.goods_hold_seconds unavailable')
 if nxt is None: errs.append('next_supply_at unavailable')
 elif nxt<=now: errs.append('next_supply_at is not fresh')
 money={'credit_wei':cw,'balance_wei':balwei,'gas_reserve_wei':gas,'pending_outgoing_wei':0}
 ev={'round':4,'observed_at':now,'source':b,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'demand_signals':sig,'sales':[],'launch':{'capital_credits':val(iv,['start']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':errs[:]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errs},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errs,'errors':errs,'catalog_count':len(cat),'unit_count':len(units)}
