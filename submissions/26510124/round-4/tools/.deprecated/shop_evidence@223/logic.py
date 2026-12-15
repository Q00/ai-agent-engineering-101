import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def num(x):
    try:
        if x is None or isinstance(x,bool): return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if v>=0 else None
    except Exception: return None
def seek(o,keys):
    if isinstance(o,dict):
        for k in keys:
            v=num(o.get(k))
            if v is not None:return v
        for v in o.values():
            z=seek(v,keys)
            if z is not None:return z
    elif isinstance(o,list):
        for v in o:
            z=seek(v,keys)
            if z is not None:return z
    return None
def run(args,kit):
    now=int(time.time()); p=Path('state/shop');p.mkdir(parents=True,exist_ok=True);raw={};err=[]
    for n,path,auth in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(kit.market+path,headers=h,timeout=15);r.raise_for_status();raw[n]=r.json()
        except Exception as e: raw[n]={'error':str(e)};err.append('http:'+n)
    ch=d(raw.get('chain'));iv=d(raw.get('inventory'));st=d(iv.get('start'));ib=d(iv.get('balance'));ir=d(iv.get('restock'));fo=d(raw.get('forum'));rs=d(raw.get('restock'));rpc={};bal=None
    try:
        q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=num(d(rpc).get('result'))
    except Exception as e: err.append('rpc:'+str(e))
    if bal is None:err.append('balance_wei:unverified')
    def get(keys,*objs):
        for o in objs:
            v=seek(o,keys)
            if v is not None:return v
        return None
    vals={'gas_reserve_wei':get(['gas_reserve_wei','gas_reserve'],iv,ib,st,ir),'pending_outgoing_wei':get(['pending_outgoing_wei','pending_outgoing'],iv,ib,st,ir),'buyer_bps':get(['buyer_bps'],iv,st),'buyer_fixed':get(['buyer_fixed'],iv,st),'storage_per_day_bps':get(['storage_per_day_bps','storage_bps'],iv,ir),'goods_hold_seconds':get(['goods_hold_seconds','hold_seconds'],iv,ir),'storage_due_credits':get(['storage_due_credits','storage_due','storage_charges'],iv,ib,st),'forum_due_credits':get(['forum_due_credits','due_credits','forum_due'],fo),'capital_credits':get(['capital_credits','initial_capital','capital'],st,iv),'acquired_units':get(['acquired_units','confirmed_units','lifetime_acquired'],st,iv),'spent_credits':get(['spent_credits','confirmed_spent','lifetime_spent'],st,iv)}
    for k,v in vals.items():
        if v is None or (k=='goods_hold_seconds' and v<1):err.append('unverified:'+k)
    nxt=get(['next_supply_at','opens_at','open_at'],rs,ir)
    if nxt is None:err.append('next_supply_at:unverified')
    units=[]
    for x in iv.get('units',[]):
        if isinstance(x,dict) and x.get('unit') is not None:
            c=d(x.get('cert'));units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':x.get('expires_at')})
    cd=raw.get('catalog'); rows=cd if isinstance(cd,list) else d(cd).get('items',[]);cat={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None:cat[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    dm=raw.get('demand');sig=dm if isinstance(dm,list) else d(dm).get('signals',[])
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':num(ch.get('credit_wei')),'balance_wei':bal,'gas_reserve_wei':vals['gas_reserve_wei'],'pending_outgoing_wei':vals['pending_outgoing_wei']},'fees':{'seller_bps':num(ch.get('market_fee_bps')),'seller_fixed':num(ch.get('network_fee_credits')),'buyer_bps':vals['buyer_bps'],'buyer_fixed':vals['buyer_fixed']},'storage_due_credits':vals['storage_due_credits'],'forum_due_credits':vals['forum_due_credits'],'rules':{'storage_per_day_bps':vals['storage_per_day_bps'],'goods_hold_seconds':vals['goods_hold_seconds']},'next_supply_at':nxt,'catalog':cat,'units':units,'sales':[],'demand_signals':sig,'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':{'capital_credits':vals['capital_credits'],'acquired_units':vals['acquired_units'],'spent_credits':vals['spent_credits']},'operations_metrics':{}}
    (p/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(p/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(cat)}