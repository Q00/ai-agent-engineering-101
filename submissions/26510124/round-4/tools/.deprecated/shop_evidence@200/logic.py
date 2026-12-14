import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def ls(x): return x if isinstance(x,list) else []
def find(x,keys):
    if isinstance(x,dict):
        for k in keys:
            if k in x and x[k] is not None:return x[k]
        for v in x.values():
            z=find(v,keys)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys)
            if z is not None:return z
    return None
def integer(x,positive=False):
    try:
        if isinstance(x,bool) or x is None:return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if (v>0 if positive else v>=0) else None
    except:return None
def val(x,keys,positive=False):return integer(find(x,keys),positive)
def first(*xs):
    for x in xs:
        if x is not None:return x
    return None
def get(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    for name,path,auth in [('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]:
        try: raw[name]=get(kit,path,auth)
        except Exception as e: raw[name]={'error':str(e)};errors.append('http:'+name)
    chain=d(raw['chain']); inv=raw['inventory']; rest=raw['restock']; forum=raw['forum']
    rpc={}; bal=None
    try:
        q=httpx.post(chain['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=integer(d(rpc).get('result'))
    except Exception as e: errors.append('rpc:'+str(e))
    if bal is None:errors.append('balance_wei:unverified')
    money={'credit_wei':val(chain,['credit_wei'],True),'balance_wei':bal,'gas_reserve_wei':first(val(inv,['gas_reserve_wei']),val(chain,['gas_reserve_wei'])),'pending_outgoing_wei':first(val(inv,['pending_outgoing_wei']),val(chain,['pending_outgoing_wei']))}
    fees={'seller_bps':val(chain,['market_fee_bps']),'seller_fixed':val(chain,['network_fee_credits']),'buyer_bps':first(val(inv,['buyer_bps']),val(chain,['buyer_bps','buyer_fee_bps'])),'buyer_fixed':first(val(inv,['buyer_fixed']),val(chain,['buyer_fixed','buyer_fee_credits']))}
    rules={'storage_per_day_bps':first(val(inv,['storage_per_day_bps','storage_bps']),val(rest,['storage_per_day_bps','storage_bps'])),'goods_hold_seconds':first(val(inv,['goods_hold_seconds','hold_seconds']),val(rest,['goods_hold_seconds','hold_seconds']))}
    due={'storage_due_credits':first(val(inv,['storage_due_credits','storage_due']),val(rest,['storage_due_credits','storage_due'])),'forum_due_credits':first(val(inv,['forum_due_credits','forum_due']),val(forum,['due_credits','forum_due_credits']))}
    launch={'capital_credits':val(inv,['capital_credits','start']),'acquired_units':val(inv,['acquired_units','acquired']),'spent_credits':val(inv,['spent_credits','spent'])}
    for group in (money,fees,rules,due,launch):
        for k,v in group.items():
            if v is None:errors.append('unverified:'+k)
    nxt=val(rest,['next_supply_at','opens_at'])
    if nxt is None:errors.append('next_supply_at:unverified')
    cat=raw['catalog']; rows=cat if isinstance(cat,list) else ls(d(cat).get('items'))
    dm=raw['demand']; sig=dm if isinstance(dm,list) else ls(d(dm).get('signals'))
    units=[]
    for x in ls(d(inv).get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    wanted={str(x.get('sku')) for x in sig+units if isinstance(x,dict) and x.get('sku') is not None}; catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
        if len(catalog)>=96:break
    try:old=json.loads((root/'evidence.json').read_text())
    except:old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}