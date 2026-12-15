import json,time,httpx
from pathlib import Path

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as ex:
            raw[name]={'error':str(ex)}; errors.append(name+':'+str(ex))
    def number(x,keys):
        if isinstance(x,dict):
            for key in keys:
                v=x.get(key)
                if isinstance(v,bool): continue
                if isinstance(v,int): return v
                if isinstance(v,float) and v.is_integer(): return int(v)
                if isinstance(v,str):
                    try:return int(v.strip())
                    except ValueError: pass
            for v in x.values():
                q=number(v,keys)
                if q is not None:return q
        elif isinstance(x,list):
            for v in x:
                q=number(v,keys)
                if q is not None:return q
        return None
    def obj(x): return x if isinstance(x,dict) else {}
    chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rest=obj(raw.get('restock'))
    sources=[chain,inv,rest,raw.get('prices'),raw.get('forum'),raw.get('demand'),raw.get('catalog')]
    credit=number(chain,['credit_wei'])
    balance=number(inv,['balance','balance_credits','credits'])
    network=number(chain,['network_fee_credits'])
    money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*network if credit is not None and network is not None else None,'pending_outgoing_wei':0}
    for key,value in money.items():
        if value is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':number(sources,['seller_bps','market_fee_bps']),'seller_fixed':network,'buyer_bps':number(sources,['buyer_bps','buyer_fee_bps','buyer_market_fee_bps']),'buyer_fixed':number(sources,['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])}
    for key,value in fees.items():
        if value is None or value<0: errors.append('fees.'+key+' unavailable')
    catalog_raw=raw.get('catalog'); items=catalog_raw.get('skus',catalog_raw.get('items',catalog_raw)) if isinstance(catalog_raw,dict) else catalog_raw
    if isinstance(items,dict): items=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in items.items()]
    if not isinstance(items,list): items=[]; errors.append('catalog invalid')
    catalog={}
    for item in items:
        if isinstance(item,dict) and item.get('sku') is not None:
            catalog[str(item['sku'])]={z:item[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in item}
    units=inv.get('units')
    if not isinstance(units,list): units=[]; errors.append('units invalid')
    units=[dict(u,id=u.get('unit',u.get('id')),available=u.get('available',True)) for u in units if isinstance(u,dict)]
    demand=raw.get('demand'); signals=demand.get('signals',demand.get('demand_signals',demand.get('events',[]))) if isinstance(demand,dict) else []
    if not isinstance(signals,list): signals=[]; errors.append('demand invalid')
    storage=number(sources,['storage_due_credits','storage_due','unpaid_storage','storage_charges_due','storage_due_total','accrued_storage_credits'])
    forum=number(sources,['forum_due_credits','forum_due','unpaid_forum','forum_charges_due','forum_due_total','accrued_forum_credits'])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':number(sources,['storage_per_day_bps','storage_bps','storage_rate_bps']),'goods_hold_seconds':number(sources,['goods_hold_seconds','hold_seconds','goods_ttl_seconds'])}
    for key,value in rules.items():
        if value is None or (key=='storage_per_day_bps' and value<0) or (key=='goods_hold_seconds' and value<1): errors.append('rules.'+key+' unavailable')
    next_supply=number(rest,['next_supply_at','next_open_at'])
    if next_supply is None:
        opening=number(rest,['opens_at'])
        if opening is not None and opening>now: next_supply=opening
    if next_supply is None: errors.append('next_supply_at unavailable')
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':{'capital_credits':number(inv,['start','initial_capital']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
