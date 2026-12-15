import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def tree(x):
    out=[]
    if isinstance(x,dict):
        out.append(x)
        for v in x.values(): out.extend(tree(v))
    elif isinstance(x,list):
        for v in x: out.extend(tree(v))
    return out
def pick(ds,keys,pos=False):
    for d in ds:
        for q in tree(d):
            for k in keys:
                v=N(q.get(k),pos)
                if v is not None:return v
    return None
def future_time(ds,keys,now):
    vals=[]
    for d in ds:
        for q in tree(d):
            for k in keys:
                v=q.get(k)
                if isinstance(v,int) and not isinstance(v,bool) and v>now: vals.append(v)
    return min(vals) if vals else None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=raw.get('restock'); forum=raw.get('forum')
    try: saved=json.loads((root/'balance.json').read_text())
    except Exception: saved={}
    money={'credit_wei':N(ch.get('credit_wei'),True),'balance_wei':pick([saved,inv],['balance_wei']), 'gas_reserve_wei':pick([saved,inv,rest],['gas_reserve_wei','gas_reserve','reserved_gas_wei']), 'pending_outgoing_wei':pick([saved,inv,rest],['pending_outgoing_wei','pending_wei','outgoing_wei'])}
    fees={'seller_bps':pick([ch],['market_fee_bps','seller_bps']),'seller_fixed':pick([ch],['network_fee_credits','seller_fixed']),'buyer_bps':pick([ch,inv,rest],['buyer_bps','buyer_fee_bps']),'buyer_fixed':pick([ch,inv,rest],['buyer_fixed','buyer_fee_credits'])}
    for group,label in ((money,'money'),(fees,'fees')):
        for k,v in group.items():
            if v is None: errors.append(label+'.'+k+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else D(cat).get('items',D(cat).get('catalog',[])); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]; il=inv.get('units')
    if not isinstance(il,list): errors.append('inventory.units unavailable')
    else:
        for x in il:
            if isinstance(x,dict) and x.get('unit') is not None:
                c=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':pick([inv,rest],['storage_per_day_bps','storage_bps','per_day_bps']),'goods_hold_seconds':pick([inv,rest],['goods_hold_seconds','hold_seconds','goods_hold'])}
    due={'storage_due_credits':pick([inv,rest,forum],['storage_due_credits','storage_due','unpaid_storage_credits','unpaid_storage','storage_charges_due']),'forum_due_credits':pick([inv,rest,forum],['forum_due_credits','forum_due','unpaid_forum_credits','unpaid_forum','forum_charges_due'])}
    launch={'capital_credits':pick([inv,rest],['capital_credits','initial_capital','start']),'acquired_units':pick([inv,rest],['acquired_units','acquired','total_acquired_units']),'spent_credits':pick([inv,rest],['spent_credits','spent','total_spent_credits'])}
    for k,v in dict(rules,**due,**launch).items():
        if v is None: errors.append(k+' unavailable')
    nxt=future_time([rest],['next_supply_at','opens_at','closes_at','next_open_at'],now)
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    d=raw.get('demand'); sig=d if isinstance(d,list) else D(d).get('signals',D(d).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}