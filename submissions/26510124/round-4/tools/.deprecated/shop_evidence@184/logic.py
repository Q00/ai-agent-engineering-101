import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def F(x,keys,lo=0):
    if isinstance(x,dict):
        for k in keys:
            v=N(x.get(k),lo)
            if v is not None:return v
        for v in x.values():
            z=F(v,keys,lo)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=F(v,keys,lo)
            if z is not None:return z
    return None
def req(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
    for name,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('prices','/api/supply-prices',0)]:
        try: raw[name]=req(kit,path,auth)
        except Exception as e: raw[name]={'error':str(e)};errors.append('http:'+name)
    chain=D(raw.get('chain')); inventory=D(raw.get('inventory')); window=D(raw.get('restock'))
    rpc={}
    try:
        q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
    except Exception as e: errors.append('rpc_balance:'+str(e))
    raw['rpc_balance']=rpc
    root.joinpath('evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    balance=None
    h=D(rpc).get('result')
    if isinstance(h,str) and h.startswith('0x'):
        try: balance=int(h,16)
        except Exception: errors.append('rpc_balance:invalid')
    else: errors.append('rpc_balance:unverified')
    money={'credit_wei':F(chain,['credit_wei'],1),'balance_wei':balance,'gas_reserve_wei':F(inventory,['gas_reserve_wei']),'pending_outgoing_wei':F(inventory,['pending_outgoing_wei'])}
    fees={'seller_bps':F(chain,['seller_bps','market_fee_bps']),'seller_fixed':F(chain,['seller_fixed','network_fee_credits']),'buyer_bps':F(raw,['buyer_bps']),'buyer_fixed':F(raw,['buyer_fixed'])}
    rules={'storage_per_day_bps':F(inventory,['storage_per_day_bps']),'goods_hold_seconds':F(inventory,['goods_hold_seconds'],1)}
    due={'storage_due_credits':F(inventory,['storage_due_credits']),'forum_due_credits':F(raw,['forum_due_credits'])}
    launch={'capital_credits':F(inventory,['capital_credits','initial_capital','start']),'acquired_units':F(inventory,['acquired_units']),'spent_credits':F(inventory,['spent_credits'])}
    for group in (money,fees,rules,due,launch):
        for key,value in group.items():
            if value is None: errors.append('unverified:'+key)
    candidates=[x for x in (window.get('opens_at'),window.get('closes_at'),window.get('next_supply_at')) if isinstance(x,int) and x>=now]
    next_supply=min(candidates) if candidates else None
    if next_supply is None: errors.append('next_supply_at:unverified')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'));catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in A(inventory.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':F(x,['storage_cost']),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    d=raw.get('demand'); signals=d if isinstance(d,list) else A(D(d).get('signals')); demand=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in signals if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    try: old=json.loads(root.joinpath('evidence.json').read_text())
    except Exception: old={}
    evidence={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':demand,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
    for filename in ('evidence.json','observed.json'): root.joinpath(filename).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
