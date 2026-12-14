import json,time,httpx
from pathlib import Path

def getnum(x, keys):
    if isinstance(x,dict):
        for k in keys:
            v=x.get(k)
            if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
        for v in x.values():
            q=getnum(v,keys)
            if q is not None:return q
    if isinstance(x,list):
        for v in x:
            q=getnum(v,keys)
            if q is not None:return q
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','GET','/api/chain',False),('catalog','GET','/api/catalog',False),('demand','GET','/api/demand',False),('restock','GET','/api/restock',False),('forum','GET','/api/forum',False),('inventory','GET','/api/inventory',True)]
    for name,method,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.request(method,base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    def load(n):
        try:return json.loads((p/n).read_text())
        except Exception:return {}
    bal=load('balance.json'); state=load('state.json'); inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    money={'credit_wei':ch.get('credit_wei'),'balance_wei':bal.get('balance_wei'),'gas_reserve_wei':bal.get('gas_reserve_wei'),'pending_outgoing_wei':bal.get('pending_outgoing_wei')}
    for n,v in money.items():
        if not isinstance(v,int) or v<0 or (n=='credit_wei' and v==0):errors.append('money.'+n+' unavailable')
    fees={'seller_bps':ch.get('market_fee_bps'),'seller_fixed':ch.get('network_fee_credits'),'buyer_bps':state.get('buyer_bps'),'buyer_fixed':state.get('buyer_fixed')}
    for n,v in fees.items():
        if not isinstance(v,int) or v<0:errors.append('fees.'+n+' unavailable')
    catraw=raw.get('catalog'); rows=catraw if isinstance(catraw,list) else (catraw.get('items',[]) if isinstance(catraw,dict) else [])
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog:errors.append('catalog invalid or empty')
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None: units.append({q:x[q] for q in ('unit','sku','name','kind','cost','grade','expires_at','cert') if q in x})
    if not isinstance(inv.get('units'),list):errors.append('inventory.units unavailable')
    rules={n:getnum(inv,[n]) for n in ('storage_per_day_bps','goods_hold_seconds')}
    due={n:getnum([inv.get('restock'),inv,raw.get('forum')],[n]) for n in ('storage_due_credits','forum_due_credits')}
    for n,v in {**rules,**due}.items():
        if not isinstance(v,int) or v<0 or (n=='goods_hold_seconds' and v<1):errors.append(n+' unavailable')
    nxt=rest.get('opens_at')
    if not isinstance(nxt,int) or nxt<now:errors.append('next_supply_at unavailable or stale'); nxt=None
    launch={'capital_credits':inv.get('start'),'acquired_units':state.get('acquired_units'),'spent_credits':state.get('spent_credits')}
    for n,v in launch.items():
        if not isinstance(v,int) or v<0:errors.append('launch.'+n+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else (d.get('signals',d.get('events',[])) if isinstance(d,dict) else [])
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':errors},ensure_ascii=False),encoding='utf8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
