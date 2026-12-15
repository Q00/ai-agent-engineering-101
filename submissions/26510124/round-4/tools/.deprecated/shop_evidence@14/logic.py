import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    def req(path,auth=False):
        h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
        r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try: raw[name]=req(path,auth)
        except Exception as e: raw[name]={'error':str(e)}; errors.append(name+':'+str(e))
    def number(obj,names):
        if isinstance(obj,dict):
            for n in names:
                v=obj.get(n)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
            for v in obj.values():
                z=number(v,names)
                if z is not None:return z
        elif isinstance(obj,list):
            for v in obj:
                z=number(v,names)
                if z is not None:return z
        return None
    def first(names,objects):
        for obj in objects:
            z=number(obj,names)
            if z is not None:return z
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{}); prices=raw.get('prices',{}); forum=raw.get('forum',{})
    credit=number(ch,['credit_wei']); balance=number(inv,['balance','balance_credits','credits']); network_fee=number(ch,['network_fee_credits'])
    money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*network_fee if credit is not None and network_fee is not None else None,'pending_outgoing_wei':0}
    if credit is None: errors.append('money.credit_wei unavailable')
    if balance is None: errors.append('money.balance_credits unavailable')
    if money['gas_reserve_wei'] is None: errors.append('money.gas_reserve_wei unavailable')
    fees={'seller_bps':number(ch,['market_fee_bps']),'seller_fixed':network_fee,'buyer_bps':first(['buyer_fee_bps','buyer_bps'],[prices,rest,ch]),'buyer_fixed':first(['buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'],[prices,rest,ch])}
    for key,value in fees.items():
        if value is None or value<0: errors.append('fees.'+key+' unavailable')
    catalog_raw=raw.get('catalog',{}); items=catalog_raw.get('skus',catalog_raw) if isinstance(catalog_raw,dict) else catalog_raw; catalog={}
    if isinstance(items,dict):
        items=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in items.items()]
    if isinstance(items,list):
        for item in items:
            if isinstance(item,dict) and item.get('sku'):
                catalog[str(item['sku'])]={key:item[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in item}
    else: errors.append('catalog invalid')
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): units=[]; errors.append('units invalid')
    demand=raw.get('demand',{}); signals=demand.get('signals',demand.get('demand_signals',demand.get('events',[]))) if isinstance(demand,dict) else []
    if not isinstance(signals,list): signals=[]; errors.append('demand invalid')
    storage=first(['storage_due_credits','storage_due'],[inv,prices,rest]); forum_due=first(['forum_due_credits','forum_due','due_credits'],[forum,inv,rest])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum_due is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':first(['storage_per_day_bps','storage_bps'],[prices,rest,inv]),'goods_hold_seconds':first(['goods_hold_seconds','hold_seconds'],[prices,rest,inv])}
    if rules['storage_per_day_bps'] is None or rules['storage_per_day_bps']<0: errors.append('rules.storage_per_day_bps unavailable')
    if rules['goods_hold_seconds'] is None or rules['goods_hold_seconds']<1: errors.append('rules.goods_hold_seconds unavailable')
    opened=number(rest,['opens_at']); closed=number(rest,['closes_at']); is_open=rest.get('open') if isinstance(rest,dict) else None
    next_supply=opened if opened is not None and opened>=now else (now if is_open is True else None)
    if next_supply is None and closed is not None and closed>=now: next_supply=closed
    if next_supply is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    launch={'capital_credits':number(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'bytes':Path('state/shop/evidence.json').stat().st_size}
