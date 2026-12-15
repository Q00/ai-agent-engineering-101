import json,time,httpx
from pathlib import Path

def integer(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None

def read(p):
    try:return json.loads(p.read_text())
    except Exception:return {}

def find(ds,keys,positive=False):
    for d in ds:
        if isinstance(d,dict):
            for key in keys:
                v=integer(d.get(key),positive)
                if v is not None:return v
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=headers,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    win=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    local_bal=read(p/'balance.json'); state=read(p/'state.json'); intents=read(p/'intents.json')
    credit_wei=integer(ch.get('credit_wei')); balance_credits=integer(inv.get('balance'))
    balance_wei=integer(local_bal.get('balance_wei'))
    if balance_wei is None and credit_wei is not None and balance_credits is not None: balance_wei=balance_credits*credit_wei
    money={'credit_wei':credit_wei,'balance_wei':balance_wei,'gas_reserve_wei':integer(local_bal.get('gas_reserve_wei')),'pending_outgoing_wei':integer(local_bal.get('pending_outgoing_wei'))}
    for key,val in money.items():
        if val is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':integer(ch.get('market_fee_bps')),'seller_fixed':integer(ch.get('network_fee_credits')),'buyer_bps':find([state,inv],['buyer_bps']),'buyer_fixed':find([state,inv],['buyer_fixed'])}
    for key,val in fees.items():
        if val is None: errors.append('fees.'+key+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else cat.get('items',[]) if isinstance(cat,dict) else []
    catalog={}
    for item in rows:
        if isinstance(item,dict) and item.get('sku') is not None:
            catalog[str(item['sku'])]={key:item[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in item}
    if not catalog: errors.append('catalog invalid or empty')
    units=[]; source=inv.get('units')
    if not isinstance(source,list): errors.append('inventory.units unavailable')
    else:
        for item in source:
            if isinstance(item,dict) and item.get('unit') is not None:
                cert=item.get('cert') if isinstance(item.get('cert'),dict) else {}
                units.append({'id':item.get('unit'),'sku':item.get('sku'),'kind':item.get('kind'),'grade':item.get('grade'),'grade_observed_at':item.get('grade_observed_at'),'cost':integer(item.get('cost')),'storage_cost':None,'available':item.get('available',True),'supplied_at':item.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':item.get('expires_at')})
    nested=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
    rules={'storage_per_day_bps':find([nested,inv,state],['storage_per_day_bps']),'goods_hold_seconds':find([nested,inv,state],['goods_hold_seconds'],True)}
    due={'storage_due_credits':find([nested,inv,state],['storage_due_credits']),'forum_due_credits':find([nested,inv,state],['forum_due_credits'])}
    for key,val in {**rules,**due}.items():
        if val is None: errors.append(key+' unavailable')
    next_supply=find([win,nested],['opens_at','next_supply_at'])
    if next_supply is None or next_supply<now: errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':find([inv,state],['start','capital_credits']),'acquired_units':find([inv,state],['acquired_units']),'spent_credits':find([inv,state],['spent_credits'])}
    for key,val in launch.items():
        if val is None: errors.append('launch.'+key+' unavailable')
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else demand.get('signals',demand.get('events',[])) if isinstance(demand,dict) else []
    unresolved=sorted(set(errors))
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':unresolved},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':unresolved,'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
    return {'ok':not unresolved,'errors':unresolved,'catalog_count':len(catalog),'unit_count':len(units)}
