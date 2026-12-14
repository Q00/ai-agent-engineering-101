import json,time,httpx
from pathlib import Path

def D(x): return x if isinstance(x,dict) else {}
def L(x): return x if isinstance(x,list) else []
def find(x,keys):
    if isinstance(x,dict):
        for k in keys:
            if k in x and x[k] is not None:return x[k]
        for v in x.values():
            z=find(v,keys)
            if z is not None:return z
    elif isinstance(x,list):
        for v in x:
            z=find(v,keys)
            if z is not None:return z
    return None
def num(x,pos=False):
    try:
        if x is None or isinstance(x,bool):return None
        v=int(x,0) if isinstance(x,str) else int(x)
        return v if (v>0 if pos else v>=0) else None
    except:return None
def val(x,keys,pos=False): return num(find(x,keys),pos)
def pick(*xs):
    for x in xs:
        if x is not None:return x
    return None
def get(k,path,auth=False):
    h={'Authorization':'Bearer '+k.token('shop')} if auth else {}
    r=httpx.get(k.market+path,headers=h,timeout=15);r.raise_for_status();return r.json()
def run(args,kit):
    now=int(time.time()); root=Path('state/shop');root.mkdir(parents=True,exist_ok=True); raw={};err=[]
    for n,p,a in [('chain','/api/chain',0),('catalog','/api/catalog',0),('demand','/api/demand',0),('restock','/api/restock',0),('forum','/api/forum',0),('inventory','/api/inventory',1)]:
        try:raw[n]=get(kit,p,a)
        except Exception as e:raw[n]={'error':str(e)};err.append('http:'+n)
    ch=D(raw['chain']);iv=raw['inventory'];rw=raw['restock'];fo=raw['forum'];rpc={};bal=None
    try:
        q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15);q.raise_for_status();rpc=q.json();bal=num(D(rpc).get('result'))
    except Exception as e:err.append('rpc:'+str(e))
    if bal is None:err.append('balance_wei:unverified')
    money={'credit_wei':val(ch,['credit_wei'],True),'balance_wei':bal,'gas_reserve_wei':pick(val(iv,['gas_reserve_wei','gas_reserve']),val(ch,['gas_reserve_wei','gas_reserve'])),'pending_outgoing_wei':pick(val(iv,['pending_outgoing_wei','pending_outgoing','pending']),val(ch,['pending_outgoing_wei','pending_outgoing']))}
    fees={'seller_bps':val(ch,['market_fee_bps','seller_bps']),'seller_fixed':val(ch,['network_fee_credits','seller_fixed']),'buyer_bps':pick(val(iv,['buyer_bps','buyer_fee_bps']),val(ch,['buyer_bps','buyer_fee_bps'])),'buyer_fixed':pick(val(iv,['buyer_fixed','buyer_fee_credits']),val(ch,['buyer_fixed','buyer_fee_credits']))}
    rules={'storage_per_day_bps':pick(val(iv,['storage_per_day_bps','storage_bps']),val(rw,['storage_per_day_bps','storage_bps'])),'goods_hold_seconds':pick(val(iv,['goods_hold_seconds','hold_seconds']),val(rw,['goods_hold_seconds','hold_seconds']))}
    due={'storage_due_credits':pick(val(iv,['storage_due_credits','storage_due']),val(iv,['charges.storage_due_credits','charges.storage_due']),val(rw,['storage_due_credits','storage_due'])),'forum_due_credits':pick(val(iv,['forum_due_credits','forum_due']),val(iv,['charges.forum_due_credits','charges.forum_due']),val(fo,['due_credits','forum_due_credits']))}
    launch={'capital_credits':pick(val(iv,['capital_credits','start','initial_capital']),val(iv,['launch.capital_credits'])),'acquired_units':pick(val(iv,['acquired_units','acquired','launch_acquired_units']),val(iv,['launch.acquired_units'])),'spent_credits':pick(val(iv,['spent_credits','spent','launch_spent_credits']),val(iv,['launch.spent_credits']))}
    for g in (money,fees,rules,due,launch):
        for k,v in g.items():
            if v is None:err.append('unverified:'+k)
    nxt=val(rw,['next_supply_at','opens_at']);
    if nxt is None:err.append('next_supply_at:unverified')
    cat=raw['catalog'];rows=cat if isinstance(cat,list) else L(D(cat).get('items')); dm=raw['demand'];sig=dm if isinstance(dm,list) else L(D(dm).get('signals')); units=[]
    for x in L(D(iv).get('units')):
        if isinstance(x,dict) and x.get('unit') is not None:units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':x.get('cost'),'storage_cost':x.get('storage_cost'),'available':x.get('available',True),'supplied_at':x.get('supplied_at'),'supply_grade':D(x.get('cert')).get('grade'),'expires_at':x.get('expires_at')})
    wanted={str(x.get('sku')) for x in sig+units if isinstance(x,dict) and x.get('sku') is not None};catalog={}
    for x in rows:
        if isinstance(x,dict) and x.get('sku') is not None and (not wanted or str(x['sku']) in wanted):catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
        if len(catalog)>=96:break
    try:old=json.loads((root/'evidence.json').read_text())
    except:old={}
    e={'round':4,'observed_at':now,'source':kit.market,'money':money,'fees':fees,**due,'rules':rules,'next_supply_at':nxt,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':[x for x in sig if isinstance(x,dict)],'service':{'checked_at':now,'unresolved':sorted(set(err))},'launch':launch,'operations_metrics':old.get('operations_metrics',{})}
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':kit.market,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'):(root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(units),'catalog':len(catalog)}