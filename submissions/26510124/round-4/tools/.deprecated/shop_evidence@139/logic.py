import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def I(x,pos=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None
def find(x,keys,pos=False):
    if isinstance(x,dict):
        for k in keys:
            v=I(x.get(k),pos)
            if v is not None:return v
        for v in x.values():
            z=find(v,keys,pos)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys,pos)
            if z is not None:return z
    return None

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
    ch=D(raw.get('chain')); inv=D(raw.get('inventory')); allraw=list(raw.values())
    cw=find(ch,('credit_wei',),True); bal=find(inv,('balance','balance_credits'))
    money={'credit_wei':cw,'balance_wei':bal*cw if bal is not None and cw is not None else None,'gas_reserve_wei':find(allraw,('gas_reserve_wei','gas_reserve')),'pending_outgoing_wei':find(allraw,('pending_outgoing_wei','pending_wei'))}
    fees={'seller_bps':find(ch,('market_fee_bps','seller_bps')),'seller_fixed':find(ch,('network_fee_credits','seller_fixed')),'buyer_bps':find(allraw,('buyer_bps','buyer_fee_bps')),'buyer_fixed':find(allraw,('buyer_fixed','buyer_fee_credits'))}
    for g,n in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None: errors.append(n+'.'+k+' unavailable')
    c=raw.get('catalog'); rows=A(c) if isinstance(c,list) else A(D(c).get('items'))
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    for x in A(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=D(x.get('cert')); units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':I(x.get('cost')),'storage_cost':find(x,('storage_cost',)),'available':x.get('available') if isinstance(x.get('available'),bool) else None,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':find(allraw,('storage_per_day_bps','storage_bps')),'goods_hold_seconds':find(allraw,('goods_hold_seconds','hold_seconds'),True)}
    due={'storage_due_credits':find(allraw,('storage_due_credits','storage_due','due_storage_credits')),'forum_due_credits':find(allraw,('forum_due_credits','forum_due','due_forum_credits'))}
    launch={'capital_credits':find(allraw,('capital_credits','initial_capital_credits')),'acquired_units':find(allraw,('acquired_units','lifetime_acquired_units')),'spent_credits':find(allraw,('spent_credits','lifetime_spent_credits'))}
    for g in (rules,due,launch):
        for k,v in g.items():
            if v is None: errors.append(k+' unavailable')
    rs=raw.get('restock'); nxt=find(rs,('next_supply_at',),True)
    if nxt is None:
        for k in ('opens_at','closes_at'):
            v=rs.get(k) if isinstance(rs,dict) else None
            if isinstance(v,int) and v>now: nxt=v; break
    if nxt is None: errors.append('next_supply_at unavailable or not future')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    dem=raw.get('demand'); signals=A(dem) if isinstance(dem,list) else A(D(dem).get('signals',D(dem).get('events')))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':')); (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
