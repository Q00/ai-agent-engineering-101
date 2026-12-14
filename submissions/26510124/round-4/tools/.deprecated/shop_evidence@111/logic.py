import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def N(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def walk(x):
    a=[]
    if isinstance(x,dict):
        a.append(x)
        for v in x.values(): a.extend(walk(v))
    elif isinstance(x,list):
        for v in x: a.extend(walk(v))
    return a
def F(ds,keys,pos=False):
    for d in ds:
        for q in walk(d):
            for k in keys:
                v=N(q.get(k),pos)
                if v is not None:return v
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+' unavailable: '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    chain=O(raw.get('chain')); inv=O(raw.get('inventory')); rest=O(raw.get('restock')); forum=raw.get('forum')
    try: saved=json.loads((root/'balance.json').read_text())
    except Exception: saved={}
    sources=[saved,inv,rest]
    money={'credit_wei':N(chain.get('credit_wei'),True),'balance_wei':F(sources,['balance_wei']),'gas_reserve_wei':F(sources,['gas_reserve_wei']),'pending_outgoing_wei':F(sources,['pending_outgoing_wei'])}
    fees={'seller_bps':F([chain],['market_fee_bps']),'seller_fixed':F([chain],['network_fee_credits']),'buyer_bps':F([chain,inv,rest],['buyer_bps','buyer_fee_bps']),'buyer_fixed':F([chain,inv,rest],['buyer_fixed','buyer_fee_credits'])}
    for group,label in [(money,'money'),(fees,'fees')]:
        for k,v in group.items():
            if v is None: errors.append(label+'.'+k+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else O(cat).get('items',[]); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    else:
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:
                cert=O(x.get('cert'))
                units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':F([inv,rest],['storage_per_day_bps']),'goods_hold_seconds':F([inv,rest],['goods_hold_seconds'],True)}
    due={'storage_due_credits':F([inv,rest,forum],['storage_due_credits','storage_due']),'forum_due_credits':F([inv,rest,forum],['forum_due_credits','forum_due'])}
    launch={'capital_credits':F([inv,rest],['capital_credits','start']),'acquired_units':F([inv,rest],['acquired_units','acquired']),'spent_credits':F([inv,rest],['spent_credits','spent'])}
    for k,v in dict(rules,**due,**launch).items():
        if v is None: errors.append(k+' unavailable')
    nxt=next((v for v in [rest.get('opens_at'),rest.get('closes_at')] if isinstance(v,int) and v>now),None)
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    dem=raw.get('demand'); signals=dem if isinstance(dem,list) else O(dem).get('signals',O(dem).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}