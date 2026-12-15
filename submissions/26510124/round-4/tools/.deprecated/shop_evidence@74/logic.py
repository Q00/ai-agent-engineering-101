import json,time,httpx
from pathlib import Path

def nonneg(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None

def getnum(*objs,key):
    for o in objs:
        if isinstance(o,dict) and key in o:
            v=nonneg(o[key])
            if v is not None:return v
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop'); p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    rs=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    try: bal=json.loads((p/'balance.json').read_text())
    except Exception: bal={}
    try: state=json.loads((p/'state.json').read_text())
    except Exception: state={}
    money={'credit_wei':getnum(ch,key='credit_wei'),'balance_wei':getnum(bal,inv,key='balance_wei'),'gas_reserve_wei':getnum(bal,state,key='gas_reserve_wei'),'pending_outgoing_wei':getnum(bal,state,key='pending_outgoing_wei')}
    for key,val in money.items():
        if val is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':getnum(ch,key='market_fee_bps'),'seller_fixed':getnum(ch,key='network_fee_credits'),'buyer_bps':getnum(state,inv,key='buyer_bps'),'buyer_fixed':getnum(state,inv,key='buyer_fixed')}
    for key,val in fees.items():
        if val is None: errors.append('fees.'+key+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',[]) if isinstance(cat,dict) else [])
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
    if not catalog: errors.append('catalog invalid or empty')
    src=inv.get('units')
    units=[]
    if not isinstance(src,list): errors.append('inventory.units unavailable')
    else:
        for x in src:
            if not isinstance(x,dict) or x.get('unit') is None: continue
            u={'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':x.get('grade_observed_at'),'cost':nonneg(x.get('cost')),'storage_cost':nonneg(x.get('storage_cost')),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':x.get('supply_grade'),'expires_at':x.get('expires_at')}
            units.append(u)
    rules={'storage_per_day_bps':getnum(inv,state,key='storage_per_day_bps'),'goods_hold_seconds':getnum(inv,state,key='goods_hold_seconds')}
    due={'storage_due_credits':getnum(inv,state,key='storage_due_credits'),'forum_due_credits':getnum(inv,state,key='forum_due_credits')}
    for key,val in {**rules,**due}.items():
        if val is None or (key=='goods_hold_seconds' and val<1): errors.append(key+' unavailable')
    nxt=rs.get('opens_at') if nonneg(rs.get('opens_at')) is not None else None
    if nxt is None: errors.append('next_supply_at unavailable')
    launch={'capital_credits':getnum(inv,key='start'),'acquired_units':getnum(inv,state,key='acquired_units'),'spent_credits':getnum(inv,state,key='spent_credits')}
    for key,val in launch.items():
        if val is None: errors.append('launch.'+key+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':errors},ensure_ascii=False),encoding='utf-8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
