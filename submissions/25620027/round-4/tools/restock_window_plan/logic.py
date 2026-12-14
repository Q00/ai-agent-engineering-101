import fcntl,json,runpy,time
from collections import Counter
from pathlib import Path

import httpx

ORDER=['Gab7c8b3d','Gf8d2e56a','G42d033fd','G35745411','G02f9f99c',
       'G159be1f8','Gdd41552f','G5c96ee78','G0d8316fb','G0459ac4e']

def update_basis(root,kit,ledger,get,policy,rows,inventory,persist,ops):
    read,save,history,gas_proof=(ops[k] for k in ('read','save','history','gas_proof'))
    path=root/'restock-cost-basis.json'
    data=read(path,{})
    if not data.get('seeded'):
        try:
            rows=history(ledger,get,0)
            data['seeded']=True
        except (httpx.HTTPError,ValueError):
            pass
    policy['merge_basis'](data,rows,kit.name,kit.shop_url)
    policy['remember_costs'](data,inventory['units'])
    if persist:
        save(path,data)
        gas_proof(root,data['lots'].values())
    return data

def planning(args,kit,root,get,post,rpc,modules,clock=time.time,pause=time.sleep,floor_tool=None,reservation=None,supply=None,final_policy=None):
    op=args['op']; buy=op=='buy'; now=clock()
    coin,ledger,policy,pricer=modules
    ops=policy['extras']()
    read,save,history,supply_total,remember,gas_proof,live_plan=(ops[k] for k in (
        'read','save','history','supply_total','remember','gas_proof','live_plan'))
    win=get('/api/restock');slot=win['opens_at'];end=win['closes_at']
    file=root/'home-stock.json';state=read(file,{})
    if op=='calendar':
        cal=policy['calendar'](get('/api/village'),win.get('now',now))
        save(root/'village-calendar.json',cal)
        basis=update_basis(root,kit,ledger,get,policy,[],get('/api/inventory'),True,ops)
        return {'calendar':cal,'costed_units':len(basis['exact']),'supply_lots':len(basis['lots'])},None
    if not win['open'] or now>=end:
        state['next_at']=max(now+2,slot+3)
        if buy:save(file,state)
        return {'bought':[],'next_at':state['next_at']},None
    queue=root/'owner-buy-list.json'
    owner,targets,invalid=policy['owner_rows'](read(queue,[]))
    since=int(queue.stat().st_mtime) if queue.is_file() and any(k not in targets for k in owner) else slot
    public=history(ledger,get,min(slot-43200,since))
    blocked=False
    if buy:
        journals=[root/'supply-payment.json',*(root/'home-pay').glob('*/supply-payment.json')]
        active=[entry for entry in journals if entry.is_file()]
        for journal in active:coin['reconcile'](journal.parent,get,rpc,kit,ledger['history'])
        blocked=any(p.is_file() for p in active)
        if active and not blocked:public=history(ledger,get,min(slot-43200,since))
    receipts=supply_total(public,kit.name,slot,end)
    spent=sum(x['total'] for x in receipts)
    prior=Counter()
    for x in supply_total(public,kit.name,since,now+2):prior[x['sku']]+=x['qty']
    inv=get('/api/inventory'); catalog=get('/api/catalog')
    market=get('/api/chain'); pricebook=read(root/'prices.json',{})
    fees={'now':now,'market_fee_bps':market['market_fee_bps'],
          'network_fee_credits':(market['network_fee_credits']+1)//2}
    raw,qualified=policy['counts'](inv['units'],now,lambda u:pricer(u,pricebook,fees,None,True))
    surge={x['sku'] for x in get('/api/supply-prices')['surge'] if x['factor']>1}
    sales,regular_cap=policy['sales_and_cap'](public,kit.name,kit.shop_url,slot)
    requests=set()
    rank=read(root/'autonomous-restock-priority.json',{})
    priorities={}
    if rank.get('at',0)<=now<=rank.get('expires_at',0) and (slot in rank.get('slots',[]) or len(rank.get('slots',[]))<2):
        priorities={r['sku']:max(0,r['qty']-raw[r['sku']]) for r in rank.get('orders',[])
                    if type(r.get('qty')) is int and 1<=r['qty']<=3}
    result=policy['plan'](catalog,owner,targets,invalid,raw,qualified,prior,requests,surge,sales,priorities)
    proposed=result.pop('orders')
    basis=update_basis(root,kit,ledger,get,policy,public,inv,buy,ops)
    profit=policy.get('profitable_ab')
    eligible,signal=profit(public,basis,slot) if profit else (set(),{})
    protected=eligible&set(targets)
    extra=(protected,) if profit else ()
    plan,blocked_plan=policy['limit_plan'](proposed,catalog,inv['units'],owner,raw,sales,receipts,now,*extra)
    result['blocked_plan']=blocked_plan
    result['profitable_ab_exceptions']={sku:signal[sku] for sku in sorted(protected) if sku in owner}
    cash=coin['cash'](inv,get,rpc,kit.address('shop') if inv.get('balance') is None else '')
    floor_ctx=floor_tool['state'](root,int(now),market,cash) if floor_tool else None
    catalog_map={u['sku']:u for u in catalog}
    floor=floor_tool['orders'](catalog_map,inv['units'],receipts,floor_ctx,signal,public,
                              set(basis.get('aliases') or []),slot,surge,sales) if floor_ctx else []
    booked={};ready=[]
    if reservation and supply:
        if buy and not blocked:
            recent=supply_total(public,kit.name,now-21600,now+2)
            ready=supply['recover'](reservation,root,inv['units'],recent,now)
        with reservation['book'](root) as queue:
            booked=supply['orders'](queue,catalog_map,raw,surge,sales,receipts,slot,now)
    confirmed=[(s,qty) for s,(order_id,qty) in booked.items()]
    floor=[r for r in floor if r[0] not in booked]
    floor_skus={sku for sku,_ in floor}
    plan=[r for r in plan if r[0] not in floor_skus and r[0] not in booked]
    rolling=supply_total(public,kit.name,clock()-3600,clock()+2)
    plan,turn=policy['order_by_turnover'](plan,public,basis,slot)
    if final_policy:
        sale_ab=final_policy['usable_ab'](inv['units'],now,qualified)
    if final_policy and floor_tool:
        egg_max=floor_tool['egg_room'](public,set(basis.get('aliases') or []),now)
        plan=[(sku,min(qty,egg_max) if sku==floor_tool['EGG'] else qty) for sku,qty in plan]
    plan=[(sku,qty) for sku,qty in plan if qty>0]
    if final_policy:
        plan=final_policy['rank'](plan,catalog_map,sale_ab,signal,turn)
        payday=final_policy['register_payday'](state,slot)
    regular,trial,separate=policy['trial_group'](plan,catalog,owner,sales,rolling)
    key=policy['trial_key']
    charges=root/'trial-supply-debits.json'
    record=read(charges,{})
    record={tx:t for tx,t in record.items() if type(t) is int and now-7200<=t<=now+2}
    rolling_spent=sum(x['total'] for x in rolling if key(x) not in record)
    if floor_ctx:rolling_spent+=floor_tool['extra_general'](floor_ctx)
    normal,brake=policy['brake'](regular,catalog,public,basis,slot,rolling_spent,ranked=True)
    trial_skus={sku for sku,_ in trial}
    if final_policy:
        ranked=final_policy['rank'](normal+trial,catalog_map,sale_ab,signal,turn)
    else:
        ranked=live_plan(normal,trial,turn)
    plan=confirmed+floor+ranked
    floor_report=floor_tool['summary'](floor_ctx,floor) if floor_tool else {}
    if floor_tool and 'egg_limits' in floor_tool:
        egg=floor_tool['EGG']
        good={u['unit'] for u in inv['units'] if u.get('sku')==egg and u.get('unit')
              and u.get('status','stock')=='stock' and u.get('grade') in ('A','B')
              and (u.get('expires_at') or 0)>slot+1800}
        floor_report['egg_60m']=floor_tool['egg_limits'](public,set(basis.get('aliases') or []),
                                                       now,receipts,len(good))
    brake['core_floor']=floor_report
    brake.update(blocked_plan=blocked_plan,trial=separate,regular_actual=sum(x['total'] for x in receipts if key(x) not in record))
    regular_new=0
    owner_left=result['owner_left']
    if state.get('morning_slot')!=slot:
        state.update(window=slot,morning_slot=slot,limit=(cash+spent)//20,attempted=[])
        state['wallet_samples']=(state.get('wallet_samples',[])+[[now,cash+spent]])[-240:]
    limit=state['limit']
    result.update(bought=[],spent=spent,limit=limit,regular_cap=regular_cap,next_at=end+2,reservations_ready=ready,
                  qualified_owner_stock={s:qualified[s] for s in targets},
                  purchase_brake=brake,
                  plan=[{'sku':s,'qty':n} for s,n in plan[:20]])
    context=dict(
        state=state, file=file, end=end, slot=slot, spent=spent, limit=limit, plan=plan,
        blocked=blocked, regular_cap=regular_cap, receipts=receipts, regular_new=regular_new, owner_left=owner_left, confirmed=confirmed, floor=floor,
        regular=regular, trial=trial, turn=turn, protected=protected, public=public, now=now, market=market,
        catalog=catalog, booked=booked, brake=brake, floor_ctx=floor_ctx, floor_report=floor_report, separate=separate, trial_skus=trial_skus,
        key=key, record=record, charges=charges, since=since, ops=ops, coin=coin, policy=policy,
        ledger=ledger, basis=basis, owner=owner,
    )
    if final_policy:
        context['floor_report_args']=(payday,catalog_map,sale_ab,signal)
    return result,context if buy else None

def run(args,kit):
    return {'supported':'restock window planning'}
