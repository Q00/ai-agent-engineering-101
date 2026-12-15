import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except Exception: return None

def run(args,kit):
    now=int(time.time())
    root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            response=httpx.get(kit.market+path,headers=headers,timeout=15)
            response.raise_for_status(); raw[name]=response.json()
        except Exception as exc:
            raw[name]={'error':str(exc)}; errors.append('http:'+name)
    chain=D(raw.get('chain')); inventory=D(raw.get('inventory')); restock=D(raw.get('restock'))
    rpc={}; balance=None
    try:
        response=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15)
        response.raise_for_status(); rpc=response.json(); balance=N(D(rpc).get('result'))
    except Exception as exc:
        errors.append('rpc:'+str(exc))
    if balance is None: errors.append('balance_wei:unverified')
    money={'credit_wei':N(chain.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':N(inventory.get('gas_reserve_wei')),'pending_outgoing_wei':N(inventory.get('pending_outgoing_wei'))}
    fees={'seller_bps':N(chain.get('market_fee_bps')),'seller_fixed':N(chain.get('network_fee_credits')),'buyer_bps':N(inventory.get('buyer_bps')),'buyer_fixed':N(inventory.get('buyer_fixed'))}
    rules={'storage_per_day_bps':N(inventory.get('storage_per_day_bps')),'goods_hold_seconds':N(inventory.get('goods_hold_seconds'))}
    forum=D(raw.get('forum'))
    due={'storage_due_credits':N(inventory.get('storage_due_credits')),'forum_due_credits':N(forum.get('forum_due_credits'))}
    launch={'capital_credits':N(inventory.get('start')),'acquired_units':N(inventory.get('acquired_units')),'spent_credits':N(inventory.get('spent_credits'))}
    for group in (money,fees,rules,due,launch):
        for key,value in group.items():
            if value is None or (key=='goods_hold_seconds' and value<1): errors.append('unverified:'+key)
    next_supply=None
    for key in ('opens_at','next_supply_at'):
        value=N(restock.get(key))
        if value is not None and value>=now:
            next_supply=value; break
    if next_supply is None: errors.append('next_supply_at:unverified')
    demand=raw.get('demand')
    signals=demand if isinstance(demand,list) else L(D(demand).get('signals'))
    wanted={str(x.get('sku')) for x in signals if isinstance(x,dict) and x.get('sku') is not None}
    units=[]
    for item in L(inventory.get('units')):
        if not isinstance(item,dict) or item.get('unit') is None: continue
        if item.get('sku') is not None: wanted.add(str(item['sku']))
        cert=D(item.get('cert'))
        units.append({'id':item.get('unit'),'sku':item.get('sku'),'kind':item.get('kind'),'grade':item.get('grade'),'grade_observed_at':now,'cost':item.get('cost'),'storage_cost':item.get('storage_cost'),'available':item.get('available',True),'supplied_at':item.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':item.get('expires_at')})
    catalog_raw=raw.get('catalog')
    rows=catalog_raw if isinstance(catalog_raw,list) else L(D(catalog_raw).get('items'))
    catalog={}
    for item in rows:
        if isinstance(item,dict) and item.get('sku') is not None and (not wanted or str(item['sku']) in wanted):
            catalog[str(item['sku'])]={key:item[key] for key in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if key in item}
    evidence={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':[],'demand_signals':[x for x in signals if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':{}}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf-8')
    for filename in ('evidence.json','observed.json'):
        (root/filename).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}