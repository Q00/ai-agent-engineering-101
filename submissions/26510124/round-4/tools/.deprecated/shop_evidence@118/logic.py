import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def integer(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def expand(x):
    if isinstance(x,dict):
        z=[x]
        for k in ('data','result','payload','response','restock','surge','inventory','wallet','fees'):
            if k in x:z+=expand(x[k])
        return z
    if isinstance(x,list):
        z=[]
        for v in x:z+=expand(v)
        return z
    return []
def find(items,keys,positive=False):
    for x in items:
        for o in expand(x):
            for k in keys:
                v=integer(o.get(k),positive)
                if v is not None:return v
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    for n,p,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain'); inv=raw.get('inventory'); rs=raw.get('restock'); forum=raw.get('forum')
    cw=find([ch],['credit_wei'],True); bal=find([inv],['balance'])
    money={'credit_wei':cw,'balance_wei':bal*cw if bal is not None and cw is not None else None,'gas_reserve_wei':find([inv,rs],['gas_reserve_wei','reserved_gas_wei','gas_reserve']),'pending_outgoing_wei':find([inv,rs],['pending_outgoing_wei','pending_wei','outgoing_wei'])}
    fees={'seller_bps':find([ch],['market_fee_bps','seller_bps']),'seller_fixed':find([ch],['network_fee_credits','seller_fixed']),'buyer_bps':find([ch,inv,rs],['buyer_bps','buyer_fee_bps']),'buyer_fixed':find([ch,inv,rs],['buyer_fixed','buyer_fee_credits'])}
    for g,label in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None: errors.append(label+'.'+k+' unavailable')
    cands=expand(raw.get('catalog')); catalog={}
    for x in cands:
        if x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    invobjs=expand(inv); units=[]
    for o in invobjs:
        if o.get('unit') is not None:
            cert=o.get('cert') if isinstance(o.get('cert'),dict) else {}
            units.append({'id':o['unit'],'sku':o.get('sku'),'kind':o.get('kind'),'grade':o.get('grade'),'grade_observed_at':now,'cost':integer(o.get('cost')),'storage_cost':integer(o.get('storage_cost')),'available':o.get('available') if isinstance(o.get('available'),bool) else True,'supplied_at':o.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':o.get('expires_at')})
    if not units and not any(isinstance(o,dict) and 'units' in o for o in invobjs): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':find([inv,rs],['storage_per_day_bps','storage_bps','storage_rate_bps','per_day_bps']),'goods_hold_seconds':find([inv,rs],['goods_hold_seconds','hold_seconds','goods_hold','hold_time_seconds'],True)}
    due={'storage_due_credits':find([inv,rs,forum],['storage_due_credits','storage_due','unpaid_storage_credits','storage_charges_due','storage_accrued_credits']),'forum_due_credits':find([inv,rs,forum],['forum_due_credits','forum_due','unpaid_forum_credits','forum_charges_due'])}
    launch={'capital_credits':find([inv,rs],['capital_credits','initial_capital','starting_capital']),'acquired_units':find([inv,rs],['acquired_units','total_acquired_units','units_acquired']),'spent_credits':find([inv,rs],['spent_credits','total_spent_credits','credits_spent'])}
    for k,v in dict(rules,**due,**launch).items():
        if v is None: errors.append(k+' unavailable')
    nxt=None
    for o in expand(rs):
        for k in ('next_supply_at','opens_at','next_open_at','closes_at'):
            v=o.get(k)
            if isinstance(v,int) and not isinstance(v,bool) and v>now and (nxt is None or v<nxt): nxt=v
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    dm=raw.get('demand'); signals=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}