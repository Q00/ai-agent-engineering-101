import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    def get(path,auth=False):
        h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
        r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
    for key,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try: raw[key]=get(path,auth)
        except Exception as e: raw[key]={'error':str(e)}; errors.append(key+':'+str(e))
    def num(o,keys):
        if isinstance(o,dict):
            for x in keys:
                v=o.get(x)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{})
    cw=num(ch,['credit_wei'])
    bal=num(inv,['balance','balance_credits','credits'])
    if cw is None: errors.append('money.credit_wei unavailable')
    if bal is None: errors.append('money.balance_credits unavailable')
    money={'credit_wei':cw,'balance_wei':bal*cw if bal is not None and cw is not None else None,'gas_reserve_wei':None,'pending_outgoing_wei':0}
    nf=num(ch,['network_fee_credits'])
    if cw is not None and nf is not None: money['gas_reserve_wei']=nf*cw
    else: errors.append('money.gas_reserve_wei unavailable')
    fees={'seller_bps':num(ch,['market_fee_bps']), 'seller_fixed':nf, 'buyer_bps':num(ch,['buyer_fee_bps','buyer_bps']), 'buyer_fixed':num(ch,['buyer_fee_credits','buyer_fixed'])}
    for x,v in fees.items():
        if v is None or v<0: errors.append('fees.'+x+' unavailable')
    cat=raw.get('catalog',{}); arr=cat.get('skus',cat) if isinstance(cat,dict) else cat
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    catalog={}
    if isinstance(arr,list):
        for x in arr:
            if isinstance(x,dict) and x.get('sku'):
                catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    else: errors.append('catalog invalid')
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): units=[]; errors.append('units invalid')
    dm=raw.get('demand',{}); sig=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else []
    if not isinstance(sig,list): sig=[]; errors.append('demand invalid')
    def field(keys): return num(rs,keys) if isinstance(rs,dict) else None
    storage=field(['storage_due_credits','storage_due']); forum=field(['forum_due_credits','forum_due'])
    if storage is None: storage=num(inv,['storage_due_credits'])
    if forum is None: forum=num(raw.get('forum',{}),['due_credits','forum_due_credits'])
    rules={'storage_per_day_bps':field(['storage_per_day_bps','storage_bps']), 'goods_hold_seconds':field(['goods_hold_seconds','hold_seconds'])}
    for q,v in rules.items():
        if v is None or v < (1 if q=='goods_hold_seconds' else 0): errors.append('rules.'+q+' unavailable')
    opened=field(['opens_at']); closed=field(['closes_at']); nxt=opened if opened is not None and opened>=now else (now if rs.get('open') is True else None)
    for q,v in [('storage_due_credits',storage),('forum_due_credits',forum),('next_supply_at',nxt)]:
        if v is None or v<0: errors.append(q+' unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    launch={'capital_credits':num(inv,['start']), 'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'), 'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
    out={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'bytes':Path('state/shop/evidence.json').stat().st_size}
