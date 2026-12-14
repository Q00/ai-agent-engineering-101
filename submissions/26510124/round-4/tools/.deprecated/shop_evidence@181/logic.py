import json,time,httpx
from pathlib import Path

def O(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def I(x,lo=0): return x if isinstance(x,int) and not isinstance(x,bool) and x>=lo else None
def direct(x,ks,lo=0):
    if not isinstance(x,dict): return None
    for k in ks:
        v=I(x.get(k),lo)
        if v is not None:return v
    return None
def get(k,p,a=False):
    h={'Authorization':'Bearer '+k.token('shop')} if a else {}
    r=httpx.get(k.market+p,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1),('supply_prices','/api/supply-prices',0)]:
        try: raw[n]=get(kit,p,a)
        except Exception as e: raw[n]={'error':str(e)};errs.append('http:'+n)
    ch=O(raw.get('chain')); inv=O(raw.get('inventory')); win=O(raw.get('restock'))
    rpc={}; url=ch.get('rpc')
    if not isinstance(url,str): errs.append('rpc:missing')
    else:
        try:
            q=httpx.post(url,json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json()
        except Exception as e: errs.append('rpc_balance:'+str(e))
    raw['rpc_balance']=rpc
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw},ensure_ascii=False),encoding='utf-8')
    cw=direct(ch,['credit_wei'],1); balance=None; hx=O(rpc).get('result')
    if isinstance(hx,str) and hx.startswith('0x'):
        try: balance=int(hx,16)
        except Exception: errs.append('rpc_balance:invalid')
    money={'credit_wei':cw,'balance_wei':balance,'gas_reserve_wei':direct(inv,['gas_reserve_wei']),'pending_outgoing_wei':direct(inv,['pending_outgoing_wei'])}
    fees={'seller_bps':direct(ch,['seller_bps','market_fee_bps']),'seller_fixed':direct(ch,['seller_fixed','network_fee_credits']),'buyer_bps':direct(ch,['buyer_bps']),'buyer_fixed':direct(ch,['buyer_fixed'])}
    rules={'storage_per_day_bps':direct(inv,['storage_per_day_bps']),'goods_hold_seconds':direct(inv,['goods_hold_seconds'],1)}
    due={'storage_due_credits':direct(inv,['storage_due_credits']),'forum_due_credits':direct(O(raw.get('forum')),['forum_due_credits'])}
    launch={'capital_credits':direct(inv,['capital_credits','start']),'acquired_units':direct(inv,['acquired_units']),'spent_credits':direct(inv,['spent_credits'])}
    for g in (money,fees,rules,due,launch):
        for k,v in g.items():
            if v is None: errs.append('unverified:'+k)
    ns=direct(win,['next_supply_at','opens_at','closes_at'])
    if ns is None: errs.append('next_supply_at:unverified')
    c=raw.get('catalog'); rows=c if isinstance(c,list) else L(O(c).get('items'))+L(O(c).get('catalog')); cats={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None: cats[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in L(inv.get('units')):
        if isinstance(x,dict) and x.get('unit') is not None: units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':O(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    d=raw.get('demand'); sig=d if isinstance(d,list) else L(O(d).get('signals')); ds=[{'event_id':x.get('event_id',x.get('id')),'sku':x.get('sku'),'kind':x.get('kind'),'at':x.get('at',x.get('ts')),'source':x.get('source',kit.market)} for x in sig if isinstance(x,dict) and x.get('event_id',x.get('id')) is not None]
    try: old=json.loads((root/'evidence.json').read_text())
    except Exception: old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':ns,'catalog':cats,'units':units,'sales':old.get('sales',[]) if isinstance(old.get('sales'),list) else [],'demand_signals':ds,'service':{'checked_at':now,'unresolved':sorted(set(errs))},'launch':launch,'operations_metrics':old.get('operations_metrics',{}) if isinstance(old.get('operations_metrics'),dict) else {}}
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cats)}
