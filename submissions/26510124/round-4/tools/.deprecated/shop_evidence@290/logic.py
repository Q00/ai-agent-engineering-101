import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def integer(x):
    try:
        if x is None or isinstance(x,bool): return None
        return int(x,0) if isinstance(x,str) else int(x)
    except Exception: return None
def first(o,keys):
    o=obj(o)
    for k in keys:
        v=integer(o.get(k))
        if v is not None:return v
    return None
def rows(x,keys):
    if isinstance(x,list): return x
    x=obj(x)
    for k in keys:
        if isinstance(x.get(k),list): return x[k]
    return []
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    endpoints=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,private in endpoints:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if private else {}
            r=httpx.get(kit.market+path,headers=headers,timeout=15)
            r.raise_for_status(); raw[name]=r.json()
        except Exception as ex:
            raw[name]={'error':str(ex)};errors.append('http:'+name)
    chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rest=obj(raw.get('restock'))
    rpc={}; balance=None
    rpc_url=chain.get('rpc')
    if rpc_url:
        try:
            q=httpx.post(rpc_url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15)
            q.raise_for_status();rpc=q.json();balance=integer(rpc.get('result'))
        except Exception: errors.append('balance_wei:unverified')
    credit=first(chain,['credit_wei','creditWei'])
    gas=first(inv,['gas_reserve_wei','gasReserveWei'])
    pending=first(inv,['pending_outgoing_wei','pendingOutgoingWei'])
    capital=integer(inv.get('start'))
    storage=first(inv,['storage_due_with_next_lot','storageDueWithNextLot'])
    units=[]
    for x in rows(inv,['units','items'])[:60]:
        if not isinstance(x,dict) or x.get('unit') is None: continue
        cert=obj(x.get('cert'))
        units.append({'id':str(x.get('unit')),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':integer(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    catalog={}
    for x in rows(raw.get('catalog'),['items','catalog','results'])[:96]:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]=x
    unresolved=[]
    for e in errors: unresolved.append({'id':e,'kind':'tool_failure'})
    for key,val in [('credit_wei',credit),('balance_wei',balance),('gas_reserve_wei',gas),('pending_outgoing_wei',pending),('capital_credits',capital),('storage_due_credits',storage)]:
        if val is None or val<0: unresolved.append({'id':'missing:'+key,'kind':'tool_failure'})
    if 'forum' not in raw or isinstance(raw.get('forum'),dict) and raw['forum'].get('error'): unresolved.append({'id':'forum_due_credits:unverified','kind':'tool_failure'})
    storage_rate=inv.get('storage_per_day')
    hold_hours=inv.get('goods_lose_a_grade_every_hours')
    evidence={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':first(chain,['market_fee_bps','marketFeeBps']),'seller_fixed':(first(chain,['network_fee_credits','networkFeeCredits'])//2 if first(chain,['network_fee_credits','networkFeeCredits']) is not None else None),'buyer_bps':first(chain,['buyer_bps','buyerBps']),'buyer_fixed':first(chain,['buyer_fixed','buyerFixed'])},'storage_due_credits':storage,'forum_due_credits':None,'rules':{'storage_per_day_bps':int(float(storage_rate)*10000) if isinstance(storage_rate,(int,float)) else None,'goods_hold_seconds':int(float(hold_hours)*3600) if isinstance(hold_hours,(int,float)) else None},'next_supply_at':first(rest,['opens_at','opensAt']),'catalog':catalog,'units':units,'sales':[],'demand_signals':[],'service':{'checked_at':now,'unresolved':unresolved},'launch':{'capital_credits':capital,'acquired_units':None,'spent_credits':None},'operations_metrics':{},'errors':errors,'supply_window':{'round':rest.get('round'),'open':rest.get('open'),'opens_at':rest.get('opens_at'),'closes_at':rest.get('closes_at')}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    for name in ['evidence.json','observed.json']:(root/name).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':errors,'unresolved':len(unresolved),'units':len(units),'catalog':len(catalog)}
