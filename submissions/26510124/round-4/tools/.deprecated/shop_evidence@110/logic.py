import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def N(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None
def find(ds,keys,pos=False):
    for d in ds:
        d=D(d)
        for k in keys:
            v=N(d.get(k),pos)
            if v is not None:return v
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errs.append(name+' unavailable: '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rest=D(raw.get('restock')); forum=raw.get('forum')
    try: old=json.loads((root/'balance.json').read_text())
    except Exception: old={}
    old=D(old.get('result',old))
    balance=N(old.get('balance_wei'))
    money={'credit_wei':N(ch.get('credit_wei'),True),'balance_wei':balance,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for k in ('gas_reserve_wei','pending_outgoing_wei'):
        errs.append('money.'+k+' unavailable: no verified reservation source')
    for k in ('buyer_bps','buyer_fixed'):
        errs.append('fees.'+k+' unavailable: not in current card contract')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else D(cat).get('items',[]); catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    if not isinstance(inv.get('units'),list): errs.append('inventory.units unavailable')
    else:
        for x in inv['units']:
            if isinstance(x,dict) and x.get('unit') is not None:
                cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':None,'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}
    for k in list(rules)+list(due): errs.append(k+' unavailable: not returned by current read-only cards')
    launch={'capital_credits':find([inv],['start']),'acquired_units':None,'spent_credits':None}
    errs += ['launch.acquired_units unavailable: lifetime total not returned','launch.spent_credits unavailable: lifetime total not returned']
    nxt=None
    for k in ('opens_at','closes_at'):
        v=N(rest.get(k))
        if v is not None and v>now: nxt=v; break
    if nxt is None: errs.append('next_supply_at unavailable or stale')
    d=raw.get('demand'); sig=d if isinstance(d,list) else D(d).get('signals',D(d).get('events',[]))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':None,'forum_due_credits':None,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':[],'demand_signals':sig if isinstance(sig,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}