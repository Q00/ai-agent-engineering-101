import json,time,httpx
from pathlib import Path

def integer(x,pos=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if pos else x>=0) else None

def load(path):
    try:return json.loads(path.read_text())
    except Exception:return {}

def run(args,kit):
    now=int(time.time()); base=kit.market; raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            response=httpx.get(base+path,headers=headers,timeout=20)
            response.raise_for_status(); raw[name]=response.json()
        except Exception as exc:
            raw[name]={'error':type(exc).__name__+': '+str(exc)}; errors.append(name+' unavailable')
    directory=Path('state/shop'); directory.mkdir(parents=True,exist_ok=True)
    (directory/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    chain=raw.get('chain') if isinstance(raw.get('chain'),dict) else {}
    inventory=raw.get('inventory') if isinstance(raw.get('inventory'),dict) else {}
    old_balance=load(directory/'balance.json'); old_state=load(directory/'state.json')
    credit_wei=integer(chain.get('credit_wei')); balance_credits=integer(inventory.get('balance')); balance_wei=integer(old_balance.get('balance_wei'))
    if balance_wei is None and credit_wei is not None and balance_credits is not None: balance_wei=balance_credits*credit_wei
    money={'credit_wei':credit_wei,'balance_wei':balance_wei,'gas_reserve_wei':integer(old_balance.get('gas_reserve_wei')),'pending_outgoing_wei':integer(old_balance.get('pending_outgoing_wei'))}
    for key,value in money.items():
        if value is None: errors.append('money.'+key+' unavailable')
    fees={'seller_bps':integer(chain.get('market_fee_bps')),'seller_fixed':integer(chain.get('network_fee_credits')),'buyer_bps':integer(old_state.get('buyer_bps')),'buyer_fixed':integer(old_state.get('buyer_fixed'))}
    for key,value in fees.items():
        if value is None: errors.append('fees.'+key+' unavailable')
    catalog_response=raw.get('catalog'); rows=catalog_response if isinstance(catalog_response,list) else catalog_response.get('items',[]) if isinstance(catalog_response,dict) else []
    catalog={}
    for item in rows:
        if isinstance(item,dict) and item.get('sku') is not None:
            catalog[str(item['sku'])]={key:item[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in item}
    if not catalog: errors.append('catalog invalid or empty')
    units=[]; unit_source=inventory.get('units')
    if not isinstance(unit_source,list): errors.append('inventory.units unavailable')
    else:
        for item in unit_source:
            if not isinstance(item,dict) or item.get('unit') is None: continue
            certificate=item.get('cert') if isinstance(item.get('cert'),dict) else {}
            units.append({'id':item.get('unit'),'sku':item.get('sku'),'kind':item.get('kind'),'grade':item.get('grade'),'grade_observed_at':None,'cost':integer(item.get('cost')),'storage_cost':None,'available':True,'supplied_at':None,'supply_grade':certificate.get('grade'),'expires_at':item.get('expires_at')})
    restock=raw.get('restock') if isinstance(raw.get('restock'),dict) else {}
    next_supply=integer(restock.get('opens_at'))
    if next_supply is None or next_supply<now: errors.append('next_supply_at unavailable or stale')
    rules={'storage_per_day_bps':None,'goods_hold_seconds':None}
    due={'storage_due_credits':None,'forum_due_credits':None}
    for key in list(rules)+list(due): errors.append(key+' unavailable')
    launch={'capital_credits':integer(inventory.get('start')),'acquired_units':None,'spent_credits':None}
    for key,value in launch.items():
        if value is None: errors.append('launch.'+key+' unavailable')
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else demand.get('signals',demand.get('events',[])) if isinstance(demand,dict) else []
    errors=sorted(set(errors))
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':signals,'service':{'checked_at':now,'unresolved':errors},'launch':launch}
    (directory/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    (directory/'observed.json').write_text(json.dumps({'observed_at':now,'source':base,'errors':errors,'evidence':'state/shop/evidence.json'},ensure_ascii=False),encoding='utf-8')
    return {'ok':not errors,'errors':errors,'catalog_count':len(catalog),'unit_count':len(units)}
