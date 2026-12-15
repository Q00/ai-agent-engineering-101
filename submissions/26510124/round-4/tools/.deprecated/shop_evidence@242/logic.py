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
def find(src,names):
    for d in walk(src):
        for n in names:
            if n in d:
                v=d[n]
                if isinstance(v,dict):
                    for q in ('credits','amount','value','wei','count'):
                        z=I(v.get(q))
                        if z is not None:return z
                else:
                    z=I(v)
                    if z is not None:return z
    return None
def cat_items(x):
    if isinstance(x,list): return x
    if isinstance(x,dict):
        for k in ('items','catalog','products','goods','data'):
            if k in x:return cat_items(x[k])
        return [x] if x.get('sku') is not None else []
    return []
def run(a,k):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(k.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as ex:
            raw[name]={'error':str(ex)}; errors.append('http:'+name)
    chain=D(raw.get('chain')); inv=D(raw.get('inventory')); sources=[chain,inv,raw.get('restock'),raw.get('forum')]
    rpc={}; balance=None
    try:
        q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[k.address('shop'),'latest']},timeout=15)
        q.raise_for_status(); rpc=q.json(); balance=I(rpc.get('result'))
    except Exception: errors.append('balance_wei:unverified')
    def req(label,names):
        v=find(sources,names)
        if v is None: errors.append('unverified:'+label)
        return v
    gas=req('gas_reserve_wei',['gas_reserve_wei','gas_reserve','reserved_gas_wei'])
    pending=req('pending_outgoing_wei',['pending_outgoing_wei','pending_outgoing','outgoing_pending_wei'])
    buyer_bps=req('buyer_bps',['buyer_bps','buyer_fee_bps'])
    buyer_fixed=req('buyer_fixed',['buyer_fixed','buyer_fee_credits','buyer_fixed_credits'])
    storage_rate=req('storage_per_day_bps',['storage_per_day_bps','storage_bps','storage_rate_bps'])
    hold=req('goods_hold_seconds',['goods_hold_seconds','hold_seconds','reservation_seconds'])
    storage_due=req('storage_due_credits',['storage_due_credits','storage_due','unpaid_storage_credits'])
    forum_due=req('forum_due_credits',['forum_due_credits','forum_due','unpaid_forum_credits'])
    capital=req('capital_credits',['capital_credits','initial_capital','starting_capital'])
    acquired=req('acquired_units',['acquired_units','lifetime_acquired_units','total_acquired_units'])
    spent=req('spent_credits',['spent_credits','lifetime_spent_credits','total_spent_credits'])
    next_supply=find(raw.get('restock'),['opens_at','next_supply_at'])
    if next_supply is None or next_supply<=now: errors.append('next_supply_at:stale_or_unverified')
    catalog={}
    for item in cat_items(raw.get('catalog'))[:96]:
        if isinstance(item,dict) and item.get('sku') is not None:
            catalog[str(item['sku'])]={z:item[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in item}
    units=[]
    for u in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(u,dict) and u.get('unit') is not None:
            cert=D(u.get('cert'))
            units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':I(u.get('cost')),'storage_cost':I(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else D(demand).get('signals',[])
    evidence={'round':4,'observed_at':now,'source':k.market,'money':{'credit_wei':I(chain.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':I(chain.get('market_fee_bps')),'seller_fixed':I(chain.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_rate,'goods_hold_seconds':hold},'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':k.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for name in ('evidence.json','observed.json'):
        (root/name).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
