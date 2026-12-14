import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for n,p,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+p,headers=h,timeout=20); r.raise_for_status(); raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
    def vals(x,names):
        out=[]
        if isinstance(x,dict):
            for key,v in x.items():
                if key in names and isinstance(v,(int,float)) and not isinstance(v,bool): out.append(int(v))
                out += vals(v,names)
        elif isinstance(x,list):
            for v in x: out += vals(v,names)
        return out
    def one(names, sources):
        for x in sources:
            z=vals(x,names)
            if z:return z[0]
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
    cw=one({'credit_wei'},[ch]); bal=one({'balance','balance_credits','credits'},[inv]); gas=one({'network_fee_credits'},[ch])
    money={'credit_wei':cw,'balance_wei':cw*bal if cw is not None and bal is not None else None,'gas_reserve_wei':cw*gas if cw is not None and gas is not None else None,'pending_outgoing_wei':0}
    for n,v in money.items():
        if v is None: errors.append('money.'+n+' unavailable')
    fees={'seller_bps':one({'market_fee_bps'},[ch]),'seller_fixed':gas,'buyer_bps':one({'buyer_fee_bps','buyer_bps'},[pr,rs,ch]),'buyer_fixed':one({'buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'},[pr,rs,ch])}
    for n,v in fees.items():
        if v is None or v<0: errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog',{}); arr=c.get('skus',c) if isinstance(c,dict) else c
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    catalog={}
    if isinstance(arr,list):
        for x in arr:
            if isinstance(x,dict) and x.get('sku') is not None:
                catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    else: errors.append('catalog invalid')
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): errors.append('units invalid'); units=[]
    norm=[]
    for x in units:
        if not isinstance(x,dict): continue
        y=dict(x); y['id']=x.get('id',x.get('unit')); y['available']=x.get('available',True)
        norm.append(y)
    d=raw.get('demand',{}); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
    if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
    storage=one({'storage_due_credits','storage_due'},[inv,pr,rs]); forum=one({'forum_due_credits','forum_due'},[fo,inv,rs])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':one({'storage_per_day_bps','storage_bps'},[rs,pr,inv]),'goods_hold_seconds':one({'goods_hold_seconds','hold_seconds'},[rs,pr,inv])}
    if rules['storage_per_day_bps'] is None or rules['storage_per_day_bps']<0: errors.append('rules.storage_per_day_bps unavailable')
    if rules['goods_hold_seconds'] is None or rules['goods_hold_seconds']<1: errors.append('rules.goods_hold_seconds unavailable')
    nxt=one({'next_supply_at','next_open_at','opens_at'},[rs])
    if nxt is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':norm,'demand_signals':signals,'sales':[],'launch':{'capital_credits':one({'start'},[inv]),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')},'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(norm)}
