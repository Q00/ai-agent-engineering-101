import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def integer(x,positive=False):
    return x if isinstance(x,int) and not isinstance(x,bool) and (x>=1 if positive else x>=0) else None

def run(args,kit):
    now=int(time.time()); base=kit.market; root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    old={}
    for fn in ('evidence.json','observed.json'):
        try: old=json.loads((root/fn).read_text(encoding='utf-8')); break
        except Exception: pass
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    raw={}; errors=[]
    for name,path,auth in specs:
        try:
            h={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=h,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':type(e).__name__+': '+str(e)}; errors.append(name+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    chain=obj(raw.get('chain')); inv=obj(raw.get('inventory')); window=obj(raw.get('restock'))
    credit=integer(chain.get('credit_wei'),True)
    # inventory.balance is credits, not wallet wei; do not relabel it as on-chain balance
    money={'credit_wei':credit,'balance_wei':None,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':integer(chain.get('market_fee_bps')),'seller_fixed':integer(chain.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for k,v in money.items():
        if v is None: errors.append('money.'+k+' unavailable')
    for k,v in fees.items():
        if v is None: errors.append('fees.'+k+' unavailable')
    catalog={}; rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else obj(rows).get('items')
    if isinstance(rows,list):
        for x in rows:
            if isinstance(x,dict) and x.get('sku') is not None:
                catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    if not catalog: errors.append('catalog invalid or empty')
    units=[]; rows=inv.get('units')
    if isinstance(rows,list):
        for x in rows:
            if not isinstance(x,dict) or x.get('unit') is None: continue
            cert=obj(x.get('cert'))
            units.append({'id':x['unit'],'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':integer(x.get('cost')),'storage_cost':None,'available':None,'supplied_at':None,'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    else: errors.append('inventory.units unavailable')
    launch_old=obj(old.get('launch')); launch={'capital_credits':integer(inv.get('start')) if inv.get('start') is not None else launch_old.get('capital_credits'),'acquired_units':integer(launch_old.get('acquired_units')),'spent_credits':integer(launch_old.get('spent_credits'))}
    for k,v in launch.items():
        if v is None: errors.append('launch.'+k+' unavailable')
    opens=integer(window.get('opens_at')); next_supply_at=opens
    if opens is None or opens<=now: errors.append('next_supply_at unavailable or stale')
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':None,'forum_due_credits':None,'rules':{'storage_per_day_bps':None,'goods_hold_seconds':None},'next_supply_at':next_supply_at,'catalog':catalog,'units':units,'sales':old.get('sales',[]),'demand_signals':(raw.get('demand') if isinstance(raw.get('demand'),list) else obj(raw.get('demand')).get('signals',[])),'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    for k in ('storage_due_credits','forum_due_credits','rules.storage_per_day_bps','rules.goods_hold_seconds'): errors.append(k+' unavailable')
    evidence['service']['unresolved']=sorted(set(errors))
    for fn in ('evidence.json','observed.json'):
        (root/fn).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}
