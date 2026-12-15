import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+':'+str(e))
    def find(x,names):
        if isinstance(x,dict):
            for n in names:
                if n in x and isinstance(x[n],(int,float)) and not isinstance(x[n],bool): return int(x[n])
            for v in x.values():
                q=find(v,names)
                if q is not None:return q
        elif isinstance(x,list):
            for v in x:
                q=find(v,names)
                if q is not None:return q
        return None
    def obj(x): return x if isinstance(x,dict) else {}
    ch=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rs=obj(raw.get('restock')); pr=raw.get('prices'); fo=raw.get('forum')
    credit=find(ch,['credit_wei']); bal=find(inv,['balance','balance_credits','credits'])
    gas=find(ch,['network_fee_credits'])
    money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':credit*gas if credit is not None and gas is not None else None,'pending_outgoing_wei':0}
    for n,v in money.items():
        if v is None: errors.append('money.'+n+' unavailable')
    fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':gas,'buyer_bps':find(pr,['buyer_fee_bps','buyer_bps']),'buyer_fixed':find(pr,['buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'])}
    for n,v in fees.items():
        if v is None or v<0: errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); arr=c.get('skus',c.get('items',c)) if isinstance(c,dict) else c
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    catalog={}
    if isinstance(arr,list):
        for x in arr:
            if isinstance(x,dict) and x.get('sku') is not None:
                catalog[str(x['sku'])]={z:x[z] for z in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if z in x}
    else: errors.append('catalog invalid')
    units=inv.get('units')
    if not isinstance(units,list): errors.append('units invalid'); units=[]
    units=[dict(x,id=x.get('unit',x.get('id')),available=x.get('available',True)) for x in units if isinstance(x,dict)]
    d=raw.get('demand'); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
    if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
    storage=find(inv,['storage_due_credits','storage_due']);
    if storage is None: storage=find(pr,['storage_due_credits','storage_due'])
    forum=find(fo,['forum_due_credits','forum_due'])
    if forum is None: forum=find(inv,['forum_due_credits','forum_due'])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':find(rs,['storage_per_day_bps','storage_bps']),'goods_hold_seconds':find(rs,['goods_hold_seconds','hold_seconds'])}
    for n,v in rules.items():
        if v is None or (n=='storage_per_day_bps' and v<0) or (n=='goods_hold_seconds' and v<1): errors.append('rules.'+n+' unavailable')
    op=find(rs,['opens_at']); cl=find(rs,['closes_at']); nxt=op if op is not None and (rs.get('open') is True or op>now) else None
    if nxt is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    launch={'capital_credits':find(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
    e={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
