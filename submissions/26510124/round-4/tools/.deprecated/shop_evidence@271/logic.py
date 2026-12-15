import json,time,httpx
from pathlib import Path

def d(x): return x if isinstance(x,dict) else {}
def iv(x):
    if x is None or isinstance(x,bool): return None
    try: return int(x,0) if isinstance(x,str) else int(x)
    except: return None
def find(o,names):
    if isinstance(o,(int,float,str)): return iv(o)
    if not isinstance(o,dict): return None
    for n in names:
        if n in o:
            z=iv(o[n])
            if z is not None:return z
            if isinstance(o[n],dict):
                for q in ('credits','credit','amount','value','wei','seconds','bps'):
                    z=iv(o[n].get(q))
                    if z is not None:return z
    return None
def listof(o,keys):
    if isinstance(o,list): return o
    if isinstance(o,dict):
        for k in keys:
            if isinstance(o.get(k),list): return o[k]
    return []
def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True); raw={}; errs=[]
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for n,p,a in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if a else {}
            r=httpx.get(kit.market+p,headers=h,timeout=15); r.raise_for_status(); raw[n]=r.json()
        except Exception as ex: raw[n]={'error':str(ex)}; errs.append('http:'+n)
    ch=d(raw.get('chain')); inv=d(raw.get('inventory')); start=d(inv.get('start')); bal=inv.get('balance'); rest=d(raw.get('restock')); rpc={}; bw=None
    try:
        q=httpx.post(ch['rpc'],json={'jsonrpc':'2.0','id':1,'method':'eth_getBalance','params':[kit.address('shop'),'latest']},timeout=15); q.raise_for_status(); rpc=q.json(); bw=iv(rpc.get('result'))
    except: errs.append('balance_wei:unverified')
    def req(k,v,pos=False):
        if v is None or (pos and v<1): errs.append('unverified:'+k)
        return v
    e={'round':4,'observed_at':now,'source':kit.market,'money':{'credit_wei':req('credit_wei',find(ch,('credit_wei','creditWei')),True),'balance_wei':bw,'gas_reserve_wei':req('gas_reserve_wei',find(bal,('gas_reserve_wei','gasReserveWei','gas_reserve','gasReserve'))),'pending_outgoing_wei':req('pending_outgoing_wei',find(bal,('pending_outgoing_wei','pendingOutgoingWei','pending_outgoing','pendingOutgoing')))},'fees':{'seller_bps':find(ch,('market_fee_bps','marketFeeBps')),'seller_fixed':find(ch,('network_fee_credits','networkFeeCredits')),'buyer_bps':req('buyer_bps',find(ch,('buyer_bps','buyerBps'))),'buyer_fixed':req('buyer_fixed',find(ch,('buyer_fixed','buyerFixed')))},'storage_due_credits':req('storage_due_credits',find(bal,('storage_due_credits','storageDueCredits'))),'forum_due_credits':req('forum_due_credits',find(raw.get('forum'),('forum_due_credits','forumDueCredits','unpaid_credits','unpaidCredits'))),'rules':{'storage_per_day_bps':req('storage_per_day_bps',find(rest,('storage_per_day_bps','storagePerDayBps'))),'goods_hold_seconds':req('goods_hold_seconds',find(rest,('goods_hold_seconds','goodsHoldSeconds')),True)},'next_supply_at':find(rest,('opens_at','opensAt','next_supply_at','nextSupplyAt')),'catalog':{},'units':[],'sales':[],'demand_signals':listof(raw.get('demand'),('signals','demand','data','results')),'service':{'checked_at':now,'unresolved':[]},'launch':{'capital_credits':req('capital_credits',find(start,('capital_credits','capitalCredits','initial_capital','received_capital'))),'acquired_units':req('acquired_units',find(start,('acquired_units','acquiredUnits','lifetime_acquired_units'))),'spent_credits':req('spent_credits',find(start,('spent_credits','spentCredits','lifetime_spent_credits')))},'operations_metrics':{}}
    if e['next_supply_at'] is None or e['next_supply_at']<=now: e['next_supply_at']=None; errs.append('next_supply_at:stale_or_unverified')
    for x in listof(raw.get('catalog'),('catalog','items','data','results')):
        if isinstance(x,dict) and x.get('sku') is not None: e['catalog'][str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    for u in listof(inv,('units','items','data','results')):
        if isinstance(u,dict) and u.get('unit') is not None:
            c=d(u.get('cert')); e['units'].append({'id':str(u['unit']),'sku':u.get('sku'),'kind':u.get('kind'),'grade':u.get('grade'),'grade_observed_at':now,'cost':iv(u.get('cost')),'storage_cost':iv(u.get('storage_cost')),'available':u.get('available',True),'supplied_at':u.get('supplied_at'),'supply_grade':c.get('grade'),'expires_at':u.get('expires_at')})
    e['service']['unresolved']=sorted(set(errs)); (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'raw':raw,'rpc_balance':rpc},ensure_ascii=False),encoding='utf8')
    for f in ('evidence.json','observed.json'): (root/f).write_text(json.dumps(e,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    return {'status':'ok','observed_at':now,'errors':e['service']['unresolved'],'units':len(e['units']),'catalog':len(e['catalog'])}