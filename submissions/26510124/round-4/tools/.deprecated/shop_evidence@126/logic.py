import json,time,httpx
from pathlib import Path

def nonneg(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None

def pos(x):
    return x if isinstance(x,int) and not isinstance(x,bool) and x>0 else None

def pick(d, keys, pred=nonneg):
    if not isinstance(d,dict): return None
    for k in keys:
        v=pred(d.get(k))
        if v is not None: return v
    return None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=headers,timeout=12); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+': '+str(e))
    rawdoc={'observed_at':now,'source':kit.market,'raw':raw}
    (root/'evidence_raw.json').write_text(json.dumps(rawdoc,ensure_ascii=False),encoding='utf-8')
    chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inv=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    rest=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    try: bal=json.loads((root/'balance.json').read_text())
    except Exception: bal={}
    credit=pos(chain.get('credit_wei')); balance=nonneg(bal.get('balance_wei'))
    money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':pick(inv,('gas_reserve_wei',)), 'pending_outgoing_wei':pick(inv,('pending_outgoing_wei',))}
    fees={'seller_bps':nonneg(chain.get('market_fee_bps')),'seller_fixed':nonneg(chain.get('network_fee_credits')),'buyer_bps':pick(chain,('buyer_bps','buyer_fee_bps')),'buyer_fixed':pick(chain,('buyer_fixed','buyer_fee_credits'))}
    for group,label in ((money,'money'),(fees,'fees')):
        for k,v in group.items():
            if v is None: errors.append(label+'.'+k+' unavailable')
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else (cat.get('items',[]) if isinstance(cat,dict) else [])
    dem=raw.get('demand'); signals=dem if isinstance(dem,list) else (dem.get('signals',dem.get('events',[])) if isinstance(dem,dict) else [])
    wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
    catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in (inv.get('units') if isinstance(inv.get('units'),list) else []):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=x.get('cert') if isinstance(x.get('cert'),dict) else {}
            units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nonneg(x.get('cost')),'storage_cost':nonneg(x.get('storage_cost')),'available':True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':pick(inv,('storage_per_day_bps',)),'goods_hold_seconds':pos(inv.get('goods_hold_seconds'))}
    due={'storage_due_credits':pick(inv,('storage_due_credits',)),'forum_due_credits':pick(inv,('forum_due_credits',))}
    launch={'capital_credits':pick(inv,('capital_credits','initial_capital_credits')),'acquired_units':pick(inv,('acquired_units','lifetime_acquired_units')),'spent_credits':pick(inv,('spent_credits','lifetime_spent_credits'))}
    for group in (rules,due,launch):
        for k,v in group.items():
            if v is None: errors.append(k+' unavailable')
    nxt=pos(rest.get('opens_at'))
    if nxt is None: errors.append('next_supply_at unavailable')
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales',[]),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}