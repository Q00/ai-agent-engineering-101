import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None
def field(*ds):
    for d,keys in ds:
        if isinstance(d,dict):
            for k in keys:
                v=N(d.get(k))
                if v is not None:return v
    return None

def run(args,kit):
    now=int(time.time()); base=kit.market; root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    try: previous=json.loads((root/'evidence.json').read_text())
    except Exception: previous={}
    try:
        b=D(json.loads((root/'balance.json').read_text())); b=D(b.get('result',b))
    except Exception: b={}
    chain=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); forum=raw.get('forum')
    money={'credit_wei':N(chain.get('credit_wei'),True),'balance_wei':N(b.get('balance_wei')),'gas_reserve_wei':field((b,['gas_reserve_wei']),(inv,['gas_reserve_wei'])), 'pending_outgoing_wei':field((b,['pending_outgoing_wei']),(inv,['pending_outgoing_wei']))}
    fees={'seller_bps':N(chain.get('market_fee_bps')),'seller_fixed':N(chain.get('network_fee_credits')),'buyer_bps':field((chain,['buyer_bps','buyer_fee_bps']),(inv,['buyer_bps'])), 'buyer_fixed':field((chain,['buyer_fixed','buyer_fee_credits']),(inv,['buyer_fixed']))}
    for group,name in ((money,'money'),(fees,'fees')):
        for key,val in group.items():
            if val is None: errors.append(name+'.'+key+' unavailable')
    rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else D(rows).get('items',[]); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    if isinstance(inv.get('units'),list):
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:
                cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    else: errors.append('inventory.units unavailable')
    storage=field((inv,['storage_per_day_bps']),(rest,['storage_per_day_bps'])); hold=field((inv,['goods_hold_seconds']),(rest,['goods_hold_seconds']))
    rules={'storage_per_day_bps':storage,'goods_hold_seconds':hold}
    for k,v in rules.items():
        if v is None: errors.append('rules.'+k+' unavailable')
    sd=field((inv,['storage_due_credits','storage_due']),(rest,['storage_due_credits','storage_due'])); fd=field((inv,['forum_due_credits','forum_due']),(rest,['forum_due_credits','forum_due']),(forum,['forum_due_credits','forum_due']))
    if sd is None: errors.append('storage_due_credits unavailable')
    if fd is None: errors.append('forum_due_credits unavailable')
    old=D(previous.get('launch')); launch={}
    for k,keys in [('capital_credits',['capital_credits','start']),('acquired_units',['acquired_units']),('spent_credits',['spent_credits'])]:
        launch[k]=field((inv,keys))
        if launch[k] is None: launch[k]=N(old.get(k))
        if launch[k] is None: errors.append('launch.'+k+' unavailable')
    nxt=field((rest,['opens_at']))
    if nxt is None or nxt<=now: errors.append('next_supply_at unavailable or stale')
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else D(demand).get('signals',D(demand).get('events',[]))
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':sd,'forum_due_credits':fd,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':previous.get('sales',[]) if isinstance(previous.get('sales',[]),list) else [],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(evidence,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}