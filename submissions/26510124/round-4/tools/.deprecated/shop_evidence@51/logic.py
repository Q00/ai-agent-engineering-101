import json,time,httpx
from pathlib import Path

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=headers,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False),encoding='utf-8')
    def num(x,keys):
        if isinstance(x,dict):
            for key in keys:
                v=x.get(key)
                if isinstance(v,int) and not isinstance(v,bool) and v>=0:return v
        return None
    def arr(x,keys):
        if isinstance(x,list): return x
        if isinstance(x,dict):
            for key in keys:
                if isinstance(x.get(key),list): return x[key]
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
    # Chain metadata is not wallet balance; balance must come from a verified local bank observation.
    bal=None; gas=None; pending=None
    try:
        b=json.loads(Path('state/shop/balance.json').read_text())
        bal=num(b,['balance_wei']); gas=num(b,['gas_reserve_wei']); pending=num(b,['pending_outgoing_wei'])
    except Exception: pass
    money={'credit_wei':num(ch,['credit_wei']),'balance_wei':bal,'gas_reserve_wei':gas,'pending_outgoing_wei':pending}
    for key,v in money.items():
        if v is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':num(ch,['market_fee_bps']),'seller_fixed':num(ch,['network_fee_credits']),'buyer_bps':None,'buyer_fixed':None}
    for key in ('buyer_bps','buyer_fixed'): errors.append('fees.'+key+' unavailable')
    ca=arr(raw.get('catalog'),['skus','items','catalog']) or []
    catalog={}
    for x in ca:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={key:x[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in x}
    if not catalog: errors.append('catalog invalid or empty')
    us=arr(inv,['units'])
    if us is None: errors.append('inventory.units unavailable'); us=[]
    units=[]
    for x in us:
        if isinstance(x,dict):
            y=dict(x); y.setdefault('id',y.get('unit')); units.append(y)
    ds=arr(raw.get('demand'),['signals','demand_signals','events'])
    if ds is None: errors.append('demand invalid'); ds=[]
    op=num(rest,['opens_at']); cl=num(rest,['closes_at']); nxt=op if op is not None and op>=now else None
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    storage=num(inv,['storage_due_credits','storage_due']); forum=None
    rules=inv.get('restock') if isinstance(inv.get('restock'),dict) else {}
    sp=num(rules,['storage_per_day_bps']); hold=num(rules,['goods_hold_seconds'])
    for key,v in [('storage_due_credits',storage),('forum_due_credits',forum),('rules.storage_per_day_bps',sp),('rules.goods_hold_seconds',hold)]:
        if v is None or (key.endswith('goods_hold_seconds') and v<1): errors.append(key+' unavailable')
    launch={'capital_credits':num(inv,['start']),'acquired_units':None,'spent_credits':None}
    for key,v in launch.items():
        if v is None: errors.append('launch.'+key+' unavailable')
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':ds,'sales':[],'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
