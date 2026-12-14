import json,time,httpx
from pathlib import Path

def nn(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pp(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>0 else None
def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    specs=[('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]
    raw={}; errs=[]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
        except Exception as e: raw[name]={'error':str(e)}; errs.append(name+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain')); iv=D(raw.get('inventory')); rw=D(raw.get('restock'))
    cw=pp(ch.get('credit_wei')); balance=nn(iv.get('balance'))
    money={'credit_wei':cw,'balance_wei':balance*cw if balance is not None and cw is not None else None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':nn(ch.get('market_fee_bps')),'seller_fixed':nn(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for g,n in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None: errs.append(n+'.'+k+' unavailable')
    c=raw.get('catalog'); rows=L(c) if isinstance(c,list) else L(D(c).get('items'))
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    if isinstance(iv.get('units'),list):
        for x in iv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:
                cert=D(x.get('cert'))
                units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nn(x.get('cost')),'storage_cost':None,'available':None,'supplied_at':None,'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    else: errs.append('inventory.units unavailable')
    rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}; launch={'capital_credits':None,'acquired_units':None,'spent_credits':None}
    for g in (rules,due,launch):
        for k in g: errs.append(k+' unavailable')
    nxt=rw.get('opens_at') if isinstance(rw.get('opens_at'),int) and rw['opens_at']>now else (rw.get('closes_at') if isinstance(rw.get('closes_at'),int) and rw['closes_at']>now else None)
    if nxt is None: errs.append('next_supply_at unavailable or not future')
    if not isinstance(rw.get('open'),bool): errs.append('restock.open unavailable')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    d=raw.get('demand'); signals=L(d) if isinstance(d,list) else L(D(d).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
