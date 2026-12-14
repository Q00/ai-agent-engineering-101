import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except Exception:return None
def P(*xs):
    for x in xs:
        v=N(x)
        if v is not None:return v
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
    for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
        except Exception as e:raw[name]={'error':str(e)};err.append('http:'+name)
    ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rs=D(raw.get('restock'));fo=D(raw.get('forum'))
    rpc={};bal=None
    try:
        r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json();bal=N(D(rpc).get('result'))
    except Exception as e:err.append('rpc:'+str(e))
    if bal is None:err.append('balance_wei:unverified')
    try:prev=json.loads((root/'observed.json').read_text())
    except Exception:prev={}
    pm=D(prev.get('money'));pf=D(prev.get('fees'));pr=D(prev.get('rules'));pl=D(prev.get('launch'))
    gas=P(iv.get('gas_reserve_wei'),iv.get('gas_reserve'),pm.get('gas_reserve_wei'));pend=P(iv.get('pending_outgoing_wei'),iv.get('pending_outgoing'),pm.get('pending_outgoing_wei'))
    bb=P(iv.get('buyer_bps'),ch.get('buyer_bps'),pf.get('buyer_bps'));bf=P(iv.get('buyer_fixed'),ch.get('buyer_fixed'),pf.get('buyer_fixed'))
    storage=P(iv.get('storage_per_day_bps'),rs.get('storage_per_day_bps'),D(iv.get('restock')).get('storage_per_day_bps'),pr.get('storage_per_day_bps'))
    hold=P(iv.get('goods_hold_seconds'),rs.get('goods_hold_seconds'),D(iv.get('restock')).get('goods_hold_seconds'),pr.get('goods_hold_seconds'))
    sd=P(iv.get('storage_due_credits'),D(iv.get('restock')).get('storage_due_credits'),prev.get('storage_due_credits'));fd=P(fo.get('forum_due_credits'),fo.get('due_credits'),prev.get('forum_due_credits'))
    start=iv.get('start');st=D(start);cap=P(st.get('capital_credits'),st.get('credits'),start if not isinstance(start,dict) else None,iv.get('capital_credits'),pl.get('capital_credits'))
    acq=P(iv.get('acquired_units'),iv.get('confirmed_units'),D(iv.get('restock')).get('acquired_units'),pl.get('acquired_units'));spent=P(iv.get('spent_credits'),iv.get('confirmed_spent'),D(iv.get('restock')).get('spent_credits'),pl.get('spent_credits'))
    for k,v in {'gas_reserve_wei':gas,'pending_outgoing_wei':pend,'buyer_bps':bb,'buyer_fixed':bf,'storage_per_day_bps':storage,'goods_hold_seconds':hold,'storage_due_credits':sd,'forum_due_credits':fd,'capital_credits':cap,'acquired_units':acq,'spent_credits':spent}.items():
        if v is None or (k=='goods_hold_seconds' and v<1):err.append('unverified:'+k)
    nxt=P(rs.get('opens_at'),rs.get('next_supply_at'))
    if nxt is None or nxt<now:nxt=None;err.append('next_supply_at:unverified')
    dm=raw.get('demand');sig=dm if isinstance(dm,list) else L(D(dm).get('signals'));wanted={str(x.get('sku')) for x in sig if isinstance(x,dict) and x.get('sku') is not None};units=[]
    for x in L(iv.get('units')):
        if not isinstance(x,dict) or x.get('unit') is None:continue
        wanted.add(str(x.get('sku')));c=D(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    cat=raw.get('catalog');rows=cat if isinstance(cat,list) else L(D(cat).get('items'));catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':N(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pend},'fees':{'seller_bps':P(ch.get('market_fee_bps'),ch.get('seller_bps')),'seller_fixed':P(ch.get('network_fee_credits'),ch.get('seller_fixed')),'buyer_bps':bb,'buyer_fixed':bf},'storage_due_credits':sd,'forum_due_credits':fd,'rules':{'storage_per_day_bps':storage,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':{'capital_credits':cap,'acquired_units':acq,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}