import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def integer(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def first(ds,keys,positive=False):
    for d in ds:
        d=obj(d)
        for k in keys:
            v=integer(d.get(k),positive)
            if v is not None:return v
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for n,p,a in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(kit.market+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)}; errors.append(n+':'+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rest=obj(raw.get('restock')); forum=raw.get('forum')
    try: bal=json.loads((root/'balance.json').read_text())
    except Exception: bal={}
    bal=obj(bal.get('result',bal)); money={'credit_wei':integer(chain.get('credit_wei'),True),'balance_wei':first([bal,inv],['balance_wei']) ,'gas_reserve_wei':first([bal,inv],['gas_reserve_wei']),'pending_outgoing_wei':first([bal,inv],['pending_outgoing_wei'])}
    fees={'seller_bps':first([chain],['market_fee_bps']),'seller_fixed':first([chain],['network_fee_credits']),'buyer_bps':first([chain,inv],['buyer_bps','buyer_fee_bps']),'buyer_fixed':first([chain,inv],['buyer_fixed','buyer_fee_credits'])}
    for g,n in [(money,'money'),(fees,'fees')]:
        for k,v in g.items():
            if v is None: errors.append(n+'.'+k+' unavailable')
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else obj(cr).get('items',[]); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if not isinstance(x,dict) or x.get('unit') is None: continue
        c=obj(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':integer(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':first([inv,rest],['storage_per_day_bps']),'goods_hold_seconds':first([inv,rest],['goods_hold_seconds'],True)}
    due={'storage_due_credits':first([inv,rest],['storage_due_credits','storage_due']),'forum_due_credits':first([inv,rest,forum],['forum_due_credits','forum_due'])}
    for k,v in {**rules,**due}.items():
        if v is None: errors.append(k+' unavailable')
    launch={'capital_credits':first([inv],['capital_credits','start']),'acquired_units':first([inv],['acquired_units']),'spent_credits':first([inv],['spent_credits'])}
    for k,v in launch.items():
        if v is None: errors.append('launch.'+k+' unavailable')
    candidates=[rest.get('opens_at'),rest.get('closes_at')]; nxt=next((v for v in candidates if isinstance(v,int) and v>now),None)
    if nxt is None: errors.append('next_supply_at unavailable or stale')
    dem=raw.get('demand'); signals=dem if isinstance(dem,list) else obj(dem).get('signals',obj(dem).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}