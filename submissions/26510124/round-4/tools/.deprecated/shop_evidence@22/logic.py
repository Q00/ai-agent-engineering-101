import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]
    for n,p,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
    def get(x,keys):
        if isinstance(x,dict):
            for key in keys:
                v=x.get(key)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
            for v in x.values():
                q=get(v,keys)
                if q is not None:return q
        elif isinstance(x,list):
            for v in x:
                q=get(v,keys)
                if q is not None:return q
        return None
    def d(x): return x if isinstance(x,dict) else {}
    ch=d(raw.get('chain')); inv=d(raw.get('inventory')); rs=d(raw.get('restock')); prices=raw.get('prices'); forum=raw.get('forum')
    credit=get(ch,['credit_wei']); bal=get(inv,['balance','balance_credits','credits'])
    if credit is None: errors.append('money.credit_wei unavailable')
    if bal is None: errors.append('money.balance_credits unavailable')
    money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':credit*get(ch,['network_fee_credits']) if credit is not None and get(ch,['network_fee_credits']) is not None else None,'pending_outgoing_wei':0}
    for key in ('balance_wei','gas_reserve_wei'):
        if money[key] is None: errors.append('money.'+key+' unavailable')
    seller=get(ch,['market_fee_bps']); fixed=get(ch,['network_fee_credits']); buyer_bps=get(prices,['buyer_bps','buyer_fee_bps','buyer_market_fee_bps']); buyer_fixed=get(prices,['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])
    fees={'seller_bps':seller,'seller_fixed':fixed,'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed}
    for key,v in fees.items():
        if v is None or v<0: errors.append('fees.'+key+' unavailable')
    c=raw.get('catalog'); arr=c.get('skus',c.get('items',c)) if isinstance(c,dict) else c
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    catalog={}
    if not isinstance(arr,list): errors.append('catalog invalid'); arr=[]
    for x in arr:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
    units=inv.get('units')
    if not isinstance(units,list): errors.append('units invalid'); units=[]
    units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
    dem=raw.get('demand'); signals=dem.get('signals',dem.get('demand_signals',dem.get('events',[]))) if isinstance(dem,dict) else []
    if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
    storage=get(inv,['storage_due_credits','storage_due']); forum_due=get(forum,['forum_due_credits','forum_due'])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum_due is None: forum_due=get(inv,['forum_due_credits','forum_due'])
    if forum_due is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':get(rs,['storage_per_day_bps','storage_bps']),'goods_hold_seconds':get(rs,['goods_hold_seconds','hold_seconds'])}
    for key,v in rules.items():
        if v is None or (key=='goods_hold_seconds' and v<1) or (key=='storage_per_day_bps' and v<0): errors.append('rules.'+key+' unavailable')
    op=get(rs,['opens_at']); close=get(rs,['closes_at']); nxt=op if op is not None and (rs.get('open') is True or op>now) else None
    if nxt is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    launch={'capital_credits':get(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
    e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True); Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False)); Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
