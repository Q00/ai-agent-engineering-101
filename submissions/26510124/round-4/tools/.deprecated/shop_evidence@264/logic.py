import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
    if isinstance(x,bool) or x is None:return None
    try:return int(x,0) if isinstance(x,str) else int(x)
    except:return None
def get(o, keys):
    if isinstance(o,dict):
        for k in keys:
            if k in o:
                v=o[k]
                n=num(v)
                if n is not None:return n
                if isinstance(v,dict):
                    n=get(v,('credits','credit','amount','value','wei','seconds','bps','units'))
                    if n is not None:return n
        for v in o.values():
            if isinstance(v,dict):
                n=get(v,keys)
                if n is not None:return n
    return None
def listof(o,keys):
    if isinstance(o,list):return o
    if isinstance(o,dict):
        for k in keys:
            if isinstance(o.get(k),list):return o[k]
    return []
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,private in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as ex:
            raw[name]={'error':str(ex)}; errors.append('http:'+name)
    chain=d(raw.get('chain')); inv=d(raw.get('inventory')); bal=d(inv.get('balance')); start=d(inv.get('start')); rest=d(raw.get('restock'))
    rpc={}; balance=None
    rpcurl=chain.get('rpc')
    if rpcurl:
        try:
            q=httpx.post(rpcurl,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance=num(rpc.get('result'))
        except Exception as ex: errors.append('balance_wei:unverified')
    else: errors.append('balance_wei:unverified')
    def field(name,v,positive=False):
        if v is None or (positive and v<1):errors.append('unverified:'+name)
        return v
    e={'round':4,'observed_at':now,'source':kit.market,
       'money':{'credit_wei':field('credit_wei',get(chain,('credit_wei','creditWei')),True),'balance_wei':balance,'gas_reserve_wei':field('gas_reserve_wei',get(inv,('gas_reserve_wei','gasReserveWei'))),'pending_outgoing_wei':field('pending_outgoing_wei',get(inv,('pending_outgoing_wei','pendingOutgoingWei')))},
       'fees':{'seller_bps':get(chain,('market_fee_bps',)),'seller_fixed':get(chain,('network_fee_credits',)),'buyer_bps':field('buyer_bps',get(chain,('buyer_bps','buyerBps'))),'buyer_fixed':field('buyer_fixed',get(chain,('buyer_fixed','buyerFixed')))},
       'storage_due_credits':field('storage_due_credits',get(inv,('storage_due_credits','storageDueCredits'))),'forum_due_credits':field('forum_due_credits',get(raw.get('forum'),('forum_due_credits','forumDueCredits'))),
       'rules':{'storage_per_day_bps':field('storage_per_day_bps',get(rest,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':field('goods_hold_seconds',get(rest,('goods_hold_seconds','goodsHoldSeconds')),True)},
       'next_supply_at':get(rest,('opens_at','opensAt','next_supply_at')),'catalog':{},'units':[],'sales':[],'demand_signals':listof(raw.get('demand'),('signals','items','data','demand')),
       'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':field('capital_credits',get(start,('capital_credits','initial_capital','received_capital','capital'))),'acquired_units':field('acquired_units',get(start,('acquired_units','lifetime_acquired_units','acquired'))),'spent_credits':field('spent_credits',get(start,('spent_credits','lifetime_spent_credits','spent')))},'operations_metrics':{}}
    if e['next_supply_at'] is None or e['next_supply_at']<=now:e['next_supply_at']=None;e['service']['unresolved'].append('next_supply_at:stale_or_unverified')
    for x in listof(raw.get('catalog'),('items','catalog','data')):
        if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    for u in listof(inv.get('units'),('units','items','data')):
        if isinstance(u,dict) and u.get('unit') is not None:
            c=d(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':num(u.get('cost')),'storage_cost':num(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}