import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def nonneg(x):
    try:
        if isinstance(x,bool) or x is None:return None
        n=int(x,0) if isinstance(x,str) else int(x)
        return n if n>=0 else None
    except:return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)};errors.append('http:'+name)
    ch=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rest=obj(raw.get('restock'))
    rpc={}; balance=None
    if isinstance(ch.get('rpc'),str):
        try:
            q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();balance=nonneg(obj(rpc).get('result'))
        except Exception as e: errors.append('rpc:'+str(e))
    if balance is None: errors.append('balance_wei:unverified')
    # Only explicit inventory/account fields are accepted; no recursive guesses.
    def field(name):
        for source in (inv, obj(inv.get('account')), obj(inv.get('restock'))):
            v=nonneg(source.get(name))
            if v is not None:return v
        errors.append('unverified:'+name);return None
    gas=field('gas_reserve_wei'); pending=field('pending_outgoing_wei')
    buyer_bps=field('buyer_bps'); buyer_fixed=field('buyer_fixed')
    storage_due=field('storage_due_credits'); forum_due=None
    if isinstance(raw.get('forum'),dict): forum_due=nonneg(raw['forum'].get('due_credits'))
    if forum_due is None: errors.append('unverified:forum_due_credits')
    storage_bps=field('storage_per_day_bps'); hold=field('goods_hold_seconds')
    acquired=field('acquired_units'); spent=field('spent_credits'); capital=field('capital_credits')
    nxt=nonneg(rest.get('opens_at'))
    if nxt is None: errors.append('next_supply_at:unverified')
    units=[]
    for u in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if not isinstance(u,dict) or u.get('unit') is None: continue
        cert=obj(u.get('cert')); units.append({'id':u.get('unit'),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':u.get('cost'),'storage_cost':u.get('storage_cost'),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':u.get('expires_at')})
    rows=raw.get('catalog') if isinstance(raw.get('catalog'),list) else obj(raw.get('catalog')).get('items',[]); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    dm=raw.get('demand'); signals=dm if isinstance(dm,list) else obj(dm).get('signals',[])
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':nonneg(ch.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':{'seller_bps':nonneg(ch.get('market_fee_bps')),'seller_fixed':nonneg(ch.get('network_fee_credits')),'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed},'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':{'storage_per_day_bps':storage_bps,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':capital,'acquired_units':acquired,'spent_credits':spent},'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf-8')
    for fn in ('evidence.json','observed.json'):(root/fn).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
