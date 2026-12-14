import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def arr(x): return x if isinstance(x,list) else []
def integer(x,minimum=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=minimum else None
def seek(x,keys,minimum=0):
    if isinstance(x,dict):
        for k in keys:
            v=integer(x.get(k),minimum)
            if v is not None:return v
        for v in x.values():
            z=seek(v,keys,minimum)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=seek(v,keys,minimum)
            if z is not None:return z
    return None
def request(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15); r.raise_for_status(); return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; problems=[]
    endpoints=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for name,path,auth in endpoints:
        try: raw[name]=request(kit,path,auth)
        except Exception as e: raw[name]={'error':str(e)};problems.append('http:'+name)
    chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rpc={}; rpcurl=chain.get('rpc')
    if isinstance(rpcurl,str):
        try:
            r=httpx.post(rpcurl,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json()
        except Exception as e: problems.append('rpc_balance:'+str(e))
    else: problems.append('rpc:missing')
    raw['rpc_balance']=rpc
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    credit=seek(chain,['credit_wei'],1); balance=None; hx=obj(rpc).get('result')
    if isinstance(hx,str) and hx.startswith('0x'):
        try: balance=int(hx,16)
        except Exception: problems.append('rpc_balance:invalid')
    money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':seek(raw,['gas_reserve_wei']),'pending_outgoing_wei':seek(raw,['pending_outgoing_wei'])}
    fees={'seller_bps':seek(chain,['seller_bps','market_fee_bps']),'seller_fixed':seek(chain,['seller_fixed','network_fee_credits']),'buyer_bps':seek(raw,['buyer_bps']),'buyer_fixed':seek(raw,['buyer_fixed'])}
    rules={'storage_per_day_bps':seek(raw,['storage_per_day_bps']),'goods_hold_seconds':seek(raw,['goods_hold_seconds'],1)}
    due={'storage_due_credits':seek(raw,['storage_due_credits']),'forum_due_credits':seek(raw,['forum_due_credits'])}
    launch={'capital_credits':seek(inv,['capital_credits','start']),'acquired_units':seek(inv,['acquired_units']),'spent_credits':seek(inv,['spent_credits'])}
    for group in (money,fees,rules,due,launch):
        for k,v in group.items():
            if v is None: problems.append('unverified:'+k)
    c=raw.get('catalog'); rows=c if isinstance(c,list) else arr(obj(c).get('items'))+arr(obj(c).get('catalog')); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in arr(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':obj(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    d=raw.get('demand'); signals=d if isinstance(d,list) else arr(obj(d).get('signals')); ds=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in signals if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    ns=seek(raw,['next_supply_at']);
    if ns is None: problems.append('next_supply_at:unverified')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':ds,'service':{'checked_at':now,'unresolved':sorted(set(problems))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}
