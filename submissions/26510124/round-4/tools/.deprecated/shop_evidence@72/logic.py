import json,time,httpx
from pathlib import Path

def integer(obj,key):
    if isinstance(obj,dict) and isinstance(obj.get(key),int) and not isinstance(obj.get(key),bool) and obj[key]>=0:return obj[key]
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    def load(n):
        try:return json.loads((p/n).read_text())
        except Exception:return {}
    bal,state,intents=load('balance.json'),load('state.json'),load('intents.json')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    money={'credit_wei':integer(ch,'credit_wei'),'balance_wei':integer(bal,'balance_wei'),'gas_reserve_wei':integer(bal,'gas_reserve_wei'),'pending_outgoing_wei':integer(bal,'pending_outgoing_wei')}
    for n,v in money.items():
        if v is None or (n=='credit_wei' and v==0):errors.append('money.'+n+' unavailable')
    fees={'seller_bps':integer(ch,'market_fee_bps'),'seller_fixed':integer(ch,'network_fee_credits'),'buyer_bps':integer(state,'buyer_bps'),'buyer_fixed':integer(state,'buyer_fixed')}
    for n,v in fees.items():
        if v is None:errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else c.get('items',[]) if isinstance(c,dict) else []
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog:errors.append('catalog invalid or empty')
    units=[]
    if isinstance(inv.get('units'),list):
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:units.append({q:x[q] for q in ('unit','sku','name','kind','cost','grade','expires_at','cert') if q in x})
    else:errors.append('inventory.units unavailable')
    def iv(key):
        v=integer(inv,key)
        if v is None:errors.append(key+' unavailable')
        return v
    rules={'storage_per_day_bps':iv('storage_per_day_bps'),'goods_hold_seconds':iv('goods_hold_seconds')}
    if rules['goods_hold_seconds'] is not None and rules['goods_hold_seconds']<1:errors.append('goods_hold_seconds unavailable')
    due={'storage_due_credits':iv('storage_due_credits'),'forum_due_credits':iv('forum_due_credits')}
    nxt=rest.get('opens_at') if isinstance(rest.get('opens_at'),int) and rest['opens_at']>=now else None
    if nxt is None:errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':integer(inv,'start'),'acquired_units':integer(inv,'acquired_units'),'spent_credits':integer(inv,'spent_credits')}
    for n,v in launch.items():
        if v is None:errors.append('launch.'+n+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':errors},ensure_ascii=False),encoding='utf8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
