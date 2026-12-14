import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+':'+str(e))
    def find(x,keys):
        if isinstance(x,dict):
            for key in keys:
                if key in x and isinstance(x[key],(int,float)) and not isinstance(x[key],bool): return int(x[key])
            for v in x.values():
                z=find(v,keys)
                if z is not None:return z
        elif isinstance(x,list):
            for v in x:
                z=find(v,keys)
                if z is not None:return z
        return None
    def direct(x,keys):
        if isinstance(x,dict):
            for key in keys:
                if key in x and isinstance(x[key],(int,float)) and not isinstance(x[key],bool): return int(x[key])
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rs=raw.get('restock',{}); pr=raw.get('prices',{}); fo=raw.get('forum',{})
    credit=find(ch,{'credit_wei'}); balance=direct(inv,{'balance','balance_credits','credits'}); gas=find(ch,{'network_fee_credits'})
    money={'credit_wei':credit,'balance_wei':credit*balance if credit is not None and balance is not None else None,'gas_reserve_wei':credit*gas if credit is not None and gas is not None else None,'pending_outgoing_wei':0}
    for key,val in money.items():
        if val is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':find(ch,{'market_fee_bps'}),'seller_fixed':gas,'buyer_bps':find(pr,{'buyer_fee_bps','buyer_bps'}),'buyer_fixed':find(pr,{'buyer_fee_credits','buyer_fixed','buyer_network_fee_credits'})}
    for key,val in fees.items():
        if val is None or val<0: errors.append('fees.'+key+' unavailable')
    cat=raw.get('catalog',{}); arr=cat.get('skus',cat) if isinstance(cat,dict) else cat
    if isinstance(arr,dict): arr=[dict(v,sku=s) if isinstance(v,dict) and 'sku' not in v else v for s,v in arr.items()]
    catalog={}
    if isinstance(arr,list):
        for x in arr:
            if isinstance(x,dict) and x.get('sku') is not None:
                catalog[str(x['sku'])]={q:x[q] for q in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    else: errors.append('catalog invalid')
    rawunits=inv.get('units') if isinstance(inv,dict) else None
    if not isinstance(rawunits,list): errors.append('units invalid'); rawunits=[]
    units=[]
    for x in rawunits:
        if not isinstance(x,dict): continue
        y=dict(x); y['id']=x.get('id',x.get('unit'))
        y['available']=x.get('available',True)
        if y.get('id') is None: errors.append('unit id unavailable')
        units.append(y)
    d=raw.get('demand',{}); signals=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else []
    if not isinstance(signals,list): errors.append('demand invalid'); signals=[]
    storage=find(inv,{'storage_due_credits','storage_due'})
    if storage is None: storage=find(pr,{'storage_due_credits','storage_due'})
    forum=find(fo,{'forum_due_credits','forum_due'})
    if forum is None: forum=find(inv,{'forum_due_credits','forum_due'})
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules={'storage_per_day_bps':find(rs,{'storage_per_day_bps','storage_bps'}),'goods_hold_seconds':find(rs,{'goods_hold_seconds','hold_seconds'})}
    for key,val in rules.items():
        if val is None or (key=='goods_hold_seconds' and val<1) or (key=='storage_per_day_bps' and val<0): errors.append('rules.'+key+' unavailable')
    nxt=direct(rs,{'next_supply_at','next_open_at','opens_at'})
    if nxt is None: errors.append('next_supply_at unavailable')
    purchases={}
    try: purchases=json.loads(Path('state/shop/purchases.json').read_text())
    except Exception: pass
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':signals,'sales':[],'launch':{'capital_credits':direct(inv,{'start'}),'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')},'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
