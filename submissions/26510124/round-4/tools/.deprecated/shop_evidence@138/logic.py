import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def a(x): return x if isinstance(x,list) else []
def i(x,positive=False): return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0) else None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True)
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    raw={}; errors=[]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=headers,timeout=12);r.raise_for_status();raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)};errors.append(name+': '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    ch=d(raw.get('chain')); inv=d(raw.get('inventory')); win=d(raw.get('restock'))
    credit=i(ch.get('credit_wei'),True); balance=i(inv.get('balance'))
    money={'credit_wei':credit,'balance_wei':balance*credit if balance is not None and credit is not None else None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':i(ch.get('market_fee_bps')),'seller_fixed':i(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for group,prefix in ((money,'money'),(fees,'fees')):
        for key,val in group.items():
            if val is None: errors.append(prefix+'.'+key+' unavailable')
    cat=raw.get('catalog'); rows=a(cat) if isinstance(cat,list) else a(d(cat).get('items')); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    for x in a(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=d(x.get('cert'))
            units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':i(x.get('cost')),'storage_cost':None,'available':None,'supplied_at':None,'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; due={'storage_due_credits':None,'forum_due_credits':None}; launch={'capital_credits':None,'acquired_units':None,'spent_credits':None}
    for group in (rules,due,launch):
        for key in group: errors.append(key+' unavailable')
    nxt=win.get('opens_at') if isinstance(win.get('opens_at'),int) and win.get('opens_at')>now else None
    if nxt is None: errors.append('next_supply_at unavailable or not future')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    demand=raw.get('demand'); signals=a(demand) if isinstance(demand,list) else a(d(demand).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(text,encoding='utf-8');(root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
