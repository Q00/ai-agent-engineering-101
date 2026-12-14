import json,time,httpx
from pathlib import Path

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('prices','/api/supply-prices',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    def num(obj,names):
        if isinstance(obj,dict):
            for n in names:
                v=obj.get(n)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
        return None
    def arr(obj,names):
        if isinstance(obj,list): return obj
        if isinstance(obj,dict):
            for n in names:
                if isinstance(obj.get(n),list): return obj[n]
        return None
    def future(obj,names):
        vals=[]
        if isinstance(obj,dict):
            for n in names:
                v=obj.get(n)
                if isinstance(v,(int,float)) and int(v)>now: vals.append(int(v))
        return min(vals) if vals else None
    def balance():
        try:
            z=json.loads(Path('state/shop/balance.json').read_text())
            v=z.get('balance_wei')
            return v if isinstance(v,int) and v>=0 else None
        except Exception:return None
    ch=raw.get('chain',{}); inv=raw.get('inventory',{}); rest=raw.get('restock',{})
    credit=num(ch,['credit_wei']); bw=balance()
    if credit is None: errors.append('money.credit_wei unavailable')
    if bw is None: errors.append('money.balance_wei unavailable; run shop_bank_balance')
    seller_bps=num(ch,['market_fee_bps','seller_bps']); seller_fixed=num(ch,['network_fee_credits','seller_fixed'])
    fees={'seller_bps':seller_bps,'seller_fixed':seller_fixed,'buyer_bps':None,'buyer_fixed':None}
    for n,v in fees.items():
        if v is None or v<0: errors.append('fees.'+n+' unavailable')
    cats=arr(raw.get('catalog'),['skus','items','catalog'])
    if cats is None: cats=[]; errors.append('catalog invalid')
    catalog={}
    for x in cats:
        if isinstance(x,dict) and x.get('sku') is not None:
            y={'kind':x.get('kind')} if x.get('kind') is not None else {}
            for n in ('unit_cost_credits','expected_net_profit_credits','shelf_seconds'):
                if isinstance(x.get(n),(int,float)): y[n]=int(x[n])
            catalog[str(x['sku'])]=y
    units0=arr(inv,['units'])
    if units0 is None: units0=[]; errors.append('units invalid')
    units=[]
    for x in units0:
        if isinstance(x,dict) and x.get('unit') is not None and x.get('sku') is not None:
            units.append({'id':str(x['unit']),'sku':str(x['sku']),'kind':x.get('kind'),'grade':x.get('grade'),'cost':x.get('cost'),'storage_cost':None,'available':True,'supplied_at':None,'supply_grade':None,'expires_at':x.get('expires_at')})
    demand=raw.get('demand'); sig=arr(demand,['signals','demand_signals','events'])
    if sig is None: sig=[]; errors.append('demand invalid')
    storage=num(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=num(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
    if storage is None: errors.append('storage_due_credits unavailable')
    if forum is None: errors.append('forum_due_credits unavailable')
    rules=inv if isinstance(inv,dict) else {}
    sp=num(rules,['storage_per_day_bps','storage_bps']); hold=num(rules,['goods_hold_seconds','hold_seconds'])
    if sp is None: errors.append('rules.storage_per_day_bps unavailable')
    if hold is None or hold<1: errors.append('rules.goods_hold_seconds unavailable')
    nxt=future(rest,['opens_at','next_supply_at','next_open_at'])
    if nxt is None: errors.append('next_supply_at unavailable or not future')
    ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':bw,'gas_reserve_wei':None,'pending_outgoing_wei':None},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':units,'demand_signals':sig,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]}}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
