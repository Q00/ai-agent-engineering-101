import json,time,httpx
from pathlib import Path

def num(x,k):
    if isinstance(x,dict) and isinstance(x.get(k),int) and not isinstance(x.get(k),bool) and x[k]>=0:return x[k]
    return None

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    for n,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
        except Exception as e:
            raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
    p=Path('state/shop');p.mkdir(parents=True,exist_ok=True)
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf8')
    def load(n):
        try:return json.loads((p/n).read_text())
        except Exception:return {}
    bal,state,intents=load('balance.json'),load('state.json'),load('intents.json')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; rs=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    money={'credit_wei':num(ch,'credit_wei'),'balance_wei':num(bal,'balance_wei'),'gas_reserve_wei':num(bal,'gas_reserve_wei'),'pending_outgoing_wei':num(bal,'pending_outgoing_wei')}
    for n,v in money.items():
        if v is None or (n=='credit_wei' and v==0):errors.append('money.'+n+' unavailable')
    fees={'seller_bps':num(ch,'market_fee_bps'),'seller_fixed':num(ch,'network_fee_credits'),'buyer_bps':num(state,'buyer_bps'),'buyer_fixed':num(state,'buyer_fixed')}
    for n,v in fees.items():
        if v is None:errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else c.get('items',[]) if isinstance(c,dict) else []
    catalog={str(x['sku']):{q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    if not catalog:errors.append('catalog invalid or empty')
    units=inv.get('units') if isinstance(inv.get('units'),list) else None
    if units is None:errors.append('inventory.units unavailable')
    else: units=[{q:x[q] for q in ('unit','sku','name','kind','cost','grade','expires_at','cert') if q in x} for x in units if isinstance(x,dict) and x.get('unit') is not None]
    rules={'storage_per_day_bps':num(inv,'storage_per_day_bps'),'goods_hold_seconds':num(inv,'goods_hold_seconds')}
    due={'storage_due_credits':num(inv,'storage_due_credits'),'forum_due_credits':num(inv,'forum_due_credits')}
    for n,v in dict(rules,**due).items():
        if v is None or n=='goods_hold_seconds' and v<1:errors.append(n+' unavailable')
    nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) and rs['opens_at']>=now else None
    if nxt is None:errors.append('next_supply_at unavailable or stale')
    launch={'capital_credits':num(inv,'start'),'acquired_units':num(inv,'acquired_units'),'spent_credits':num(inv,'spent_credits')}
    for n,v in launch.items():
        if v is None:errors.append('launch.'+n+' unavailable')
    d=raw.get('demand'); demand=d if isinstance(d,list) else d.get('signals',d.get('events',[])) if isinstance(d,dict) else []
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units or [],'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (p/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    (p/'observed.json').write_text(json.dumps({'observed_at':now,'raw_refs':['state/shop/evidence_raw.json'],'errors':errors},ensure_ascii=False),encoding='utf8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units or [])}
