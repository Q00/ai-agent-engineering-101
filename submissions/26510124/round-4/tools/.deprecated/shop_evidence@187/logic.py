import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def a(x): return x if isinstance(x,list) else []
def integer(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def first(objs,keys,lo=0):
    for o in objs:
        if isinstance(o,dict):
            for k in keys:
                v=integer(o.get(k),lo)
                if v is not None:return v
    return None
def get(kit,path,auth=False):
    h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
    r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True);raw={};errors=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True),('prices','/api/supply-prices',False)]
    for name,path,auth in specs:
        try: raw[name]=get(kit,path,auth)
        except Exception as e: raw[name]={'error':str(e)};errors.append('http:'+name)
    ch=d(raw.get('chain')); inv=d(raw.get('inventory')); win=d(raw.get('restock')); rpc={}
    try:
        r=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);r.raise_for_status();rpc=r.json()
    except Exception as e: errors.append('rpc:'+str(e))
    raw['rpc_balance']=rpc
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf8')
    bal=None
    try: bal=int(d(rpc).get('result'),16)
    except Exception: errors.append('balance_wei:unverified')
    rest=d(inv.get('restock')); cert=d(inv.get('restock_rules'))
    money={'credit_wei':integer(ch.get('credit_wei'),1),'balance_wei':bal,'gas_reserve_wei':first([inv,rest],['gas_reserve_wei']),'pending_outgoing_wei':first([inv,rest],['pending_outgoing_wei'])}
    fees={'seller_bps':integer(ch.get('market_fee_bps')),'seller_fixed':integer(ch.get('network_fee_credits')),'buyer_bps':first([ch,inv,raw.get('prices')],['buyer_bps']),'buyer_fixed':first([ch,inv,raw.get('prices')],['buyer_fixed'])}
    rules={'storage_per_day_bps':first([rest,cert,inv],['storage_per_day_bps']),'goods_hold_seconds':first([rest,cert,inv],['goods_hold_seconds'],1)}
    due={'storage_due_credits':first([rest,inv],['storage_due_credits','storage_due']),'forum_due_credits':first([d(raw.get('forum')),inv],['forum_due_credits','forum_due'])}
    launch={'capital_credits':integer(inv.get('start')),'acquired_units':first([rest,inv],['acquired_units']),'spent_credits':first([rest,inv],['spent_credits'])}
    for group in (money,fees,rules,due,launch):
        for k,v in group.items():
            if v is None: errors.append('unverified:'+k)
    times=[x for x in (win.get('opens_at'),win.get('closes_at')) if isinstance(x,int) and x>=now]
    nxt=min(times) if times else None
    if nxt is None: errors.append('next_supply_at:unverified')
    cr=raw.get('catalog'); rows=cr if isinstance(cr,list) else a(d(cr).get('items'))+a(d(cr).get('catalog')); cats={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in a(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':d(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    dm=raw.get('demand'); signals=dm if isinstance(dm,list) else a(d(dm).get('signals')); demand=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in signals if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':cats,'units':units,'sales':old.get('sales',[]),'demand_signals':demand,'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
    for fn in ('evidence.json','observed.json'):(root/fn).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}