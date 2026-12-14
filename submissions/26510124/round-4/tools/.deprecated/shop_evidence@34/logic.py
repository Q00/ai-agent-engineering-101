import json,time,httpx
from pathlib import Path

def run(a,k):
 now=int(time.time()); base=k.market; raw={}; errors=[]
 specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
 for name,path,auth in specs:
  try:
   h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
   r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
  except Exception as e:
   raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
 def num(o,keys):
  if isinstance(o,dict):
   for x in keys:
    v=o.get(x)
    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
  return None
 def read_balance():
  try:
   p=Path('state/shop/balance.json')
   if not p.exists(): return None
   z=json.loads(p.read_text()); return z.get('balance_wei') if isinstance(z,dict) else None
  except Exception: return None
 ch=raw.get('chain',{}); iv=raw.get('inventory',{}); rs=raw.get('restock',{})
 credit=num(ch,['credit_wei']); bal=num(iv,['balance']); balwei=read_balance(); net=num(ch,['network_fee_credits'])
 if credit is None: errors.append('money.credit_wei unavailable')
 if bal is None: errors.append('money.balance_credits unavailable')
 if not isinstance(balwei,int) or balwei<0: errors.append('money.balance_wei unavailable')
 gas=credit*net if credit is not None and net is not None else None
 if gas is None: errors.append('money.gas_reserve_wei unavailable')
 fees={'seller_bps':num(ch,['market_fee_bps']),'seller_fixed':net,'buyer_bps':num(raw.get('prices'),['buyer_bps','buyer_fee_bps']),'buyer_fixed':num(raw.get('prices'),['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
 for n,v in fees.items():
  if v is None or v<0: errors.append('fees.'+n+' unavailable')
 c=raw.get('catalog'); items=c.get('skus',c.get('items')) if isinstance(c,dict) else c
 if isinstance(items,dict): items=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in items.items()]
 if not isinstance(items,list): items=[]; errors.append('catalog invalid')
 catalog={}
 for x in items:
  if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
 units=iv.get('units') if isinstance(iv,dict) else None
 if not isinstance(units,list): units=[]; errors.append('units invalid')
 d=raw.get('demand'); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
 if not isinstance(signals,list): signals=[]; errors.append('demand invalid')
 storage=num(iv,['storage_due_credits','storage_due','unpaid_storage']); forum=num(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
 if storage is None: errors.append('storage_due_credits unavailable')
 if forum is None: errors.append('forum_due_credits unavailable')
 sp=num(rs,['storage_per_day_bps']); hold=num(rs,['goods_hold_seconds']); nxt=num(rs,['next_supply_at','next_open_at','opens_at'])
 if sp is None or sp<0: errors.append('rules.storage_per_day_bps unavailable')
 if hold is None or hold<1: errors.append('rules.goods_hold_seconds unavailable')
 if nxt is None: errors.append('next_supply_at unavailable')
 elif nxt<=now: errors.append('next_supply_at is not fresh')
 money={'credit_wei':credit,'balance_wei':balwei,'gas_reserve_wei':gas,'pending_outgoing_wei':0}
 ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':{'capital_credits':num(iv,['start']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':errors[:]}}
 Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
 return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
