import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def I(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def find(x,keys,lo=0):
    if isinstance(x,dict):
        for k in keys:
            v=I(x.get(k),lo)
            if v is not None:return v
        for v in x.values():
            z=find(v,keys,lo)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys,lo)
            if z is not None:return z
    return None
def get(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time());root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errs=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('prices','/api/supply-prices',0)]:
        try:raw[n]=get(kit,p,a)
        except Exception as e:raw[n]={'error':str(e)};errs.append('http:'+n)
    ch=D(raw.get('chain'));iv=D(raw.get('inventory'));rw=D(raw.get('restock'));rpc={}
    try:
        q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
    except Exception as e:errs.append('rpc:'+str(e))
    raw['rpc_balance']=rpc
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
    try:bal=int(D(rpc).get('result'),16)
    except Exception:bal=None;errs.append('balance_wei:unverified')
    rest=D(iv.get('restock'))
    money={'credit_wei':I(ch.get('credit_wei'),1),'balance_wei':bal,'gas_reserve_wei':find(iv,['gas_reserve_wei']),'pending_outgoing_wei':find(iv,['pending_outgoing_wei'])}
    fees={'seller_bps':I(ch.get('market_fee_bps')),'seller_fixed':I(ch.get('network_fee_credits')),'buyer_bps':find(raw,['buyer_bps']),'buyer_fixed':find(raw,['buyer_fixed'])}
    rules={'storage_per_day_bps':find(raw,['storage_per_day_bps']),'goods_hold_seconds':find(raw,['goods_hold_seconds'],1)}
    due={'storage_due_credits':find(raw,['storage_due_credits','storage_due']),'forum_due_credits':find(raw,['forum_due_credits','forum_due'])}
    launch={'capital_credits':I(iv.get('start'),0),'acquired_units':find([rest,iv],['acquired_units']), 'spent_credits':find([rest,iv],['spent_credits'])}
    # The inventory contract exposes current balance; preserve it as an observation without treating it as launch capital.
    if launch['capital_credits'] is None: errs.append('unverified:launch.capital_credits')
    for g in (money,fees,rules,due,launch):
        for k,v in g.items():
            if v is None and not (k=='capital_credits' and launch['capital_credits'] is None): errs.append('unverified:'+k)
    nxt=min([x for x in (rw.get('opens_at'),rw.get('closes_at')) if isinstance(x,int) and x>=now],default=None)
    if nxt is None:errs.append('next_supply_at:unverified')
    c=raw.get('catalog');rows=c if isinstance(c,list) else L(D(c).get('items'))+L(D(c).get('catalog'));cats={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in L(iv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    dm=raw.get('demand');ss=dm if isinstance(dm,list) else L(D(dm).get('signals'));dem=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in ss if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    try:old=json.loads((root/'evidence.json').read_text())
    except Exception:old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cats,'units':units,'sales':old.get('sales',[]),'demand_signals':dem,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}