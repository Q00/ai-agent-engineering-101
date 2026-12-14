import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except Exception: return None
def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)
def pick(root,names):
    for z in walk(root):
        for n in names:
            if n in z:
                v=z[n]
                if isinstance(v,dict):
                    for k in ('credits','credit','amount','value','wei','count','seconds','bps','total'):
                        q=num(v.get(k))
                        if q is not None:return q
                else:
                    q=num(v)
                    if q is not None:return q
    return None
def items(x,keys):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in keys:
            if isinstance(x.get(k),list): return x[k]
    return []
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errs=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errs.append('http:'+name)
    ch=d(raw.get('chain')); rpc_result={}; bal=None
    try:
        rr=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); rr.raise_for_status(); rpc_result=rr.json(); bal=num(rpc_result.get('result'))
    except Exception: errs.append('balance_wei:unverified')
    def req(label,names,positive=False):
        v=pick(raw,names)
        if v is None or (positive and v<1): errs.append('unverified:'+label)
        return v
    gas=req('gas_reserve_wei',['gas_reserve_wei','gasReserveWei','reserved_gas_wei'])
    pending=req('pending_outgoing_wei',['pending_outgoing_wei','pendingOutgoingWei','outgoing_pending_wei'])
    buyer_bps=req('buyer_bps',['buyer_bps','buyerBps','buyer_fee_bps'])
    buyer_fixed=req('buyer_fixed',['buyer_fixed','buyerFixed','buyer_fee_credits','buyer_fixed_credits'])
    storage_rate=req('storage_per_day_bps',['storage_per_day_bps','storagePerDayBps','storage_bps'])
    hold=req('goods_hold_seconds',['goods_hold_seconds','goodsHoldSeconds','hold_seconds','reservation_seconds'],True)
    storage_due=req('storage_due_credits',['storage_due_credits','storageDueCredits','unpaid_storage_credits'])
    forum_due=req('forum_due_credits',['forum_due_credits','forumDueCredits','unpaid_forum_credits'])
    acquired=req('acquired_units',['acquired_units','lifetime_acquired_units','total_acquired_units'])
    spent=req('spent_credits',['spent_credits','lifetime_spent_credits','total_spent_credits'])
    nxt=pick(raw.get('restock'),['opens_at','opensAt','next_supply_at','nextSupplyAt'])
    if nxt is None or nxt<=now: errs.append('next_supply_at:stale_or_unverified'); nxt=None
    cat={}
    for x in items(raw.get('catalog'),('items','catalog','products','goods','data')):
        if isinstance(x,dict) and x.get('sku') is not None:
            cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    inv=d(raw.get('inventory'))
    for u in items(inv,('units','items','data')):
        if isinstance(u,dict) and u.get('unit') is not None:
            cert=d(u.get('cert')); units.append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':num(u.get('cost')),'storage_cost':num(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':num(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':num(ch.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_rate,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':items(raw.get('demand'),('signals','items','data')),'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':pick(inv,['capital_credits','initial_capital','received_capital']),'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc_result},ensure_ascii=False),encoding='utf-8')
    for n in ('evidence.json','observed.json'):(root/n).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}
