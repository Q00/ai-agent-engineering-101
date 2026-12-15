import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
    if x is None or isinstance(x,bool): return None
    try:return int(x,0) if isinstance(x,str) else int(x)
    except:return None
def find(o,keys):
    if isinstance(o,dict):
        for k in keys:
            if k in o:
                n=N(o[k])
                if n is not None:return n
                if isinstance(o[k],dict):
                    n=find(o[k],('credits','credit','amount','value','wei','seconds','bps','units'))
                    if n is not None:return n
        for v in o.values():
            n=find(v,keys)
            if n is not None:return n
    elif isinstance(o,list):
        for v in o:
            n=find(v,keys)
            if n is not None:return n
    return None
def find_obj(o,keys):
    if isinstance(o,dict):
        if any(k in o for k in keys):return o
        for v in o.values():
            z=find_obj(v,keys)
            if z is not None:return z
    elif isinstance(o,list):
        for v in o:
            z=find_obj(v,keys)
            if z is not None:return z
    return None
def items(o):
    if isinstance(o,list):return o
    if isinstance(o,dict):
        for k in ('items','data','results','signals','units','catalog','demand'):
            if isinstance(o.get(k),list):return o[k]
    return []
def run(args,kit):
    now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
    for name,path,private in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
        except Exception as ex:raw[name]={'error':str(ex)};err.append('http:'+name)
    ch=D(raw.get('chain'));inv=D(raw.get('inventory'));rest=D(raw.get('restock')); rpc={}; balwei=None
    try:
        url=ch.get('rpc')
        if not url:raise ValueError('missing rpc')
        q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balwei=N(rpc.get('result'))
    except:err.append('balance_wei:unverified')
    def req(k,v,pos=False):
        if v is None or (pos and v<1):err.append('unverified:'+k)
        return v
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',find(ch,('credit_wei','creditWei')),True),'balance_wei':balwei,'gas_reserve_wei':req('gas_reserve_wei',find(inv,('gas_reserve_wei','gasReserveWei'))),'pending_outgoing_wei':req('pending_outgoing_wei',find(inv,('pending_outgoing_wei','pendingOutgoingWei')))},'fees':{'seller_bps':find(ch,('market_fee_bps',)),'seller_fixed':find(ch,('network_fee_credits',)),'buyer_bps':req('buyer_bps',find(ch,('buyer_bps','buyerBps'))),'buyer_fixed':req('buyer_fixed',find(ch,('buyer_fixed','buyerFixed')))},'storage_due_credits':req('storage_due_credits',find(inv,('storage_due_credits','storageDueCredits'))),'forum_due_credits':req('forum_due_credits',find(raw.get('forum'),('forum_due_credits','forumDueCredits'))),'rules':{'storage_per_day_bps':req('storage_per_day_bps',find(rest,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':req('goods_hold_seconds',find(rest,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':find(rest,('opens_at','opensAt','next_supply_at')),'catalog':{},'units':[],'sales':[],'demand_signals':items(raw.get('demand')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',find(inv,('capital_credits','initial_capital','received_capital','capital'))),'acquired_units':req('acquired_units',find(inv,('acquired_units','lifetime_acquired_units','acquired'))),'spent_credits':req('spent_credits',find(inv,('spent_credits','lifetime_spent_credits','spent')))},'operations_metrics':{}}
    if e['next_supply_at'] is None or e['next_supply_at']<=now: e['next_supply_at']=None;err.append('next_supply_at:stale_or_unverified')
    for x in items(raw.get('catalog')):
        if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    for u in items(inv.get('units')):
        if isinstance(u,dict) and u.get('unit') is not None:
            c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
    e['service']['unresolved']=sorted(set(err));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}