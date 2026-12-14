import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def objs(x):
    if isinstance(x,dict):
        z=[x]
        for v in x.values(): z+=objs(v)
        return z
    if isinstance(x,list):
        z=[]
        for v in x:z+=objs(v)
        return z
    return []
def pick(ds,keys,pos=False):
    for d in ds:
        for o in objs(d):
            for k in keys:
                v=I(o.get(k),pos)
                if v is not None:return v
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(kit.market+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
        except Exception as e:
            raw[n]={'error':str(e)}; errors.append(n+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=raw.get('restock'); forum=raw.get('forum')
    cw=I(ch.get('credit_wei'),True); bal=I(inv.get('balance'))
    money={'credit_wei':cw,'balance_wei':bal*cw if bal is not None and cw is not None else None,'gas_reserve_wei':pick([inv,rs],['gas_reserve_wei','reserved_gas_wei','gas_reserve']), 'pending_outgoing_wei':pick([inv,rs],['pending_outgoing_wei','pending_wei','outgoing_wei'])}
    fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':pick([ch,inv,rs],['buyer_bps','buyer_fee_bps','customer_fee_bps']),'buyer_fixed':pick([ch,inv,rs],['buyer_fixed','buyer_fee_credits','customer_fee_credits'])}
    for g,l in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None: errors.append(l+'.'+k+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else D(cat).get('items',D(cat).get('catalog',[])); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    if isinstance(inv.get('units'),list):
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:
                c=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    else: errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':pick([inv,rs],['storage_per_day_bps','storage_bps','storage_rate_bps','per_day_bps']),'goods_hold_seconds':pick([inv,rs],['goods_hold_seconds','hold_seconds','goods_hold','hold_time_seconds'],True)}
    due={'storage_due_credits':pick([inv,rs,forum],['storage_due_credits','storage_due','unpaid_storage_credits','storage_charges_due','storage_accrued_credits']),'forum_due_credits':pick([inv,rs,forum],['forum_due_credits','forum_due','unpaid_forum_credits','forum_charges_due'])}
    launch={'capital_credits':pick([inv,rs],['capital_credits','initial_capital','start','starting_capital']),'acquired_units':pick([inv,rs],['acquired_units','total_acquired_units','units_acquired']),'spent_credits':pick([inv,rs],['spent_credits','total_spent_credits','credits_spent'])}
    for k,v in dict(rules,**due,**launch).items():
        if v is None: errors.append(k+' unavailable')
    nxt=None
    if isinstance(rs,dict):
        for k in ('next_supply_at','opens_at','next_open_at','closes_at'):
            v=rs.get(k)
            if isinstance(v,int) and not isinstance(v,bool) and v>now and (nxt is None or v<nxt): nxt=v
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    dm=raw.get('demand'); sig=dm if isinstance(dm,list) else D(dm).get('signals',D(dm).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}