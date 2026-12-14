import json,time,httpx
from pathlib import Path

def num(x,pos=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if pos else x>=0) else None

def walk(o,keys,pos=False):
    if isinstance(o,dict):
        for k in keys:
            v=num(o.get(k),pos)
            if v is not None:return v
        for v in o.values():
            z=walk(v,keys,pos)
            if z is not None:return z
    elif isinstance(o,list):
        for v in o:
            z=walk(v,keys,pos)
            if z is not None:return z
    return None

def run(args,kit):
    now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
    for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('prices','/api/supply-prices',0)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[name]=r.json()
        except Exception as e:raw[name]={'error':str(e)};err.append(name+': '+str(e))
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}; inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}; rs=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    try: old=json.loads((p/'evidence.json').read_text())
    except: old={}
    try: bd=json.loads((p/'balance.json').read_text())
    except: bd={}
    cw=num(ch.get('credit_wei'),True); bw=num(bd.get('balance_wei'));bc=walk(inv,('balance','balance_credits'))
    if bw is None and bc is not None and cw is not None:bw=bc*cw
    money={'credit_wei':cw,'balance_wei':bw,'gas_reserve_wei':walk(inv,('gas_reserve_wei',)),'pending_outgoing_wei':walk(inv,('pending_outgoing_wei',))}
    fees={'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':num(ch.get('network_fee_credits')),'buyer_bps':walk(ch,('buyer_bps','buyer_fee_bps')),'buyer_fixed':walk(ch,('buyer_fixed','buyer_fee_credits'))}
    for g,nm in ((money,'money'),(fees,'fees')):
        for k,v in g.items():
            if v is None:err.append(nm+'.'+k+' unavailable')
    cat=raw.get('catalog');rows=cat if isinstance(cat,list) else (cat.get('items',[]) if isinstance(cat,dict) else [])
    dm=raw.get('demand');sig=dm if isinstance(dm,list) else (dm.get('signals',dm.get('events',[])) if isinstance(dm,dict) else [])
    wanted={str(x.get('sku')) for x in sig if isinstance(x,dict) and x.get('sku') is not None};catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if isinstance(x,dict) and x.get('unit') is not None:
            c=x.get('cert') if isinstance(x.get('cert'),dict) else {};units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':num(x.get('cost')),'storage_cost':num(x.get('storage_cost')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list):err.append('inventory.units unavailable')
    rules={'storage_per_day_bps':walk(inv,('storage_per_day_bps','storage_bps')),'goods_hold_seconds':walk(inv,('goods_hold_seconds','hold_seconds'),True)}
    due={'storage_due_credits':walk(inv,('storage_due_credits','storage_due','due_storage_credits')),'forum_due_credits':walk(inv,('forum_due_credits','forum_due','due_forum_credits'))}
    launch={'capital_credits':walk(inv,('capital_credits','initial_capital_credits')),'acquired_units':walk(inv,('acquired_units','lifetime_acquired_units')),'spent_credits':walk(inv,('spent_credits','lifetime_spent_credits'))}
    for g in (rules,due,launch):
        for k,v in g.items():
            if v is None:err.append(k+' unavailable')
    opens=num(rs.get('opens_at'),True);closes=num(rs.get('closes_at'),True);nxt=opens if opens is not None and opens>now else (closes if closes is not None and closes>now else None)
    if nxt is None:err.append('next_supply_at unavailable or not future')
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
    s=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(p/'evidence.json').write_text(s,encoding='utf-8');(p/'observed.json').write_text(s,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}