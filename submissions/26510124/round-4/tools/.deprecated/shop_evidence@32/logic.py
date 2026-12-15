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
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+': http/json failure')
    def direct(objs,keys):
        for o in objs:
            if isinstance(o,dict):
                for key in keys:
                    v=o.get(key)
                    if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
        return None
    chain=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
    credit=direct([chain],['credit_wei']); balance=direct([inv],['balance'])
    if credit is None: errors.append('money.credit_wei unavailable')
    if balance is None: errors.append('money.balance_credits unavailable')
    money={'credit_wei':credit,'balance_credits':balance,'balance_wei':None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    net=direct([chain],['network_fee_credits'])
    seller=direct([chain],['market_fee_bps'])
    buyer_bps=direct([raw.get('prices'),raw.get('forum'),raw.get('demand')],['buyer_bps','buyer_fee_bps'])
    buyer_fixed=direct([raw.get('prices'),raw.get('forum'),raw.get('demand')],['buyer_fixed','buyer_fee_credits','buyer_network_fee_credits'])
    fees={'seller_bps':seller,'seller_fixed':net,'buyer_bps':buyer_bps,'buyer_fixed':buyer_fixed}
    for n,v in fees.items():
        if v is None or v<0: errors.append('fees.'+n+' unavailable')
    c=raw.get('catalog'); items=c.get('skus',c.get('items')) if isinstance(c,dict) else c
    if isinstance(items,dict): items=[dict(v,sku=s) if isinstance(v,dict) else {'sku':s,'kind':v} for s,v in items.items()]
    catalog={}
    if not isinstance(items,list): errors.append('catalog invalid'); items=[]
    for x in items:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    units=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(units,list): errors.append('units invalid'); units=[]
    norm=[]
    for x in units:
        if isinstance(x,dict):
            y=dict(x); y['id']=x.get('unit',x.get('id')); y['available']=x.get('available',True); norm.append(y)
    d=raw.get('demand'); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
    if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
    storage=direct([raw.get('inventory'),raw.get('prices'),raw.get('forum')],['storage_due_credits','storage_due','unpaid_storage'])
    forum=direct([raw.get('forum'),raw.get('inventory')],['forum_due_credits','forum_due','unpaid_forum'])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    sp=direct([raw.get('restock'),raw.get('prices'),raw.get('inventory')],['storage_per_day_bps','storage_bps'])
    hold=direct([raw.get('restock'),raw.get('inventory')],['goods_hold_seconds','hold_seconds'])
    if sp is None or sp<0: errors.append('rules.storage_per_day_bps unavailable')
    if hold is None or hold<1: errors.append('rules.goods_hold_seconds unavailable')
    nxt=direct([rest],['next_supply_at','next_open_at','opens_at'])
    if nxt is None: errors.append('next_supply_at unavailable')
    elif nxt<=now: errors.append('next_supply_at is not fresh')
    ev={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':norm,'demand_signals':signals,'sales':[],'launch':{'capital_credits':direct([inv],['start']),'acquired_units':0,'spent_credits':0},'service':{'checked_at':now,'unresolved':errors[:]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(norm)}
