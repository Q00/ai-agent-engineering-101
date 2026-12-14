import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def walk(x):
    out=[]
    if isinstance(x,dict):
        out.append(x)
        for v in x.values(): out += walk(v)
    elif isinstance(x,list):
        for v in x: out += walk(v)
    return out
def F(ds,keys,pos=False):
    for d in ds:
        for q in walk(d):
            for k in keys:
                v=I(q.get(k),pos)
                if v is not None:return v
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(kit.market+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=O(raw.get('chain')); inv=O(raw.get('inventory')); rest=O(raw.get('restock')); forum=raw.get('forum')
    try: old=json.loads((root/'balance.json').read_text())
    except Exception: old={}
    sources=[old,inv,rest]
    money={'credit_wei':I(ch.get('credit_wei'),True),'balance_wei':F(sources,['balance_wei','balance']),'gas_reserve_wei':F(sources,['gas_reserve_wei']),'pending_outgoing_wei':F(sources,['pending_outgoing_wei'])}
    fees={'seller_bps':F([ch],['market_fee_bps']),'seller_fixed':F([ch],['network_fee_credits']),'buyer_bps':F([ch,inv],['buyer_bps','buyer_fee_bps']),'buyer_fixed':F([ch,inv],['buyer_fixed','buyer_fee_credits'])}
    for g,n in [(money,'money'),(fees,'fees')]:
        for k,v in g.items():
            if v is None: errors.append(n+'.'+k+' unavailable')
    ca=raw.get('catalog'); rows=ca if isinstance(ca,list) else O(ca).get('items',[]); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            c=O(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':F([inv,rest],['storage_per_day_bps']),'goods_hold_seconds':F([inv,rest],['goods_hold_seconds'],True)}
    due={'storage_due_credits':F([inv,rest,forum],['storage_due_credits','storage_due']),'forum_due_credits':F([inv,rest,forum],['forum_due_credits','forum_due'])}
    launch={'capital_credits':F([inv],['capital_credits','start']),'acquired_units':F([inv],['acquired_units','acquired']),'spent_credits':F([inv],['spent_credits','spent'])}
    for k,v in dict(rules,**due,**launch).items():
        if v is None: errors.append(k+' unavailable')
    nxt=next((x for x in [rest.get('opens_at'),rest.get('closes_at')] if isinstance(x,int) and x>now),None)
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    d=raw.get('demand'); sig=d if isinstance(d,list) else O(d).get('signals',O(d).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}