import json,time,httpx
from pathlib import Path

def nn(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pick(*ds,key=None):
    for d in ds:
        if isinstance(d,dict):
            v=nn(d.get(key))
            if v is not None:return v
    return None
def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    for n,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
        except Exception as e: raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; rr=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    try: bal=json.loads((p/'balance.json').read_text())
    except Exception: bal={}
    try: state=json.loads((p/'state.json').read_text())
    except Exception: state={}
    cw=pick(ch,key='credit_wei'); credits=pick(inv,key='balance')
    bwei=pick(bal,key='balance_wei')
    if bwei is None and cw is not None and credits is not None: bwei=credits*cw
    money={'credit_wei':cw,'balance_wei':bwei,'gas_reserve_wei':pick(bal,key='gas_reserve_wei'),'pending_outgoing_wei':pick(bal,key='pending_outgoing_wei')}
    for z,v in money.items():
        if v is None: errors.append('money.'+z+' unavailable')
    fees={'seller_bps':pick(ch,key='market_fee_bps'),'seller_fixed':pick(ch,key='network_fee_credits'),'buyer_bps':pick(state,inv,key='buyer_bps'),'buyer_fixed':pick(state,inv,key='buyer_fixed')}
    for z,v in fees.items():
        if v is None: errors.append('fees.'+z+' unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else c.get('items',[]) if isinstance(c,dict) else []
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog: errors.append('catalog invalid or empty')
    src=inv.get('units'); units=[]
    if not isinstance(src,list): errors.append('inventory.units unavailable')
    else:
        for x in src:
            if isinstance(x,dict) and x.get('unit') is not None:
                units.append({q:x.get(q) for q in ('id','sku','kind','grade','grade_observed_at','cost','storage_cost','available','supplied_at','supply_grade','expires_at') for _ in [0]})
                units[-1]['id']=x.get('unit')
    nested=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
    rules={'storage_per_day_bps':pick(inv,nested,state,key='storage_per_day_bps'),'goods_hold_seconds':pick(inv,nested,state,key='goods_hold_seconds')}
    due={'storage_due_credits':pick(inv,nested,state,key='storage_due_credits'),'forum_due_credits':pick(inv,nested,state,key='forum_due_credits')}
    for z,v in {**rules,**due}.items():
        if v is None or z=='goods_hold_seconds' and v<1: errors.append(z+' unavailable')
    nxt=pick(rr,nested,key='next_supply_at')
    if nxt is None: nxt=pick(rr,key='opens_at')
    if nxt is None or nxt<now: errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':pick(inv,key='start'),'acquired_units':pick(inv,state,key='acquired_units'),'spent_credits':pick(inv,state,key='spent_credits')}
    for z,v in launch.items():
        if v is None: errors.append('launch.'+z+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':errors},ensure_ascii=False),encoding='utf8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
