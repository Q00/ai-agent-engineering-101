import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x):
    if x is None or isinstance(x,bool): return None
    try: return int(x,0) if isinstance(x,str) else int(x)
    except: return None
def pick(o,keys):
    o=D(o)
    for k in keys:
        if k in o:
            v=o[k]; n=N(v)
            if n is not None:return n
            if isinstance(v,dict):
                n=pick(v,('credits','credit','amount','value','wei','seconds','bps','units'))
                if n is not None:return n
    return None
def arr(o,keys):
    if isinstance(o,list):return o
    o=D(o)
    for k in keys:
        if isinstance(o.get(k),list):return o[k]
    return []
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
    for name,path,private in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if private else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
        except Exception as ex: raw[name]={'error':str(ex)};errs.append('http:'+name)
    chain=D(raw.get('chain'));inv=D(raw.get('inventory')); bal=D(inv.get('balance')); start=D(inv.get('start')); rest=D(raw.get('restock'))
    rpc={}; balance_wei=None
    if chain.get('rpc'):
        try:
            q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance_wei=N(rpc.get('result'))
        except: errs.append('balance_wei:unverified')
    else: errs.append('balance_wei:unverified')
    def req(k,v,pos=False):
        if v is None or (pos and v<1):errs.append('unverified:'+k)
        return v
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',pick(chain,('credit_wei','creditWei')),True),'balance_wei':balance_wei,'gas_reserve_wei':req('gas_reserve_wei',pick(bal,('gas_reserve_wei','gasReserveWei'))),'pending_outgoing_wei':req('pending_outgoing_wei',pick(bal,('pending_outgoing_wei','pendingOutgoingWei')))},'fees':{'seller_bps':N(chain.get('market_fee_bps')),'seller_fixed':N(chain.get('network_fee_credits')),'buyer_bps':req('buyer_bps',pick(chain,('buyer_bps','buyerBps'))),'buyer_fixed':req('buyer_fixed',pick(chain,('buyer_fixed','buyerFixed')))},'storage_due_credits':req('storage_due_credits',pick(inv,('storage_due_credits','storageDueCredits'))),'forum_due_credits':req('forum_due_credits',pick(raw.get('forum'),('forum_due_credits','forumDueCredits'))),'rules':{'storage_per_day_bps':req('storage_per_day_bps',pick(rest,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':req('goods_hold_seconds',pick(rest,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':N(rest.get('opens_at')),'catalog':{},'units':[],'sales':[],'demand_signals':arr(raw.get('demand'),('signals','items','data','demand')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',pick(start,('capital_credits','initial_capital','received_capital','capital'))),'acquired_units':req('acquired_units',pick(start,('acquired_units','lifetime_acquired_units','acquired'))),'spent_credits':req('spent_credits',pick(start,('spent_credits','lifetime_spent_credits','spent')))},'operations_metrics':{}}
    if not rest.get('open') or e['next_supply_at'] is None or e['next_supply_at']<=now: e['next_supply_at']=None;errs.append('next_supply_at:stale_or_unverified')
    for x in arr(raw.get('catalog'),('items','catalog','data')):
        if isinstance(x,dict) and x.get('sku') is not None:e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    for u in arr(inv.get('units'),('units','items','data')):
        if isinstance(u,dict) and u.get('unit') is not None:
            c=D(u.get('cert'));e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':N(u.get('cost')),'storage_cost':N(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
    e['service']['unresolved']=sorted(set(errs));(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}