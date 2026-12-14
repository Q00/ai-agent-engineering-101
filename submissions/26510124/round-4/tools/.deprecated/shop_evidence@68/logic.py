import json,time,httpx
from pathlib import Path

def val(x,names):
    if isinstance(x,dict):
        for n in names:
            v=x.get(n)
            if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
        for v in x.values():
            q=val(v,names)
            if q is not None:return q
    elif isinstance(x,list):
        for v in x:
            q=val(v,names)
            if q is not None:return q
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; err=[]
    for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
        except Exception as e:
            raw[n]={'error':type(e).__name__+': '+str(e)};err.append(n+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    def load(f):
        try:return json.loads((p/f).read_text())
        except Exception:return {}
    bal,state,ints=load('balance.json'),load('state.json'),load('intents.json')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; rs=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    money={'credit_wei':ch.get('credit_wei'),'balance_wei':val(bal,['balance_wei']),'gas_reserve_wei':val([bal,state],['gas_reserve_wei']),'pending_outgoing_wei':val([bal,state,ints],['pending_outgoing_wei'])}
    for n,x in money.items():
        if not isinstance(x,int) or x<0 or n=='credit_wei' and x==0:err.append('money.'+n+' unavailable')
    fees={'seller_bps':ch.get('market_fee_bps'),'seller_fixed':ch.get('network_fee_credits'),'buyer_bps':val([state,inv],['buyer_bps']),'buyer_fixed':val([state,inv],['buyer_fixed'])}
    for n,x in fees.items():
        if not isinstance(x,int) or x<0:err.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else c.get('items',[]) if isinstance(c,dict) else []
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog:err.append('catalog invalid or empty')
    units=[]
    if isinstance(inv.get('units'),list):
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:units.append({q:x[q] for q in ('unit','sku','name','kind','cost','grade','expires_at','cert') if q in x})
    else:err.append('inventory.units unavailable')
    rr=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
    rules={'storage_per_day_bps':val([inv,rr],['storage_per_day_bps']),'goods_hold_seconds':val([inv,rr],['goods_hold_seconds'])}
    due={'storage_due_credits':val([inv,rr,raw.get('forum')],['storage_due_credits']),'forum_due_credits':val([inv,rr,raw.get('forum')],['forum_due_credits'])}
    for n,x in {**rules,**due}.items():
        if not isinstance(x,int) or x<0 or n=='goods_hold_seconds' and x<1:err.append(n+' unavailable')
    open_now=rs.get('open') is True
    nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) else None
    if nxt is None:err.append('next_supply_at unavailable')
    elif nxt<now and not open_now:err.append('next_supply_at stale and window closed');nxt=None
    launch={'capital_credits':val(inv,['start','capital_credits']),'acquired_units':val([state,inv],['acquired_units']),'spent_credits':val([state,inv],['spent_credits'])}
    for n,x in launch.items():
        if not isinstance(x,int) or x<0:err.append('launch.'+n+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':err},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':err},ensure_ascii=False),encoding='utf8')
    return {'ok':not err,'errors':err,'catalog_count':len(catalog),'unit_count':len(units)}
