import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    def get(path,auth=False):
        h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
        r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
    for key,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('prices','/api/supply-prices',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try: raw[key]=get(path,auth)
        except Exception as e: raw[key]={'error':str(e)}; errors.append(key+':'+str(e))
    def find(o,names):
        if isinstance(o,dict):
            for n in names:
                v=o.get(n)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
            for v in o.values():
                z=find(v,names)
                if z is not None:return z
        elif isinstance(o,list):
            for v in o:
                z=find(v,names)
                if z is not None:return z
        return None
    def pick(names,objs):
        for o in objs:
            z=find(o,names)
            if z is not None:return z
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
    cw=find(ch,['credit_wei']); bal=find(inv,['balance','balance_credits','credits']); nf=find(ch,['network_fee_credits'])
    if cw is None: errors.append('money.credit_wei unavailable')
    if bal is None: errors.append('money.balance_credits unavailable')
    money={'credit_wei':cw,'balance_wei':bal*cw if cw is not None and bal is not None else None,'gas_reserve_wei':nf*cw if cw is not None and nf is not None else None,'pending_outgoing_wei':0}
    if money['gas_reserve_wei'] is None: errors.append('money.gas_reserve_wei unavailable')
    fees={'seller_bps':find(ch,['market_fee_bps']),'seller_fixed':nf,'buyer_bps':pick(['buyer_fee_bps','buyer_bps'],[ch,pr,rs]),'buyer_fixed':pick(['buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'],[ch,pr,rs])}
    for n,v in fees.items():
        if v is None or v<0: errors.append('fees.'+n+' unavailable')
    cat=raw.get('catalog',{}); arr=cat.get('skus',cat) if isinstance(cat,dict) else cat
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    catalog={}
    if isinstance(arr,list):
        for x in arr:
            if isinstance(x,dict) and x.get('sku'): catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    else: errors.append('catalog invalid')
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): units=[]; errors.append('units invalid')
    dm=raw.get('demand',{}); sig=dm.get('signals',dm.get('demand_signals',dm.get('events',[]))) if isinstance(dm,dict) else []
    if not isinstance(sig,list): sig=[]; errors.append('demand invalid')
    storage=pick(['storage_due_credits','storage_due'],[inv,rs,pr]); forum=pick(['forum_due_credits','forum_due'],[inv,rs,fo])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':pick(['storage_per_day_bps','storage_bps'],[rs,pr,inv]),'goods_hold_seconds':pick(['goods_hold_seconds','hold_seconds'],[rs,pr,inv])}
    if rules['storage_per_day_bps'] is None or rules['storage_per_day_bps']<0: errors.append('rules.storage_per_day_bps unavailable')
    if rules['goods_hold_seconds'] is None or rules['goods_hold_seconds']<1: errors.append('rules.goods_hold_seconds unavailable')
    nxt=pick(['next_supply_at','next_open_at'],[rs,pr])
    if nxt is None:
        op=find(rs,['opens_at'])
        if op is not None and op>=now:nxt=op
    if nxt is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    launch={'capital_credits':find(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
    out={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'bytes':Path('state/shop/evidence.json').stat().st_size}
