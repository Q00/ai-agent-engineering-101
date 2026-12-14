import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def arr(x): return x if isinstance(x,list) else []
def integer(x,nonnegative=False): return isinstance(x,int) and not isinstance(x,bool) and (not nonnegative or x>=0)
def getnum(d,names):
    d=obj(d)
    for n in names:
        if integer(d.get(n),True): return d[n]
    return None
def request(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15)
    r.raise_for_status()
    return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    raw={}; errors=[]
    for name,path,auth in specs:
        try: raw[name]=request(kit,path,auth)
        except Exception as e: raw[name]={'error':str(e)}; errors.append(name+':'+str(e))
    chain=obj(raw.get('chain')); rpc=chain.get('rpc'); rpcraw={}
    if isinstance(rpc,str):
        try:
            rr=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); rr.raise_for_status(); rpcraw=rr.json()
        except Exception as e: rpcraw={'error':str(e)}; errors.append('rpc_balance:'+str(e))
    else: errors.append('rpc:missing')
    raw['rpc_balance']=rpcraw
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    hx=obj(rpcraw).get('result'); balance=None
    if isinstance(hx,str) and hx.startswith('0x'):
        try: balance=int(hx,16)
        except Exception: errors.append('rpc_balance:invalid')
    credit=chain.get('credit_wei') if integer(chain.get('credit_wei'),True) and chain.get('credit_wei')>0 else None
    inv=obj(raw.get('inventory')); catalog={}
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else arr(obj(cr).get('items'))+arr(obj(cr).get('catalog'))
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in arr(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':obj(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    rest=obj(raw.get('restock')); sp=obj(raw.get('supply_prices')); next_supply=rest.get('opens_at') if integer(rest.get('opens_at'),True) else None
    demand=raw.get('demand'); sig= demand if isinstance(demand,list) else arr(obj(demand).get('signals'))
    signals=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in sig if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    money={'credit_wei':credit,'balance_wei':balance,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':chain.get('market_fee_bps') if integer(chain.get('market_fee_bps'),True) else None,'seller_fixed':chain.get('network_fee_credits') if integer(chain.get('network_fee_credits'),True) else None,'buyer_bps':None,'buyer_fixed':None}
    evidence={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':None,'forum_due_credits':None,'rules':{'storage_per_day_bps':None,'goods_hold_seconds':None},'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':{'capital_credits':None,'acquired_units':None,'spent_credits':None},'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
    (root/'evidence.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    (root/'observed.json').write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':errors,'units':len(units),'catalog':len(catalog)}
