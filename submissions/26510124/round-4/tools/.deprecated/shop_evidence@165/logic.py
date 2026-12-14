import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def I(x): return isinstance(x,int) and not isinstance(x,bool)
def seek(x,keys):
    if isinstance(x,dict):
        for k in keys:
            if k in x and I(x[k]): return x[k]
        for v in x.values():
            z=seek(v,keys)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=seek(v,keys)
            if z is not None:return z
    return None
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('supply_prices','/api/supply-prices',False)]
    for n,p,a in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(kit.market+p,headers=h,timeout=12);r.raise_for_status();raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)};err.append(n+': '+str(e))
    ch=O(raw.get('chain')); inv=O(raw.get('inventory')); rpc=ch.get('rpc')
    try:
        if not isinstance(rpc,str): raise ValueError('missing rpc')
        r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);r.raise_for_status();raw['rpc_balance']=r.json()
    except Exception as e: raw['rpc_balance']={'error':str(e)};err.append('rpc_balance: '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
    cw=ch.get('credit_wei') if I(ch.get('credit_wei')) and ch.get('credit_wei')>0 else None
    hx=O(raw.get('rpc_balance')).get('result'); chainbal=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None
    ib=inv.get('balance'); bal=(ib*cw if I(ib) and ib>=0 and cw else chainbal)
    money={'credit_wei':cw,'balance_wei':bal,'gas_reserve_wei':seek(raw,['gas_reserve_wei','gas_reserve','reserved_gas_wei']),'pending_outgoing_wei':seek(raw,['pending_outgoing_wei','pending_outgoing','outgoing_pending_wei'])}
    fees={'seller_bps':seek(raw,['seller_bps','market_fee_bps']),'seller_fixed':seek(raw,['seller_fixed','network_fee_credits']),'buyer_bps':seek(raw,['buyer_bps','customer_fee_bps']),'buyer_fixed':seek(raw,['buyer_fixed','buyer_network_fee_credits'])}
    if bal is None: err.append('money.balance_wei unavailable')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else L(O(c).get('items'))+L(O(c).get('catalog')); catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in L(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':seek(x,['storage_cost','accrued_storage_credits']),'available':x.get('available',True),'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    rest=O(raw.get('restock'));sp=O(raw.get('supply_prices')); nxt=next((v for v in [rest.get('opens_at'),rest.get('closes_at'),rest.get('next_supply_at'),sp.get('next_supply_at')] if I(v) and v>now),None)
    rules={'storage_per_day_bps':seek(raw,['storage_per_day_bps','storage_bps','holding_cost_bps','storage_rate_bps']),'goods_hold_seconds':seek(raw,['goods_hold_seconds','hold_seconds','storage_hold_seconds'])}
    due={'storage_due_credits':seek(raw,['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':seek(raw,['forum_due_credits','forum_due','unpaid_forum_credits'])}
    launch={'capital_credits':seek(raw,['capital_credits','initial_capital_credits','starting_capital_credits']),'acquired_units':seek(raw,['acquired_units','total_acquired_units','units_acquired']),'spent_credits':seek(raw,['spent_credits','total_spent_credits','supply_spent_credits'])}
    for g,n in [(money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')]:
        for k,v in g.items():
            if not I(v) or (k=='goods_hold_seconds' and v<1): err.append(n+'.'+k+' unavailable')
    if nxt is None: err.append('next_supply_at unavailable')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    d=raw.get('demand'); ss=d if isinstance(d,list) else L(O(d).get('signals')); sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch}
    text=json.dumps(ev,ensure_ascii=False,separators=(',',':'));(root/'evidence.json').write_text(text,encoding='utf8');(root/'observed.json').write_text(json.dumps({'compact':ev,'raw_file':'state/shop/evidence_raw.json'},ensure_ascii=False),encoding='utf8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}