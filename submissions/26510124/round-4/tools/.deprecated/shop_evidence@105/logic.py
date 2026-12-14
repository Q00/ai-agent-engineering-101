import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def get(d,keys):
    if not isinstance(d,dict): return None
    for k in keys:
        v=I(d.get(k))
        if v is not None: return v
    return None

def run(args,kit):
    now=int(time.time()); base=kit.market; root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=headers,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    try:
        bal=D(json.loads((root/'balance.json').read_text())); bal=D(bal.get('result',bal))
    except Exception: bal={}
    chain=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); forum=raw.get('forum')
    money={'credit_wei':I(chain.get('credit_wei'),True),'balance_wei':I(bal.get('balance_wei')),'gas_reserve_wei':get(bal,['gas_reserve_wei']),'pending_outgoing_wei':get(bal,['pending_outgoing_wei'])}
    fees={'seller_bps':I(chain.get('market_fee_bps')),'seller_fixed':I(chain.get('network_fee_credits')),'buyer_bps':get(chain,['buyer_bps','buyer_fee_bps']),'buyer_fixed':get(chain,['buyer_fixed','buyer_fee_credits'])}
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
                cert=D(x.get('cert'))
                units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':I(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    else: errors.append('inventory.units unavailable')
    storage=get(inv,['storage_per_day_bps'])
    if storage is None: storage=get(rest,['storage_per_day_bps'])
    hold=get(inv,['goods_hold_seconds'])
    if hold is None: hold=get(rest,['goods_hold_seconds'])
    rules={'storage_per_day_bps':storage,'goods_hold_seconds':hold}
    for key,val in rules.items():
        if val is None: errors.append('rules.'+key+' unavailable')
    storage_due=get(inv,['storage_due_credits','storage_due'])
    if storage_due is None: storage_due=get(rest,['storage_due_credits','storage_due'])
    forum_due=get(inv,['forum_due_credits','forum_due'])
    if forum_due is None: forum_due=get(forum,['forum_due_credits','forum_due'])
    if storage_due is None: errors.append('storage_due_credits unavailable')
    if forum_due is None: errors.append('forum_due_credits unavailable')
    prior=D(old.get('launch'))
    launch={'capital_credits':get(inv,['capital_credits','start']),'acquired_units':get(inv,['acquired_units']),'spent_credits':get(inv,['spent_credits'])}
    for key in launch:
        if launch[key] is None: launch[key]=I(prior.get(key))
        if launch[key] is None: errors.append('launch.'+key+' unavailable')
    next_supply=get(rest,['opens_at'])
    if next_supply is None or next_supply<=now: errors.append('next_supply_at unavailable or stale')
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else D(demand).get('signals',D(demand).get('events',[]))
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales',[]),list) else [],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(evidence,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}