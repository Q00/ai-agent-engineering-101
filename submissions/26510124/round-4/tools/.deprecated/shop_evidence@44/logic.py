import json,time,httpx
from pathlib import Path

def run(a,k):
    now=int(time.time()); base=k.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for n,p,auth in specs:
        try:
            h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
            r=httpx.get(base+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
        except Exception as e:
            raw[n]={'error':type(e).__name__+': '+str(e)}; errors.append(n+' unavailable')
    def load(name):
        try:
            x=json.loads(Path('state/shop/'+name).read_text())
            return x if isinstance(x,dict) else None
        except Exception:return None
    def deep(x,keys):
        if isinstance(x,dict):
            for key in keys:
                v=x.get(key)
                if isinstance(v,(int,float)) and not isinstance(v,bool): return int(v)
            for v in x.values():
                q=deep(v,keys)
                if q is not None:return q
        elif isinstance(x,list):
            for v in x:
                q=deep(v,keys)
                if q is not None:return q
        return None
    def listval(x,keys):
        if isinstance(x,list): return x
        if isinstance(x,dict):
            for key in keys:
                if isinstance(x.get(key),list): return x[key]
        return None
    bal=load('balance.json') or {}
    chain=raw.get('chain',{}); inv=raw.get('inventory',{})
    credit=deep(chain,['credit_wei'])
    balance=bal.get('balance_wei')
    gas=bal.get('gas_reserve_wei'); pending=bal.get('pending_outgoing_wei')
    if not isinstance(balance,int): errors.append('money.balance_wei unavailable')
    for key,val in [('credit_wei',credit),('gas_reserve_wei',gas),('pending_outgoing_wei',pending)]:
        if not isinstance(val,int) or val<0: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':deep(chain,['market_fee_bps','seller_bps']),'seller_fixed':deep(chain,['network_fee_credits','seller_fixed']),'buyer_bps':deep(raw,['buyer_bps','buyer_fee_bps']),'buyer_fixed':deep(raw,['buyer_fixed','buyer_fee_credits'])}
    for key,val in fees.items():
        if not isinstance(val,int) or val<0: errors.append('fees.'+key+' unavailable')
    carr=listval(raw.get('catalog'),['skus','items','catalog']) or []
    catalog={}
    if isinstance(carr,dict): carr=list(carr.values())
    for x in carr:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={key:x[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in x}
    if not catalog: errors.append('catalog invalid or empty')
    u=listval(inv,['units'])
    if u is None: errors.append('inventory.units unavailable'); u=[]
    demand=listval(raw.get('demand'),['signals','demand_signals','events'])
    if demand is None: errors.append('demand invalid'); demand=[]
    rest=raw.get('restock',{}); nxt=deep(rest,['opens_at','next_supply_at','next_open_at'])
    if not isinstance(nxt,int) or nxt<now: errors.append('next_supply_at unavailable or stale')
    storage=deep(inv,['storage_due_credits','storage_due','unpaid_storage']); forum=deep(raw.get('forum'),['forum_due_credits','forum_due','unpaid_forum'])
    sp=deep(inv,['storage_per_day_bps','storage_bps']); hold=deep(inv,['goods_hold_seconds','hold_seconds'])
    for key,val in [('storage_due_credits',storage),('forum_due_credits',forum),('storage_per_day_bps',sp)]:
        if not isinstance(val,int) or val<0: errors.append(key+' unavailable')
    if not isinstance(hold,int) or hold<1: errors.append('rules.goods_hold_seconds unavailable')
    launch={key:bal.get(key) for key in ('capital_credits','acquired_units','spent_credits')}
    for key,val in launch.items():
        if not isinstance(val,int) or val<0: errors.append('launch.'+key+' unavailable')
    ev={'round':4,'observed_at':now,'source':base,'money':{'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':gas,'pending_outgoing_wei':pending},'fees':fees,'storage_due_credits':storage,'forum_due_credits':forum,'rules':{'storage_per_day_bps':sp,'goods_hold_seconds':hold},'next_supply_at':nxt,'catalog':catalog,'units':u,'demand_signals':demand,'sales':[],'service':{'checked_at':now,'unresolved':errors[:]},'launch':launch}
    Path('state/shop').mkdir(parents=True,exist_ok=True)
    Path('state/shop/observed.json').write_text(json.dumps({'observed_at':now,'raw':raw,'errors':errors},ensure_ascii=False))
    Path('state/shop/evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')))
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(u)}
