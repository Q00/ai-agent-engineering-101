import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def ls(x): return x if isinstance(x,list) else []
def n(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except: return None
def pick(*xs):
    for x in xs:
        z=n(x)
        if z is not None:return z
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
    for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
        except Exception as e: raw[name]={'error':str(e)};errs.append('http:'+name)
    ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rest=d(raw.get('restock')); forum=d(raw.get('forum'))
    rpc={}; bal=None
    try:
        r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();bal=n(d(rpc).get('result'))
    except Exception as e: errs.append('rpc:'+str(e))
    if bal is None: errs.append('balance_wei:unverified')
    def old():
        try:return json.loads((root/'observed.json').read_text())
        except:return {}
    prev=old(); pm=d(prev.get('money')); pf=d(prev.get('fees')); pr=d(prev.get('rules')); pl=d(prev.get('launch'))
    gas=pick(inv.get('gas_reserve_wei'),pm.get('gas_reserve_wei')); pending=pick(inv.get('pending_outgoing_wei'),pm.get('pending_outgoing_wei'))
    bb=pick(inv.get('buyer_bps'),pf.get('buyer_bps')); bf=pick(inv.get('buyer_fixed'),pf.get('buyer_fixed'))
    sb=pick(inv.get('storage_per_day_bps'),rest.get('storage_per_day_bps'),pr.get('storage_per_day_bps')); hold=pick(inv.get('goods_hold_seconds'),rest.get('goods_hold_seconds'),pr.get('goods_hold_seconds'))
    sd=pick(inv.get('storage_due_credits'),prev.get('storage_due_credits')); fd=pick(forum.get('forum_due_credits'),forum.get('due_credits'),prev.get('forum_due_credits'))
    st=d(inv.get('start')); cap=pick(st.get('capital_credits'),st.get('credits')); acq=pick(inv.get('acquired_units'),pl.get('acquired_units')); spent=pick(inv.get('spent_credits'),pl.get('spent_credits'))
    for k,v in {'gas_reserve_wei':gas,'pending_outgoing_wei':pending,'buyer_bps':bb,'buyer_fixed':bf,'storage_per_day_bps':sb,'goods_hold_seconds':hold,'storage_due_credits':sd,'forum_due_credits':fd,'acquired_units':acq,'spent_credits':spent}.items():
        if v is None or (k=='goods_hold_seconds' and v<1):errs.append('unverified:'+k)
    nxt=pick(rest.get('opens_at'),rest.get('next_supply_at'))
    if nxt is None or nxt<now:nxt=None;errs.append('next_supply_at:unverified')
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else ls(d(demand).get('signals')); wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
    units=[]
    for x in ls(inv.get('units')):
        if not isinstance(x,dict) or x.get('unit') is None:continue
        wanted.add(str(x.get('sku'))); cert=d(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else ls(d(cat).get('items')); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':n(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':pick(ch.get('market_fee_bps'),ch.get('seller_bps')),'seller_fixed':pick(ch.get('network_fee_credits'),ch.get('seller_fixed')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':sb,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':{'capital_credits':cap,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}