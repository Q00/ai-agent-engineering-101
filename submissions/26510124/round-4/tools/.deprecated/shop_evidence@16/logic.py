import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    def get(path,auth=False):
        h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
        r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try: raw[name]=get(path,auth)
        except Exception as e: raw[name]={'error':str(e)}; errors.append(name+':'+str(e))
    def num(obj,names):
        if isinstance(obj,dict):
            for n in names:
                v=obj.get(n)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
            for v in obj.values():
                z=num(v,names)
                if z is not None:return z
        elif isinstance(obj,list):
            for v in obj:
                z=num(v,names)
                if z is not None:return z
        return None
    def pick(names,objs):
        for obj in objs:
            z=num(obj,names)
            if z is not None:return z
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
    credit=num(ch,['credit_wei']); balance=num(inv,['balance','balance_credits','credits']); gas=num(ch,['network_fee_credits'])
    money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*gas if credit is not None and gas is not None else None,'pending_outgoing_wei':0}
    for key,val in [('credit_wei',credit),('balance',balance),('gas_reserve_wei',money['gas_reserve_wei'])]:
        if val is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':num(ch,['market_fee_bps']),'seller_fixed':gas,'buyer_bps':pick(['buyer_fee_bps','buyer_bps'],[pr,rs,ch]),'buyer_fixed':pick(['buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'],[pr,rs,ch])}
    for key,val in fees.items():
        if val is None or val<0: errors.append('fees.'+key+' unavailable')
    c=raw.get('catalog',{}); arr=c.get('skus',c) if isinstance(c,dict) else c; catalog={}
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    if isinstance(arr,list):
        for x in arr:
            if isinstance(x,dict) and x.get('sku'):
                catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    else: errors.append('catalog invalid')
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): units=[]; errors.append('units invalid')
    demand=raw.get('demand',{}); signals=demand.get('signals',demand.get('demand_signals',demand.get('events',[]))) if isinstance(demand,dict) else []
    if not isinstance(signals,list): signals=[]; errors.append('demand invalid')
    storage=pick(['storage_due_credits','storage_due'],[inv,pr,rs]); forum_due=pick(['forum_due_credits','forum_due','due_credits'],[fo,inv,rs])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum_due is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':pick(['storage_per_day_bps','storage_bps'],[rs,pr,inv]),'goods_hold_seconds':pick(['goods_hold_seconds','hold_seconds'],[rs,pr,inv])}
    if rules['storage_per_day_bps'] is None or rules['storage_per_day_bps']<0: errors.append('rules.storage_per_day_bps unavailable')
    if rules['goods_hold_seconds'] is None or rules['goods_hold_seconds']<1: errors.append('rules.goods_hold_seconds unavailable')
    nxt=num(rs,['next_supply_at','next_open_at','opens_at'])
    if nxt is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    launch={'capital_credits':num(inv,['start']),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')}
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum_due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':launch,'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'bytes':Path('state/shop/evidence.json').stat().st_size}
