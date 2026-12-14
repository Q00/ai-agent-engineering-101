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
def P(*xs):
    for x in xs:
        v=N(x)
        if v is not None:return v
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)};errors.append('http:'+name)
    chain=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); forum=D(raw.get('forum'))
    acct=D(inv.get('accounting')); charges=D(inv.get('charges')); invrest=D(inv.get('restock'))
    rpc={};balance=None
    try:
        r=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();balance=N(D(rpc).get('result'))
    except Exception as e: errors.append('rpc:'+str(e))
    if balance is None: errors.append('balance_wei:unverified')
    try: old=json.loads((root/'observed.json').read_text())
    except Exception: old={}
    om=D(old.get('money')); of=D(old.get('fees')); orules=D(old.get('rules')); ol=D(old.get('launch'))
    gas=P(inv.get('gas_reserve_wei'),invrest.get('gas_reserve_wei'),acct.get('gas_reserve_wei'),om.get('gas_reserve_wei'))
    pending=P(inv.get('pending_outgoing_wei'),invrest.get('pending_outgoing_wei'),acct.get('pending_outgoing_wei'),om.get('pending_outgoing_wei'))
    buyer_bps=P(inv.get('buyer_bps'),acct.get('buyer_bps'),chain.get('buyer_bps'),of.get('buyer_bps'))
    buyer_fixed=P(inv.get('buyer_fixed'),acct.get('buyer_fixed'),chain.get('buyer_fixed'),of.get('buyer_fixed'))
    storage_rule=P(inv.get('storage_per_day_bps'),invrest.get('storage_per_day_bps'),acct.get('storage_per_day_bps'),rest.get('storage_per_day_bps'),orules.get('storage_per_day_bps'))
    hold=P(inv.get('goods_hold_seconds'),invrest.get('goods_hold_seconds'),acct.get('goods_hold_seconds'),rest.get('goods_hold_seconds'),orules.get('goods_hold_seconds'))
    storage_due=P(inv.get('storage_due_credits'),charges.get('storage_due_credits'),acct.get('storage_due_credits'),invrest.get('storage_due_credits'),old.get('storage_due_credits'))
    forum_due=P(inv.get('forum_due_credits'),charges.get('forum_due_credits'),acct.get('forum_due_credits'),forum.get('forum_due_credits'),forum.get('due_credits'),old.get('forum_due_credits'))
    start=D(inv.get('start')); capital=P(start.get('capital_credits'),start.get('credits'),inv.get('capital_credits'),acct.get('capital_credits'),ol.get('capital_credits'))
    acquired=P(inv.get('acquired_units'),inv.get('confirmed_units'),acct.get('acquired_units'),invrest.get('acquired_units'),ol.get('acquired_units'))
    spent=P(inv.get('spent_credits'),inv.get('confirmed_spent'),acct.get('spent_credits'),invrest.get('spent_credits'),ol.get('spent_credits'))
    vals={'gas_reserve_wei':gas,'pending_outgoing_wei':pending,'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed,'storage_per_day_bps':storage_rule,'goods_hold_seconds':hold,'storage_due_credits':storage_due,'forum_due_credits':forum_due,'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent}
    for k,v in vals.items():
        if v is None or (k=='goods_hold_seconds' and v<1): errors.append('unverified:'+k)
    next_supply=P(rest.get('opens_at'),rest.get('next_supply_at'))
    if next_supply is None or next_supply<now: next_supply=None;errors.append('next_supply_at:unverified')
    dm=raw.get('demand');signals=dm if isinstance(dm,list) else L(D(dm).get('signals')); wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None};units=[]
    for x in L(inv.get('units')):
        if not isinstance(x,dict) or x.get('unit') is None:continue
        wanted.add(str(x.get('sku')));cert=D(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    cat=raw.get('catalog');rows=cat if isinstance(cat,list) else L(D(cat).get('items'));catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    evidence={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(chain.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':P(chain.get('market_fee_bps'),chain.get('seller_bps')),'seller_fixed':P(chain.get('network_fee_credits'),chain.get('seller_fixed')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_rule,'goods_hold_seconds':hold},'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for fn in ('evidence.json','observed.json'):(root/fn).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}