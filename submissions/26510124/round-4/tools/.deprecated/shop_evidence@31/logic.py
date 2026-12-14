import json,time,httpx
from pathlib import Path

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    def find(x,names):
        if isinstance(x,dict):
            for n in names:
                if n in x and isinstance(x[n],(int,float)) and not isinstance(x[n],bool): return int(x[n])
            for v in x.values():
                z=find(v,names)
                if z is not None:return z
        elif isinstance(x,list):
            for v in x:
                z=find(v,names)
                if z is not None:return z
        return None
    chain=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
    credit=find(chain,['credit_wei']); bal=find(inv,['balance','balance_credits','credits'])
    net=find(chain,['network_fee_credits'])
    money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':credit*net if credit is not None and net is not None else None,'pending_outgoing_wei':0}
    for n,v in money.items():
        if v is None: errors.append('money.'+n+' unavailable')
    fees={'seller_bps':find([chain,raw.get('prices')],['market_fee_bps','seller_bps']),'seller_fixed':net,'buyer_bps':find(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
    for n,v in fees.items():
        if v is None or v<0: errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); items=c.get('skus',c.get('items')) if isinstance(c,dict) else c
    if isinstance(items,dict): items=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in items.items()]
    catalog={}
    if isinstance(items,list):
        for x in items:
            if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    else: errors.append('catalog invalid')
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): errors.append('units invalid'); units=[]
    units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
    d=raw.get('demand'); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
    if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
    storage=find(raw,['storage_due_credits','storage_due','unpaid_storage','accrued_storage_credits']); forum=find(raw,['forum_due_credits','forum_due','unpaid_forum','accrued_forum_credits'])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':find(raw,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds','hold_seconds','goods_ttl_seconds'])}
    for n,v in rules.items():
        if v is None or (n=='storage_per_day_bps' and v<0) or (n=='goods_hold_seconds' and v<1): errors.append('rules.'+n+' unavailable')
    nxt=find(rest,['next_supply_at','next_open_at','opens_at'])
    if nxt is None: errors.append('next_supply_at unavailable')
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':{'capital_credits':find(inv,['start','initial_capital']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':errors[:]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
