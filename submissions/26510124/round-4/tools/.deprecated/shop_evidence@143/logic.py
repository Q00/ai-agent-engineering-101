import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None

def first(*xs):
    for x in xs:
        if isinstance(x,int) and not isinstance(x,bool) and x>=0:return x
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    raw={}; errs=[]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12); r.raise_for_status(); raw[name]=r.json()
        except Exception as e: raw[name]={'error':str(e)}; errs.append(name+': '+str(e))
    try: lim=max(1000,min(int((args or {}).get('raw_chars',200000)),1000000))
    except Exception: lim=200000
    blob=json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False)
    (root/'evidence_raw.json').write_text(blob[:lim],encoding='utf-8')
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); rs=D(raw.get('restock')); ir=D(inv.get('restock'))
    credit=N(ch.get('credit_wei'),True); bal=N(inv.get('balance'))
    money={'credit_wei':credit,'balance_wei':bal*credit if bal is not None and credit is not None else None,'gas_reserve_wei':first(inv.get('gas_reserve_wei'),ch.get('gas_reserve_wei')),'pending_outgoing_wei':first(inv.get('pending_outgoing_wei'),ch.get('pending_outgoing_wei'))}
    fees={'seller_bps':N(ch.get('market_fee_bps')),'seller_fixed':N(ch.get('network_fee_credits')),'buyer_bps':first(ch.get('buyer_bps'),ch.get('buyer_fee_bps')),'buyer_fixed':first(ch.get('buyer_fixed'),ch.get('buyer_fee_credits'))}
    for p,g in [('money',money),('fees',fees)]:
        for k,v in g.items():
            if v is None: errs.append(p+'.'+k+' unavailable')
    c=raw.get('catalog'); rows=A(c) if isinstance(c,list) else A(D(c).get('items'))
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    for x in A(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':N(x.get('cost')),'storage_cost':N(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errs.append('inventory.units unavailable')
    rules={'storage_per_day_bps':first(ir.get('storage_per_day_bps'),rs.get('storage_per_day_bps')),'goods_hold_seconds':first(ir.get('goods_hold_seconds'),rs.get('goods_hold_seconds'))}
    due={'storage_due_credits':first(ir.get('storage_due_credits'),rs.get('storage_due_credits')),'forum_due_credits':first(ir.get('forum_due_credits'),rs.get('forum_due_credits'))}
    launch={'capital_credits':first(inv.get('capital_credits')),'acquired_units':first(inv.get('acquired_units')),'spent_credits':first(inv.get('spent_credits'))}
    for g in (rules,due,launch):
        for k,v in g.items():
            if v is None: errs.append(k+' unavailable')
    nxt=rs.get('opens_at') if isinstance(rs.get('opens_at'),int) and rs.get('opens_at')>now else None
    if nxt is None: errs.append('next_supply_at unavailable or not future')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    dm=raw.get('demand'); sig=A(dm) if isinstance(dm,list) else A(D(dm).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
