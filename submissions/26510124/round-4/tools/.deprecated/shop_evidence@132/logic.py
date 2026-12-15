import json,time,httpx
from pathlib import Path

def integer(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>0 if positive else x>=0) else None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            response=httpx.get(kit.market+path,headers=headers,timeout=12)
            response.raise_for_status(); raw[name]=response.json()
        except Exception as exc:
            raw[name]={'error':str(exc)}; errors.append(name+': '+str(exc))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inventory=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    restock=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    try: previous=json.loads((root/'evidence.json').read_text())
    except Exception: previous={}
    try: balance_file=json.loads((root/'balance.json').read_text())
    except Exception: balance_file={}
    credit_wei=integer(chain.get('credit_wei'),True)
    balance_wei=integer(balance_file.get('balance_wei'))
    balance_credits=integer(inventory.get('balance'))
    if balance_wei is None and balance_credits is not None and credit_wei is not None:
        balance_wei=balance_credits*credit_wei
    money={'credit_wei':credit_wei,'balance_wei':balance_wei,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':integer(chain.get('market_fee_bps')),'seller_fixed':integer(chain.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for group,label in ((money,'money'),(fees,'fees')):
        for key,value in group.items():
            if value is None: errors.append(label+'.'+key+' unavailable')
    catalog_response=raw.get('catalog'); rows=catalog_response if isinstance(catalog_response,list) else (catalog_response.get('items',[]) if isinstance(catalog_response,dict) else [])
    demand_response=raw.get('demand'); signals=demand_response if isinstance(demand_response,list) else (demand_response.get('signals',demand_response.get('events',[])) if isinstance(demand_response,dict) else [])
    wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
    catalog={}
    for item in rows:
        if isinstance(item,dict) and item.get('sku') is not None and (not wanted or str(item['sku']) in wanted):
            catalog[str(item['sku'])]={key:item[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if key in item}
    units=[]
    for item in inventory.get('units',[]) if isinstance(inventory.get('units'),list) else []:
        if isinstance(item,dict) and item.get('unit') is not None:
            cert=item.get('cert') if isinstance(item.get('cert'),dict) else {}
            units.append({'id':item['unit'],'sku':item.get('sku'),'kind':item.get('kind'),'grade':item.get('grade'),'grade_observed_at':now,'cost':integer(item.get('cost')),'storage_cost':None,'available':True,'supplied_at':item.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':item.get('expires_at')})
    if not isinstance(inventory.get('units'),list): errors.append('inventory.units unavailable')
    restock_state=inventory.get('restock') if isinstance(inventory.get('restock'),dict) else {}
    rules={'storage_per_day_bps':integer(restock_state.get('storage_per_day_bps')),'goods_hold_seconds':integer(restock_state.get('goods_hold_seconds'),True)}
    due={'storage_due_credits':integer(restock_state.get('storage_due_credits')),'forum_due_credits':None}
    launch={'capital_credits':integer(inventory.get('start')),'acquired_units':None,'spent_credits':None}
    for group in (rules,due,launch):
        for key,value in group.items():
            if value is None: errors.append(key+' unavailable')
    opens=integer(restock.get('opens_at'),True); closes=integer(restock.get('closes_at'),True)
    next_supply_at=opens if opens is not None and opens>now else (closes if closes is not None and closes>now else None)
    if next_supply_at is None: errors.append('next_supply_at unavailable or not future')
    event={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':next_supply_at,'catalog':catalog,'units':units,'sales':previous.get('sales',[]) if isinstance(previous.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(event,ensure_ascii=False,separators=(',',':'))
    (root/'evidence.json').write_text(text,encoding='utf-8'); (root/'observed.json').write_text(text,encoding='utf-8')
    return {'status':'ok','errors':event['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}