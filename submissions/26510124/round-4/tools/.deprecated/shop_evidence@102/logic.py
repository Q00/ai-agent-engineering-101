import json,time,httpx
from pathlib import Path

def obj(x): return x if isinstance(x,dict) else {}
def nonneg(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=0 else None
def pos(x): return x if isinstance(x,int) and not isinstance(x,bool) and x>=1 else None

def run(args,kit):
    now=int(time.time()); root=Path('state/shop'); root.mkdir(parents=True,exist_ok=True)
    errors=[]; raw={}; base=kit.market
    specs=[('chain','/api/chain',False),('catalog','/api/catalog',False),('demand','/api/demand',False),('restock','/api/restock',False),('forum','/api/forum',False),('inventory','/api/inventory',True)]
    for name,path,auth in specs:
        try:
            headers={'Authorization':'Bearer '+kit.token('shop')} if auth else {}
            r=httpx.get(base+path,headers=headers,timeout=15); r.raise_for_status(); raw[name]=r.json()
        except Exception as e:
            raw[name]={'error':str(e)}; errors.append(name+' unavailable')
    (root/'evidence_raw.json').write_text(json.dumps({'observed_at':now,'source':base,'raw':raw},ensure_ascii=False),encoding='utf-8')
    try: prior=json.loads((root/'evidence.json').read_text())
    except Exception: prior={}
    try: bal=obj(json.loads((root/'balance.json').read_text())); bal=obj(bal.get('result',bal)); balance=nonneg(bal.get('balance_wei'))
    except Exception: balance=None
    if balance is None: errors.append('money.balance_wei unavailable')
    ch=obj(raw.get('chain')); inv=obj(raw.get('inventory')); rest=obj(raw.get('restock'))
    money={'credit_wei':pos(ch.get('credit_wei')),'balance_wei':balance,'gas_reserve_wei':None,'pending_outgoing_wei':None}
    fees={'seller_bps':nonneg(ch.get('market_fee_bps')),'seller_fixed':nonneg(ch.get('network_fee_credits')),'buyer_bps':None,'buyer_fixed':None}
    for group in (money,fees):
        for k,v in group.items():
            if v is None: errors.append(('money.' if group is money else 'fees.')+k+' unavailable')
    rows=raw.get('catalog'); rows=rows if isinstance(rows,list) else obj(rows).get('items',[])
    catalog={}
    for x in rows if isinstance(rows,list) else []:
        if isinstance(x,dict) and x.get('sku') is not None:
            catalog[str(x['sku'])]={k:x[k] for k in ('kind','unit_cost_credits','expected_net_profit_credits','shelf_seconds') if k in x}
    units=[]
    for x in inv.get('units',[]) if isinstance(inv.get('units'),list) else []:
        if not isinstance(x,dict) or x.get('unit') is None: continue
        cert=obj(x.get('cert')); units.append({'id':x.get('unit'),'sku':x.get('sku'),'kind':x.get('kind'),'grade':x.get('grade'),'grade_observed_at':now,'cost':nonneg(x.get('cost')),'storage_cost':nonneg(x.get('storage_cost')),'available':x.get('available') if isinstance(x.get('available'),bool) else True,'supplied_at':x.get('supplied_at'),'supply_grade':cert.get('grade'),'expires_at':x.get('expires_at')})
    if not isinstance(inv.get('units'),list): errors.append('inventory.units unavailable')
    rules={'storage_per_day_bps':None,'goods_hold_seconds':None}; storage_due=None; forum_due=None
    for k in rules: errors.append('rules.'+k+' unavailable')
    errors += ['storage_due_credits unavailable','forum_due_credits unavailable']
    oldlaunch=obj(prior.get('launch')); launch={'capital_credits':nonneg(inv.get('start')) if inv.get('start') is not None else nonneg(oldlaunch.get('capital_credits')),'acquired_units':nonneg(oldlaunch.get('acquired_units')),'spent_credits':nonneg(oldlaunch.get('spent_credits'))}
    for k,v in launch.items():
        if v is None: errors.append('launch.'+k+' unavailable')
    next_supply=pos(rest.get('opens_at'))
    if next_supply is None or next_supply<=now: errors.append('next_supply_at unavailable or stale')
    demand=raw.get('demand'); signals=demand if isinstance(demand,list) else obj(demand).get('signals',obj(demand).get('events',[]))
    evidence={'round':4,'observed_at':now,'source':base,'money':money,'fees':fees,'storage_due_credits':storage_due,'forum_due_credits':forum_due,'rules':rules,'next_supply_at':next_supply,'catalog':catalog,'units':units,'sales':prior.get('sales',[]) if isinstance(prior.get('sales',[]),list) else [],'demand_signals':signals if isinstance(signals,list) else [],'service':{'checked_at':now,'unresolved':sorted(set(errors))},'launch':launch}
    for fn in ('evidence.json','observed.json'):
        (root/fn).write_text(json.dumps(evidence,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    return {'status':'ok','errors':evidence['service']['unresolved'],'units':len(units),'catalog':len(catalog),'observed_at':now}
