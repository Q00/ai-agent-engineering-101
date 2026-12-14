import json,time,httpx
from pathlib import Path

def integer(x,pos=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None

def find(o,names,pos=False):
    if isinstance(o,dict):
        for n in names:
            v=integer(o.get(n),pos)
            if v is not None:return v
        for v in o.values():
            z=find(v,names,pos)
            if z is not None:return z
    elif isinstance(o,list):
        for v in o:
            z=find(v,names,pos)
            if z is not None:return z
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[name]=r.json()
        except Exception as e:raw[name]={'error':str(e)};errors.append(name+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {};inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {};rs=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    try:old=json.loads((root/'evidence.json').read_text())
    except Exception:old={}
    try:bd=json.loads((root/'balance.json').read_text())
    except Exception:bd={}
    cw=integer(ch.get('credit_wei'),True);bw=integer(bd.get('balance_wei'));bal=integer(inv.get('balance'))
    if bw is None and bal is not None and cw is not None:bw=bal*cw
    money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':find(inv,('gas_reserve_wei',)),'pending_outgoing_wei':find(inv,('pending_outgoing_wei',))}
    fees={'seller_bps':integer(ch.get('market_fee_bps')),'seller_fixed':integer(ch.get('network_fee_credits')),'buyer_bps':find(ch,('buyer_bps','buyer_fee_bps')),'buyer_fixed':find(ch,('buyer_fixed','buyer_fee_credits'))}
    for g,n in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None:errors.append(n+'.'+k+' unavailable')
    cr=raw.get('catalog');rows=cr if isinstance(cr,list) else (cr.get('items',[]) if isinstance(cr,dict) else [])
    dr=raw.get('demand');signals=dr if isinstance(dr,list) else (dr.get('signals',dr.get('events',[])) if isinstance(dr,dict) else [])
    wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None};catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':find(x,('storage_cost',)),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list):errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':find(inv,('storage_per_day_bps','storage_bps')),'goods_hold_seconds':find(inv,('goods_hold_seconds','hold_seconds'),True)}
    due={'storage_due_credits':find(inv,('storage_due_credits','storage_due','due_storage_credits')),'forum_due_credits':find(inv,('forum_due_credits','forum_due','due_forum_credits'))}
    launch={'capital_credits':find(inv,('capital_credits','initial_capital_credits','start')),'acquired_units':find(inv,('acquired_units','lifetime_acquired_units')),'spent_credits':find(inv,('spent_credits','lifetime_spent_credits'))}
    for g in (rules,due,launch):
        for k,v in g.items():
            if v is None:errors.append(k+' unavailable')
    opened=rs.get('open');opens=integer(rs.get('opens_at'),True);closes=integer(rs.get('closes_at'),True);next_at=opens if opens and opens>now else (closes if closes and closes>now else None)
    if not isinstance(opened,bool):errors.append('restock.open unavailable')
    if next_at is None:errors.append('next_supply_at unavailable or not future')
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':next_at,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(text,encoding='utf-8');(root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}