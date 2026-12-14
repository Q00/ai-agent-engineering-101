import json,time,httpx
from pathlib import Path

def rec(x,names):
    if isinstance(x,dict):
        for n in names:
            v=x.get(n)
            if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
        for v in x.values():
            q=rec(v,names)
            if q is not None:return q
    elif isinstance(x,list):
        for v in x:
            q=rec(v,names)
            if q is not None:return q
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
    def load(n):
        try:return json.loads((p/n).read_text())
        except Exception:return {}
    bal,state,intents=load('balance.json'),load('state.json'),load('intents.json')
    chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    ir=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
    money={'credit_wei':chain.get('credit_wei'),'balance_wei':rec(bal,['balance_wei']),'gas_reserve_wei':rec([bal,state,intents],['gas_reserve_wei']),'pending_outgoing_wei':rec([bal,state,intents],['pending_outgoing_wei'])}
    for n,v in money.items():
        if not isinstance(v,int) or v<0 or (n=='credit_wei' and v==0):errors.append('money.'+n+' unavailable')
    fees={'seller_bps':chain.get('market_fee_bps'),'seller_fixed':chain.get('network_fee_credits'),'buyer_bps':rec([state,inv],['buyer_bps']),'buyer_fixed':rec([state,inv],['buyer_fixed'])}
    for n,v in fees.items():
        if not isinstance(v,int) or v<0:errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else c.get('items',[]) if isinstance(c,dict) else []
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog:errors.append('catalog invalid or empty')
    units=[]
    if isinstance(inv.get('units'),list):
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:units.append({q:x[q] for q in ('unit','sku','name','kind','cost','grade','expires_at','cert') if q in x})
    else:errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':rec([inv,ir],['storage_per_day_bps']),'goods_hold_seconds':rec([inv,ir],['goods_hold_seconds'])}
    due={'storage_due_credits':rec([inv,ir,raw.get('forum')],['storage_due_credits']),'forum_due_credits':rec([inv,ir,raw.get('forum')],['forum_due_credits'])}
    for n,v in dict(rules,**due).items():
        if not isinstance(v,int) or v<0 or (n=='goods_hold_seconds' and v<1):errors.append(n+' unavailable')
    opens=rest.get('opens_at'); nxt=opens if isinstance(opens,int) and opens>=now else None
    if nxt is None:errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':inv.get('start') if isinstance(inv.get('start'),int) else rec(inv,['capital_credits']),'acquired_units':rec([state,inv],['acquired_units']),'spent_credits':rec([state,inv],['spent_credits'])}
    for n,v in launch.items():
        if not isinstance(v,int) or v<0:errors.append('launch.'+n+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':errors},ensure_ascii=False),encoding='utf8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
