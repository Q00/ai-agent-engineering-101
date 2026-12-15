import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x): return isinstance(x,int) and not isinstance(x,bool) and x>=0
def P(x): return N(x) and x>0
def find(x,ks):
    if isinstance(x,dict):
        for k in ks:
            if N(x.get(k)): return x[k]
        for v in x.values():
            z=find(v,ks)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,ks)
            if z is not None:return z
    return None
def get(path,auth,kit):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=12);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
        try: raw[n]=get(p,a,kit)
        except Exception as e: raw[n]={'error':str(e)};errs.append(n+': '+str(e))
    ch=O(raw.get('chain'));rpc=ch.get('rpc')
    try:
        if not isinstance(rpc,str): raise ValueError('missing rpc')
        q=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=12);q.raise_for_status();raw['rpc_balance']=q.json()
    except Exception as e:raw['rpc_balance']={'error':str(e)};errs.append('rpc_balance: '+str(e))
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
    inv=O(raw.get('inventory'));hx=O(raw.get('rpc_balance')).get('result');onchain=int(hx,16) if isinstance(hx,str) and hx.startswith('0x') else None;cw=ch.get('credit_wei') if P(ch.get('credit_wei')) else None
    money={'credit_wei':cw,'balance_wei':onchain,'gas_reserve_wei':find(raw,['gas_reserve_wei','gas_reserve','reserved_gas_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei','pending_outgoing','outgoing_pending_wei'])}
    if isinstance(inv.get('balance'),int) and cw is not None: money['balance_wei']=inv['balance']*cw
    if money['balance_wei'] is None: errs.append('money.balance_wei unavailable')
    fees={'seller_bps':find(raw,['seller_bps','market_fee_bps']),'seller_fixed':find(raw,['seller_fixed','network_fee_credits']),'buyer_bps':find(raw,['buyer_bps']),'buyer_fixed':find(raw,['buyer_fixed'])}
    c=raw.get('catalog');rows=c if isinstance(c,list) else L(O(c).get('items'))+L(O(c).get('catalog'));catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in L(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':find(x,['storage_cost','accrued_storage_credits']),'available':x.get('available',True),'supplied_at':x.get('supplied_at',x.get('acquired_at')),'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    rest=O(raw.get('restock'));sp=O(raw.get('supply_prices'));nxt=next((v for v in (rest.get('opens_at'),rest.get('closes_at'),rest.get('next_supply_at'),sp.get('next_supply_at')) if isinstance(v,int) and v>now),None)
    rules={'storage_per_day_bps':find(raw,['storage_per_day_bps','storage_bps','holding_cost_bps','storage_rate_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds','hold_seconds','storage_hold_seconds'])}
    due={'storage_due_credits':find(raw,['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':find(raw,['forum_due_credits','forum_due','unpaid_forum_credits'])}
    launch={'capital_credits':find(inv,['capital_credits','initial_capital_credits','starting_capital_credits']),'acquired_units':find(inv,['acquired_units','total_acquired_units','units_acquired']),'spent_credits':find(inv,['spent_credits','total_spent_credits','supply_spent_credits'])}
    for g,n in ((money,'money'),(fees,'fees'),(rules,'rules'),(due,'due'),(launch,'launch')):
        for k,v in g.items():
            if not N(v) or (k=='goods_hold_seconds' and not P(v)): errs.append(n+'.'+k+' unavailable')
    if nxt is None: errs.append('next_supply_at unavailable')
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    d=raw.get('demand');ss=d if isinstance(d,list) else L(O(d).get('signals'));sig=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    ev={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,'storage_due_credits':due['storage_due_credits'],'forum_due_credits':due['forum_due_credits'],'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch}
    (root/'evidence.json').write_text(json.dumps(ev,ensure_ascii=False,separators=(',',':')),encoding='utf8');(root/'observed.json').write_text(json.dumps({'compact':ev,'raw_file':'state/shop/evidence_raw.json'},ensure_ascii=False),encoding='utf8')
    return {'status':'ok','errors':ev['service']['unresolved'],'units':len(units),'catalog':len(catalog)}