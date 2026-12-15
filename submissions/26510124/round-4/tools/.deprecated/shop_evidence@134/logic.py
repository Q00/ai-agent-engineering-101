import json,time,httpx
from pathlib import Path

def nonneg(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None

def pos(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None

def obj(x): return x if isinstance(x,dict) else {}
def arr(x): return x if isinstance(x,list) else []

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    raw={}; errors=[]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=obj(raw.get('chain')); iv=obj(raw.get('inventory')); win=obj(raw.get('restock'))
    bal=nonneg(iv.get('balance')); cw=pos(ch.get('credit_wei')); bw=bal*cw if bal is not None and cw is not None else None
    money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':nonneg(iv.get('gas_reserve_wei')),'pending_outgoing_wei':nonneg(iv.get('pending_outgoing_wei'))}
    fees={'seller_bps':nonneg(ch.get('market_fee_bps')),'seller_fixed':nonneg(ch.get('network_fee_credits')),'buyer_bps':nonneg(ch.get('buyer_bps')),'buyer_fixed':nonneg(ch.get('buyer_fixed'))}
    for group,prefix in ((money,'money'),(fees,'fees')):
        for k,v in group.items():
            if v is None: errors.append(prefix+'.'+k+' unavailable')
    cat=raw.get('catalog'); rows=arr(cat) if isinstance(cat,list) else arr(obj(cat).get('items'))
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    for x in arr(iv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=obj(x.get('cert'))
            units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nonneg(x.get('cost')),'storage_cost':nonneg(x.get('storage_cost')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(iv.get('units'),list): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':nonneg(iv.get('storage_per_day_bps')),'goods_hold_seconds':pos(iv.get('goods_hold_seconds'))}
    due={'storage_due_credits':nonneg(iv.get('storage_due_credits')),'forum_due_credits':nonneg(iv.get('forum_due_credits'))}
    launch={'capital_credits':nonneg(iv.get('capital_credits')),'acquired_units':nonneg(iv.get('acquired_units')),'spent_credits':nonneg(iv.get('spent_credits'))}
    for group in (rules,due,launch):
        for k,v in group.items():
            if v is None: errors.append(k+' unavailable')
    nxt=win.get('opens_at') if isinstance(win.get('opens_at'),int) and win.get('opens_at')>now else (win.get('closes_at') if isinstance(win.get('closes_at'),int) and win.get('closes_at')>now else None)
    if not isinstance(win.get('open'),bool): errors.append('restock.open unavailable')
    if nxt is None: errors.append('next_supply_at unavailable or not future')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    signals=raw.get('demand') if isinstance(raw.get('demand'),list) else obj(raw.get('demand')).get('signals',[])
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
