import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def A(x): return x if isinstance(x,list) else []
def N(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def find(x,keys,lo=0):
    if isinstance(x,dict):
        for k in keys:
            v=N(x.get(k),lo)
            if v is not None:return v
        for v in x.values():
            z=find(v,keys,lo)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys,lo)
            if z is not None:return z
    return None
def vals(x,keys,lo=0):
    out=[]
    if isinstance(x,dict):
        for k,v in x.items():
            if k in keys:
                n=N(v,lo)
                if n is not None:out.append(n)
            out+=vals(v,keys,lo)
    elif isinstance(x,list):
        for v in x:out+=vals(v,keys,lo)
    return out
def get(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};err=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
        try:raw[n]=get(kit,p,a)
        except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
    ch=D(raw.get('chain'));inv=raw.get('inventory');rpc={}
    url=ch.get('rpc')
    if isinstance(url,str):
        try:
            q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
        except Exception as e:err.append('rpc_balance:'+str(e))
    else:err.append('rpc:missing')
    raw['rpc_balance']=rpc;(root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    bal=None;hx=D(rpc).get('result')
    if isinstance(hx,str) and hx.startswith('0x'):
        try:bal=int(hx,16)
        except Exception:err.append('rpc_balance:invalid')
    money={'credit_wei':find(ch,['credit_wei'],1),'balance_wei':bal,'gas_reserve_wei':find(raw,['gas_reserve_wei']),'pending_outgoing_wei':find(raw,['pending_outgoing_wei'])}
    fees={'seller_bps':find(ch,['seller_bps','market_fee_bps']),'seller_fixed':find(ch,['seller_fixed','network_fee_credits']),'buyer_bps':find(raw,['buyer_bps']),'buyer_fixed':find(raw,['buyer_fixed'])}
    rules={'storage_per_day_bps':find(raw,['storage_per_day_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds'],1)}
    due={'storage_due_credits':find(raw,['storage_due_credits']),'forum_due_credits':find(raw,['forum_due_credits'])}
    launch={'capital_credits':find(raw,['capital_credits','initial_capital','start']),'acquired_units':find(raw,['acquired_units']),'spent_credits':find(raw,['spent_credits'])}
    for g in (money,fees,rules,due,launch):
        for k,v in g.items():
            if v is None:err.append('unverified:'+k)
    candidates=vals(raw.get('restock'),['next_supply_at','opens_at','closes_at'],1);future=[x for x in candidates if x>=now];ns=min(future) if future else None
    if ns is None:err.append('next_supply_at:unverified')
    c=raw.get('catalog');rows=c if isinstance(c,list) else A(D(c).get('items'))+A(D(c).get('catalog'));cats={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in A(D(inv).get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':find(x,['storage_cost']),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    d=raw.get('demand');ss=d if isinstance(d,list) else A(D(d).get('signals'));ds=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    try:old=json.loads((root/'evidence.json').read_text())
    except Exception:old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]),'demand_signals':ds,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
