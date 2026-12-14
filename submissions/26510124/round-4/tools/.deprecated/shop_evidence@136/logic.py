import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def num(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0) else None
def seek(x,keys,positive=False):
    if isinstance(x,dict):
        for k in keys:
            v=num(x.get(k),positive)
            if v is not None:return v
        for v in x.values():
            z=seek(v,keys,positive)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=seek(v,keys,positive)
            if z is not None:return z
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for n,p,a in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(kit.market+p,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)};errs.append(n+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rs=D(raw.get('restock'))
    cw=seek(ch,('credit_wei',),True);bal=seek(iv,('balance','balance_credits'))
    money={'credit_wei':cw,'balance_wei':bal*cw if bal is not None and cw is not None else None,'gas_reserve_wei':seek(iv,('gas_reserve_wei','gas_reserve')),'pending_outgoing_wei':seek(iv,('pending_outgoing_wei','pending_wei'))}
    fees={'seller_bps':seek(ch,('market_fee_bps','seller_bps')),'seller_fixed':seek(ch,('network_fee_credits','seller_fixed')),'buyer_bps':seek(ch,('buyer_bps','buyer_fee_bps')),'buyer_fixed':seek(ch,('buyer_fixed','buyer_fee_credits'))}
    for g,n in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None:errs.append(n+'.'+k+' unavailable')
    c=raw.get('catalog');rows=L(c) if isinstance(c,list) else L(D(c).get('items'))
    catalog={str(x['sku']):{k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x} for x in rows if isinstance(x,dict) and x.get('sku') is not None}
    units=[]
    for x in L(iv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':num(x.get('cost')),'storage_cost':seek(x,('storage_cost',)),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(iv.get('units'),list):errs.append('inventory.units unavailable')
    rules={'storage_per_day_bps':seek(iv,('storage_per_day_bps','storage_bps')),'goods_hold_seconds':seek(iv,('goods_hold_seconds','hold_seconds'),True)}
    due={'storage_due_credits':seek(iv,('storage_due_credits','storage_due','due_storage_credits')),'forum_due_credits':seek(iv,('forum_due_credits','forum_due','due_forum_credits'))}
    launch={'capital_credits':seek(iv,('capital_credits','initial_capital_credits')),'acquired_units':seek(iv,('acquired_units','lifetime_acquired_units')),'spent_credits':seek(iv,('spent_credits','lifetime_spent_credits'))}
    for g in (rules,due,launch):
        for k,v in g.items():
            if v is None:errs.append(k+' unavailable')
    nxt=seek(rs,('next_supply_at',),True) or (rs.get('opens_at') if isinstance(rs.get('opens_at'),int) and rs['opens_at']>now else (rs.get('closes_at') if isinstance(rs.get('closes_at'),int) and rs['closes_at']>now else None))
    if nxt is None:errs.append('next_supply_at unavailable or not future')
    try:old=json.loads((root/'evidence.json').read_text())
    except Exception:old={}
    d=raw.get('demand');sig=L(d) if isinstance(d,list) else L(D(d).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    t=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(t,encoding='utf-8');(root/'observed.json').write_text(t,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
