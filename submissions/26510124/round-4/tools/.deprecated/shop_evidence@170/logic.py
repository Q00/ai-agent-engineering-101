import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def N(x): return isinstance(x,int) and not isinstance(x,bool)
def find(x,names):
    if isinstance(x,dict):
        for n in names:
            if N(x.get(n)) and x[n]>=0:return x[n]
        for v in x.values():
            z=find(v,names)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,names)
            if z is not None:return z
    return None
def get(k,p,a=False):
    h={'Authorization':'Bearer '+k.token('shop')} if a else {}
    r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
        try:raw[n]=get(kit,p,a)
        except Exception as e:raw[n]={'error':str(e)};err.append(n+':'+str(e))
    chain=O(raw.get('chain'));inv=O(raw.get('inventory'));rest=O(raw.get('restock'))
    rpcraw={};rpc=chain.get('rpc')
    if isinstance(rpc,str):
        try:
            r=httpx.post(rpc,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpcraw=r.json()
        except Exception as e:rpcraw={'error':str(e)};err.append('rpc_balance:'+str(e))
    else:err.append('rpc:missing')
    raw['rpc_balance']=rpcraw
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    credit=chain.get('credit_wei') if N(chain.get('credit_wei')) and chain.get('credit_wei')>0 else None
    bal=None
    if N(inv.get('balance')) and credit is not None:bal=inv['balance']*credit
    else:
        h=O(rpcraw).get('result')
        if isinstance(h,str) and h.startswith('0x'):
            try:bal=int(h,16)
            except Exception:err.append('rpc_balance:invalid')
    cats={};c=raw.get('catalog');rows=c if isinstance(c,list) else L(O(c).get('items'))+L(O(c).get('catalog'))
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in L(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost',0) if N(x.get('storage_cost',0)) else None,'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    try:old=json.loads((root/'evidence.json').read_text())
    except Exception:old={}
    d=raw.get('demand');ss=d if isinstance(d,list) else L(O(d).get('signals'));signals=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    money={'credit_wei':credit,'balance_wei':bal,'gas_reserve_wei':find(raw,['gas_reserve_wei','reserved_gas_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei','outgoing_pending_wei'])}
    fees={'seller_bps':find(raw,['seller_bps','market_fee_bps']),'seller_fixed':find(raw,['seller_fixed','network_fee_credits']),'buyer_bps':find(raw,['buyer_bps','customer_fee_bps']),'buyer_fixed':find(raw,['buyer_fixed','buyer_network_fee_credits'])}
    due={'storage_due_credits':find(raw,['storage_due_credits','storage_due','unpaid_storage_credits']),'forum_due_credits':find(raw,['forum_due_credits','forum_due','unpaid_forum_credits'])}
    rules={'storage_per_day_bps':find(raw,['storage_per_day_bps','storage_bps','holding_cost_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds','hold_seconds'])}
    launch={'capital_credits':find(raw,['capital_credits','initial_capital_credits','start']),'acquired_units':find(raw,['acquired_units','total_acquired_units']),'spent_credits':find(raw,['spent_credits','total_spent_credits'])}
    ns=rest.get('opens_at') if N(rest.get('opens_at')) else (rest.get('next_supply_at') if N(rest.get('next_supply_at')) else None)
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':signals,'service':{'checked_at':now,'unresolved':sorted(set(err+['unverified:'+k for k,v in {**money,**fees,**due,**rules,**launch}.items() if v is None]))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
    for p in ('evidence.json','observed.json'):(root/p).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
