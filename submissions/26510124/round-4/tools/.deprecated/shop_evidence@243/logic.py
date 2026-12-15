import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except: return None
def walk(x):
    if isinstance(x,dict):
        yield x
        for v in x.values(): yield from walk(v)
    elif isinstance(x,list):
        for v in x: yield from walk(v)
def val(src,names):
    for d in walk(src):
        for n in names:
            if n in d:
                x=d[n]
                if isinstance(x,dict):
                    for q in ('credits','amount','value','wei','count'):
                        z=I(x.get(q))
                        if z is not None:return z
                else:
                    z=I(x)
                    if z is not None:return z
    return None
def list_items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('items','catalog','products','goods','data'):
            if k in x:return list_items(x[k])
        return [x] if x.get('sku') is not None else []
    return []
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as ex:
            raw[name]={'error':str(ex)}; errors.append('http:'+name)
    chain=D(raw.get('chain')); inv=D(raw.get('inventory')); window=D(raw.get('restock'))
    rpc={}; balance_wei=None
    try:
        q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15)
        q.raise_for_status(); rpc=q.json(); balance_wei=I(rpc.get('result'))
    except Exception: errors.append('balance_wei:unverified')
    def req(label,sources,names):
        x=val(sources,names)
        if x is None: errors.append('unverified:'+label)
        return x
    sources=[inv,chain,raw.get('restock'),raw.get('forum')]
    gas=req('gas_reserve_wei',sources,['gas_reserve_wei','gas_reserve','reserved_gas_wei'])
    pending=req('pending_outgoing_wei',sources,['pending_outgoing_wei','pending_outgoing','outgoing_pending_wei'])
    buyer_bps=req('buyer_bps',sources,['buyer_bps','buyer_fee_bps'])
    buyer_fixed=req('buyer_fixed',sources,['buyer_fixed','buyer_fee_credits','buyer_fixed_credits'])
    storage_rate=req('storage_per_day_bps',sources,['storage_per_day_bps','storage_bps','storage_rate_bps'])
    hold=req('goods_hold_seconds',sources,['goods_hold_seconds','hold_seconds','reservation_seconds'])
    storage_due=req('storage_due_credits',sources,['storage_due_credits','storage_due','unpaid_storage_credits'])
    forum_due=req('forum_due_credits',sources,['forum_due_credits','forum_due','unpaid_forum_credits'])
    capital=req('capital_credits',[inv],['capital_credits','initial_capital','starting_capital'])
    acquired=req('acquired_units',[inv],['acquired_units','lifetime_acquired_units','total_acquired_units'])
    spent=req('spent_credits',[inv],['spent_credits','lifetime_spent_credits','total_spent_credits'])
    next_supply=None
    for n in ('next_supply_at','next_open_at'):
        x=I(window.get(n))
        if x is not None and x>now: next_supply=x; break
    if next_supply is None: errors.append('next_supply_at:stale_or_unverified')
    catalog={}
    for item in list_items(raw.get('catalog'))[:96]:
        if isinstance(item,dict) and item.get('sku') is not None:
            catalog[str(item['sku'])]={k:item[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in item}
    units=[]
    for u in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(u,dict) and u.get('unit') is not None:
            cert=D(u.get('cert'))
            units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else D(demand).get('signals',[])
    evidence={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':I(chain.get('credit_wei')),'balance_wei':balance_wei,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(chain.get('market_fee_bps')),'seller_fixed':I(chain.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_rate,'goods_hold_seconds':hold},'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for name in ('evidence.json','observed.json'):
        (root/name).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
