import json,time,httpx
from pathlib import Path

def integer(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None

def read_json(p):
    try:return json.loads(p.read_text())
    except Exception:return {}

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    bal=read_json(p/'balance.json'); state=read_json(p/'state.json')
    credit_wei=integer(ch.get('credit_wei'))
    balance_credits=integer(inv.get('balance'))
    balance_wei=integer(bal.get('balance_wei'))
    if balance_wei is None and credit_wei is not None and balance_credits is not None: balance_wei=balance_credits*credit_wei
    money={'credit_wei':credit_wei,'balance_wei':balance_wei,'gas_reserve_wei':integer(bal.get('gas_reserve_wei')),'pending_outgoing_wei':integer(bal.get('pending_outgoing_wei'))}
    for n,v in money.items():
        if v is None: errors.append('money.'+n+' unavailable')
    fees={'seller_bps':integer(ch.get('market_fee_bps')),'seller_fixed':integer(ch.get('network_fee_credits')),'buyer_bps':integer(state.get('buyer_bps')),'buyer_fixed':integer(state.get('buyer_fixed'))}
    for n,v in fees.items():
        if v is None: errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else c.get('items',[]) if isinstance(c,dict) else []
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    if not catalog: errors.append('catalog invalid or empty')
    src=inv.get('units'); units=[]
    if not isinstance(src,list): errors.append('inventory.units unavailable')
    else:
        for x in src:
            if isinstance(x,dict) and x.get('unit') is not None:
                units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':x.get('grade_observed_at'),'cost':integer(x.get('cost')),'storage_cost':integer(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':x.get('supply_grade'),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':integer(inv.get('storage_per_day_bps')),'goods_hold_seconds':integer(inv.get('goods_hold_seconds'),True)}
    due={'storage_due_credits':integer(inv.get('storage_due_credits')),'forum_due_credits':integer(inv.get('forum_due_credits'))}
    for n,v in {**rules,**due}.items():
        if v is None: errors.append(n+' unavailable')
    rr=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    nxt=integer(rr.get('opens_at'))
    if nxt is None or nxt<now: errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':integer(inv.get('start')),'acquired_units':integer(inv.get('acquired_units')),'spent_credits':integer(inv.get('spent_credits'))}
    for n,v in launch.items():
        if v is None: errors.append('launch.'+n+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':demand,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':sorted(set(errors)),'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
    return {'ok':not errors,'errors':sorted(set(errors)),'catalog_count':len(catalog),'unit_count':len(units)}
