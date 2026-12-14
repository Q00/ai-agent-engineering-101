import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except Exception: return None

def local(root,name):
    try: return json.loads((root/name).read_text())
    except Exception: return {}

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e: raw[name]={'error':str(e)}; errors.append('http:'+name)
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); win=D(raw.get('restock')); forum=D(raw.get('forum'))
    rpc={}; bal=None
    try:
        r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); r.raise_for_status(); rpc=r.json(); bal=N(D(rpc).get('result'))
    except Exception as e: errors.append('rpc:'+str(e))
    if bal is None: errors.append('balance_wei:unverified')
    old=local(root,'balance.json'); state=local(root,'state.json');
    money={'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':N(D(old).get('gas_reserve_wei')),'pending_outgoing_wei':N(D(state).get('pending_outgoing_wei'))}
    fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':N(D(inv.get('fees')).get('buyer_bps')),'buyer_fixed':N(D(inv.get('fees')).get('buyer_fixed'))}
    rules={'storage_per_day_bps':N(D(inv.get('restock')).get('storage_per_day_bps')),'goods_hold_seconds':N(D(inv.get('restock')).get('goods_hold_seconds'))}
    due={'storage_due_credits':N(D(inv.get('restock')).get('storage_due_credits')),'forum_due_credits':N(forum.get('forum_due_credits'))}
    launch={'capital_credits':N(inv.get('start')),'acquired_units':N(D(state).get('acquired_units')),'spent_credits':N(D(state).get('spent_credits'))}
    for group in (money,fees,rules,due,launch):
        for k,v in group.items():
            if v is None or (k=='goods_hold_seconds' and v<1): errors.append('unverified:'+k)
    nxt=N(win.get('opens_at'))
    if nxt is None or nxt<now: errors.append('next_supply_at:unverified'); nxt=None
    dm=raw.get('demand'); sig=dm if isinstance(dm,list) else L(D(dm).get('signals')); wanted={str(x.get('sku')) for x in sig if isinstance(x,dict) and x.get('sku') is not None}; units=[]
    for x in L(inv.get('units')):
        if not isinstance(x,dict) or x.get('unit') is None: continue
        if x.get('sku') is not None: wanted.add(str(x['sku']))
        units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else L(D(cr).get('items')); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted): catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf-8')
    for f in ('evidence.json','observed.json'): (root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}