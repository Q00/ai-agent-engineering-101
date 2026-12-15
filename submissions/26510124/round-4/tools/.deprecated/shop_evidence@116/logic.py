import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def allobjs(x):
    if isinstance(x,dict):
        z=[x]
        for v in x.values(): z+=allobjs(v)
        return z
    if isinstance(x,list):
        z=[]
        for v in x:z+=allobjs(v)
        return z
    return []
def find(ds,keys,positive=False):
    for d in ds:
        for o in allobjs(d):
            for k in keys:
                v=I(o.get(k),positive)
                if v is not None:return v
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
    calls=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in calls:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errs.append(name+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock')); forum=raw.get('forum')
    cw=I(ch.get('credit_wei'),True)
    balc=I(inv.get('balance'))
    money={'credit_wei':cw,'balance_wei':(balc*cw if balc is not None and cw is not None else None),'gas_reserve_wei':find([inv,rs],['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':find([inv,rs],['pending_outgoing_wei','pending_wei'])}
    fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':find([ch,inv,rs],['buyer_bps','buyer_fee_bps']),'buyer_fixed':find([ch,inv,rs],['buyer_fixed','buyer_fee_credits'])}
    for group,label in ((money,'money'),(fees,'fees')):
        for k,v in group.items():
            if v is None: errs.append(label+'.'+k+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else D(cat).get('items',D(cat).get('catalog',[])); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            c=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errs.append('inventory.units unavailable')
    rules={'storage_per_day_bps':find([inv,rs],['storage_per_day_bps','storage_bps','per_day_bps']),'goods_hold_seconds':find([inv,rs],['goods_hold_seconds','hold_seconds','goods_hold'],True)}
    due={'storage_due_credits':find([inv,rs,forum],['storage_due_credits','storage_due','unpaid_storage_credits','storage_charges_due']),'forum_due_credits':find([inv,rs,forum],['forum_due_credits','forum_due','unpaid_forum_credits','forum_charges_due'])}
    launch={'capital_credits':find([inv,rs],['capital_credits','initial_capital']),'acquired_units':find([inv,rs],['acquired_units','total_acquired_units']),'spent_credits':find([inv,rs],['spent_credits','total_spent_credits'])}
    for k,v in dict(rules,**due,**launch).items():
        if v is None: errs.append(k+' unavailable')
    nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) and rs.get('opens_at')>now else None
    if nxt is None and isinstance(rs.get('closes_at'),int) and rs.get('closes_at')>now:nxt=rs['closes_at']
    if nxt is None: errs.append('next_supply_at unavailable or stale')
    dm=raw.get('demand'); signals=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    for f in ('evidence.json','observed.json'):(root/f).write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}