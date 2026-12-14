import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def I(x,p=False): return isinstance(x,int) and not isinstance(x,bool) and (x>0 if p else x>=0)
def F(x,names,p=False):
    if isinstance(x,dict):
        for k in names:
            if I(x.get(k),p): return x[k]
        for v in x.values():
            z=F(v,names,p)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=F(v,names,p)
            if z is not None:return z
    return None
def run(args,kit):
    now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
    for name,path,secure in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if secure else {}
            r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();raw[name]=r.json()
        except Exception as e:raw[name]={'error':str(e)};errs.append(name+': '+str(e))
    ch=D(raw.get('chain'))
    try:
        r=httpx.post(ch.get('rpc'),json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
    except Exception as e:raw['rpc_balance']={'error':str(e)};errs.append('rpc_balance: '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
    inv=D(raw.get('inventory'));rb=D(raw.get('rpc_balance'));hx=rb.get('result');onchain=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None;cw=F(ch,['credit_wei'],True);ib=F(inv,['balance'])
    money={'credit_wei':cw,'balance_wei':ib*cw if I(ib) and cw is not None else onchain,'gas_reserve_wei':F(raw,['gas_reserve_wei']),'pending_outgoing_wei':F(raw,['pending_outgoing_wei'])}
    fees={'seller_bps':F(raw,['seller_bps','market_fee_bps']),'seller_fixed':F(raw,['seller_fixed','network_fee_credits']),'buyer_bps':F(raw,['buyer_bps']),'buyer_fixed':F(raw,['buyer_fixed'])}
    c=raw.get('catalog');rows=A(c) if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'));catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds','list_price') if k in x}
    units=[]
    for x in A(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:
            cert=D(x.get('cert'));units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost') if I(x.get('cost')) else None,'storage_cost':F(x,['storage_cost','accrued_storage_credits']),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list):errs.append('inventory.units unavailable')
    rules={'storage_per_day_bps':F(raw,['storage_per_day_bps']),'goods_hold_seconds':F(raw,['goods_hold_seconds'],True)};due={'storage_due_credits':F(raw,['storage_due_credits','storage_due']),'forum_due_credits':F(raw,['forum_due_credits','forum_due'])};launch={'capital_credits':F(inv,['capital_credits']),'acquired_units':F(inv,['acquired_units']),'spent_credits':F(inv,['spent_credits'])}
    rest=D(raw.get('restock'));sp=D(raw.get('supply_prices'));nxt=next((v for v in (rest.get('next_supply_at'),rest.get('opens_at'),rest.get('closes_at'),sp.get('next_supply_at')) if I(v,True)),None)
    for g,n in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
        for k,v in g.items():
            if v is None:errs.append(n+'.'+k+' unavailable')
    if nxt is None:errs.append('next_supply_at unavailable')
    try:old=json.loads((root/'evidence.json').read_text())
    except Exception:old={}
    dm=raw.get('demand');sig=A(dm) if isinstance(dm,list) else A(D(dm).get('signals'))
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(text,encoding='utf8');(root/'observed.json').write_text(text,encoding='utf8');return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}