import json,time,httpx
from pathlib import Path

def n(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None

def load(p):
    try:return json.loads(p.read_text())
    except Exception:return {}

def first(ds,keys):
    for d in ds:
        if isinstance(d,dict):
            for key in keys:
                v=n(d.get(key), key in ('goods_hold_seconds',))
                if v is not None:return v
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; rest=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}; window=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    bal=load(p/'balance.json'); state=load(p/'state.json'); intents=load(p/'intents.json')
    cw=n(ch.get('credit_wei')); bcred=n(inv.get('balance')); bwei=n(bal.get('balance_wei'))
    if bwei is None and cw is not None and bcred is not None:bwei=bcred*cw
    money={'credit_wei':cw,'balance_wei':bwei,'gas_reserve_wei':n(bal.get('gas_reserve_wei')),'pending_outgoing_wei':n(bal.get('pending_outgoing_wei'))}
    for z,v in money.items():
        if v is None:errors.append('money.'+z+' unavailable')
    fees={'seller_bps':n(ch.get('market_fee_bps')),'seller_fixed':n(ch.get('network_fee_credits')),'buyer_bps':first([state,inv,rest],['buyer_bps']),'buyer_fixed':first([state,inv,rest],['buyer_fixed'])}
    for z,v in fees.items():
        if v is None:errors.append('fees.'+z+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else cat.get('items',[]) if isinstance(cat,dict) else []
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog:errors.append('catalog invalid or empty')
    units=[]; src=inv.get('units')
    if not isinstance(src,list):errors.append('inventory.units unavailable')
    else:
        for x in src:
            if isinstance(x,dict) and x.get('unit') is not None:
                cert=x.get('cert') if isinstance(x.get('cert'),dict) else {}
                units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':x.get('grade_observed_at'),'cost':n(x.get('cost')),'storage_cost':n(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':x.get('supply_grade',cert.get('grade')),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':first([inv,rest,state],['storage_per_day_bps']),'goods_hold_seconds':first([inv,rest,state],['goods_hold_seconds'])}
    due={'storage_due_credits':first([inv,rest,state],['storage_due_credits']),'forum_due_credits':first([inv,rest,state],['forum_due_credits'])}
    for z,v in {**rules,**due}.items():
        if v is None:errors.append(z+' unavailable')
    nxt=first([window,rest],['opens_at','next_supply_at'])
    if nxt is None or nxt<now:errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':first([inv,state],['start','capital_credits']),'acquired_units':first([inv,state],['acquired_units']),'spent_credits':first([inv,state],['spent_credits'])}
    for z,v in launch.items():
        if v is None:errors.append('launch.'+z+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':demand,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':sorted(set(errors)),'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf8')
    return {'ok':not errors,'errors':sorted(set(errors)),'catalog_count':len(catalog),'unit_count':len(units)}
