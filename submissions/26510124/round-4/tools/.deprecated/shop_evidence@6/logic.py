import json,time,httpx
from pathlib import Path

def run(a,k):
    base=k.market; now=int(time.time()); raw={}; errors=[]
    def get(path,auth=False):
        h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
        r=httpx.get(base+path,headers=h,timeout=20); r.raise_for_status(); return r.json()
    for n,p,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try: raw[n]=get(p,auth)
        except Exception as e: raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
    def num(*pairs):
        for obj,key in pairs:
            if isinstance(obj,dict) and isinstance(obj.get(key),(int,float)) and not isinstance(obj.get(key),bool): return int(obj[key])
        return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rst=raw.get('restock',{}); prices=raw.get('prices',{}); forum=raw.get('forum',{})
    credit=num((ch,'credit_wei')); bal=num((inv,'balance'))
    money={'credit_wei':credit,'balance_wei':credit*bal if credit is not None and bal is not None else None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    if money['balance_wei'] is None: errors.append('balance conversion unavailable')
    gas=num((ch,'network_fee_credits'),(ch,'gas_reserve_credits'))
    money['gas_reserve_wei']=gas*credit if gas is not None and credit is not None else None
    if money['gas_reserve_wei'] is None: errors.append('gas reserve unavailable')
    fees={'seller_bps':num((ch,'market_fee_bps'),(ch,'seller_bps'),(prices,'market_fee_bps')),'seller_fixed':num((ch,'network_fee_credits'),(ch,'seller_fixed'),(prices,'seller_fixed')),'buyer_bps':num((ch,'buyer_fee_bps'),(ch,'buyer_bps'),(ch,'buyer_fee_basis_points'),(prices,'buyer_bps')),'buyer_fixed':num((ch,'buyer_fee_credits'),(ch,'buyer_fixed'),(prices,'buyer_fixed'))}
    for key,x in fees.items():
        if x is None or x<0: errors.append('fees.'+key+' unavailable')
    def local(fn):
        try:
            x=json.loads(Path('state/shop/'+fn).read_text()); return x if isinstance(x,dict) else {}
        except Exception:return {}
    purchases=local('purchases.json'); refunds=local('refunds.json')
    pending=sum(1 for x in list(purchases.values())+list(refunds.values()) if isinstance(x,dict) and x.get('status') in ('paying','uncertain_payment'))
    money['pending_outgoing_wei']=pending*credit if credit is not None else None
    cat=raw.get('catalog',{}); arr=cat.get('skus',cat) if isinstance(cat,dict) else cat; compact={}
    if isinstance(arr,list): it=((str(x.get('sku')),x) for x in arr if isinstance(x,dict) and x.get('sku'))
    elif isinstance(arr,dict): it=((str(s),x) for s,x in arr.items() if isinstance(x,dict))
    else: it=[]; errors.append('catalog invalid')
    for sku,x in list(it)[:96]: compact[sku]={q:x[q] for q in ('sku','kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if q in x}
    units=inv.get('units',[]) if isinstance(inv,dict) else []
    if not isinstance(units,list): units=[]; errors.append('units invalid')
    d=raw.get('demand',{}); sig=d.get('signals',d.get('demand_signals',d.get('events',[]))) if isinstance(d,dict) else d
    if not isinstance(sig,list): sig=[]; errors.append('demand invalid')
    rules={'storage_per_day_bps':num((rst,'storage_per_day_bps'),(rst,'storage_bps'),(prices,'storage_per_day_bps')),'goods_hold_seconds':num((rst,'goods_hold_seconds'),(rst,'hold_seconds'),(rst,'shelf_seconds'))}
    for key,x in rules.items():
        if x is None or x<1: errors.append('rules.'+key+' unavailable')
    storage=num((rst,'storage_due_credits'),(inv,'storage_due_credits'),(prices,'storage_due_credits'))
    forum_due=num((rst,'forum_due_credits'),(inv,'forum_due_credits'),(forum,'due_credits'))
    nxt=num((rst,'opens_at'),(rst,'next_supply_at'))
    for name,x in [('storage_due_credits',storage),('forum_due_credits',forum_due),('next_supply_at',nxt)]:
        if x is None or x<0: errors.append(name+' unavailable')
    out={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'rules':rules,'storage_due_credits':storage,'forum_due_credits':forum_due,'next_supply_at':nxt,'catalog':compact,'units':units,'demand_signals':sig,'sales':[],'launch':{'capital_credits':bal,'acquired_units':sum(1 for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed'),'spent_credits':sum(int(x.get('total',0)) for x in purchases.values() if isinstance(x,dict) and x.get('status')=='confirmed')},'service':{'checked_at':now,'unresolved':[]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(out,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'bytes':Path('state/shop/evidence.json').stat().st_size,'catalog_count':len(compact)}
