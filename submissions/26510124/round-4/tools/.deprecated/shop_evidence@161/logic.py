import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def arr(x): return x if isinstance(x,list) else []
def pos(x): return isinstance(x,int) and not isinstance(x,bool) and x>0
def nonneg(x): return isinstance(x,int) and not isinstance(x,bool) and x>=0
def find(x,keys):
    if isinstance(x,dict):
        for k in keys:
            if k in x and (nonneg(x[k]) or isinstance(x[k],str)):
                return x[k]
        for v in x.values():
            z=find(v,keys)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys)
            if z is not None:return z
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for n,p,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+p,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)};errors.append(n+': '+str(e))
    ch=obj(raw.get('chain'));rpc=ch.get('rpc')
    if isinstance(rpc,str):
        try:
            r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
        except Exception as e:raw['rpc_balance']={'error':str(e)};errors.append('rpc_balance: '+str(e))
    else: raw['rpc_balance']={'error':'missing rpc'};errors.append('rpc_balance: missing rpc')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
    rb=obj(raw.get('rpc_balance'));hx=rb.get('result');chainwei=ch.get('credit_wei');balwei=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
    inv=obj(raw.get('inventory'));bal=inv.get('balance');money={'credit_wei':chainwei if pos(chainwei) else None,'balance_wei':balwei,'gas_reserve_wei':find(raw,['gas_reserve_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei'])}
    fees={k:find(raw,[k]) for k in ('seller_bps','seller_fixed','buyer_bps','buyer_fixed')}
    cat=raw.get('catalog'); rows=cat if isinstance(cat,list) else arr(obj(cat).get('items'))+arr(obj(cat).get('catalog'));catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]=x
    units=[]
    for x in arr(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=obj(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':find(x,['storage_cost','accrued_storage_credits']),'available':x.get('available',True),'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    rest=obj(raw.get('restock'));sp=obj(raw.get('supply_prices')); candidates=[rest.get('next_supply_at'),rest.get('opens_at'),rest.get('closes_at'),sp.get('next_supply_at')]; nxt=next((v for v in candidates if isinstance(v,int) and v>now),None)
    rules={'storage_per_day_bps':find(raw,['storage_per_day_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds'])}
    due={'storage_due_credits':find(raw,['storage_due_credits','storage_due']),'forum_due_credits':find(raw,['forum_due_credits','forum_due'])}
    launch={'capital_credits':find(inv,['capital_credits','initial_capital_credits']),'acquired_units':find(inv,['acquired_units','total_acquired_units']),'spent_credits':find(inv,['spent_credits','total_spent_credits'])}
    for group,name in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
        for k,v in group.items():
            if not nonneg(v) or (k=='goods_hold_seconds' and not pos(v)): errors.append(name+'.'+k+' unavailable')
    if nxt is None: errors.append('next_supply_at unavailable')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    dm=raw.get('demand');signals=dm if isinstance(dm,list) else arr(obj(dm).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(text,encoding='utf8');(root/'observed.json').write_text(text,encoding='utf8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}