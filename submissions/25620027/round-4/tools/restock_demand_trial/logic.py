import fcntl,json,os,runpy
from collections import Counter

HOUR=3600
WINDOW=6*HOUR
MAX_SKUS=3
TRIAL_CAP=30000
WALLET_MIN=3800000

def read(path,default):
    try:return json.loads(path.read_bytes())
    except FileNotFoundError:return default


def lines(path,*,strict=False):
    if not path.is_file():return
    with path.open(encoding='utf-8') as source:
        for line in source:
            try:row=json.loads(line)
            except ValueError:
                if strict:raise
                continue
            if isinstance(row,dict):yield row


def room(trials,now):
    recently={r['sku'] for r in trials.values() if r['status']=='pending' or r.get('bought_at',0)>now-WINDOW}
    return max(0,MAX_SKUS-len(recently))


def save(path,value):
    temp=path.with_suffix('.demand-new')
    temp.write_text(json.dumps(value,ensure_ascii=False)+'\n')
    temp.replace(path)


def log(root, events):
    if not events:return
    path=root/'cases.jsonl'
    with (root/'cases.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        existing={row.get('event_id') for row in lines(path)}
        with path.open('a',encoding='utf-8') as out:
            for row in events:
                if row['event_id'] not in existing:
                    out.write(json.dumps(row,ensure_ascii=False)+'\n')
                    existing.add(row['event_id'])
            out.flush()
            os.fsync(out.fileno())


def event(case,kind,now,suffix='',**details):
    return {'kind':'demand_trial_'+kind,'case_id':case['case_id'],
            'event_id':case['case_id']+':'+kind+suffix,'sku':case['sku'],'at':int(now),
            'signal':case.get('signal'),**details}


def plan(root,catalog,owners,stock,sales,now,excluded=()):
    sold=read(root/'market-sold-skus.json',{}).get('skus') or []
    live={u['sku'] for u in stock if u.get('status','stock')=='stock'
          and (u.get('expires_at') or now+1)>now}
    trials=read(root/'demand-trials.json',{})
    match=runpy.run_path('tools/restock_demand_candidates/logic.py')['offers']
    cases=match(lines(root/'customer-inquiries.jsonl'),catalog,set(sold),sales,owners,live,trials,now,excluded)
    return cases[:room(trials,now)]


def rotation_room(root,trials,now):
    day=((int(now)+32400)//86400)*86400-32400
    used={}
    attempted=set()
    recent=False
    for case in trials.values():
        if case.get('signal')!='market_scan_153':
            continue
        attempted_at=case.get('attempted_at',0)
        recent|=case.get('status')=='pending' or 0<=now-attempted_at<WINDOW
        if day<=attempted_at<=now:
            attempted.add(case['sku'])
        if day<=case.get('bought_at',0)<=now:
            total,gas=case.get('total'),case.get('gas')
            if type(total) is not int or type(gas) is not int or min(total,gas)<0:
                return day,0,0,True
            used[case['case_id']]=total+gas
    try:
        events=list(lines(root/'cases.jsonl',strict=True))
    except (OSError,ValueError):
        return day,0,0,True
    for row in events:
        if row.get('signal')!='market_scan_153' or row.get('kind') not in ('demand_trial_attempt','demand_trial_added'):
            continue
        if type(row.get('at')) is not int:
            return day,0,0,True
        if row['kind']=='demand_trial_attempt' and 0<=now-row['at']<WINDOW:
            recent=True
        if not day<=row['at']<=now:
            continue
        if not row.get('sku') or not row.get('case_id'):
            return day,0,0,True
        attempted.add(row['sku'])
        if row['kind']=='demand_trial_added':
            total,gas=row.get('cost_credits'),row.get('gas_credits')
            if type(total) is not int or type(gas) is not int or min(total,gas)<0:
                return day,0,0,True
            used[row['case_id']]=max(used.get(row['case_id'],0),total+gas)
    return day,max(0,MAX_SKUS-len(attempted)),max(0,TRIAL_CAP-sum(used.values())),recent


def start(root,slot,candidate,now):
    path=root/'demand-trials.json'
    all_rows=read(path,{})
    sku=candidate['sku']
    key=f'demand-{slot}-{sku}'
    if key in all_rows or room(all_rows,now)<=0:return None
    if candidate.get('signal')=='market_scan_153':
        day,count,cap,recent=rotation_room(root,all_rows,now)
        budget=candidate.get('budget_credits')
        if candidate.get('day_start')!=day or count<=0 or recent or type(budget) is not int or not 0<budget<=cap:
            return None
    all_rows[key]={**candidate,'case_id':key,'slot':slot,'attempted_at':int(now),'status':'pending'}
    log(root,[event(all_rows[key],'attempt',now,qty=candidate['qty'],slot=slot)])
    save(path,all_rows)
    return key


def conclude(root,key,now,public=None,units=(),uncertain=False,gas=205,reason=None):
    path=root/'demand-trials.json'
    all_rows=read(path,{})
    case=all_rows.get(key)
    if case is None or case['status']!='pending':return
    if uncertain:return
    if not public:
        log(root,[event(case,'rejection',now,qty=case['qty'],reason=reason or 'no_supply_receipt',
                        confirmed_purchase_qty=0)])
        all_rows.pop(key)
        save(path,all_rows)
        return
    ids=set(public['units'])
    if public['qty']!=case['qty'] or len(ids)!=case['qty']:return
    exact={u['unit']:u.get('cost') for u in units if u.get('unit') in ids}
    at=int(public['ts'])
    cost={u: exact.get(u) if type(exact.get(u)) is int else None for u in ids}
    case.update(status='active',bought_at=at,supply_seq=public['seq'],units=cost,
                total=public['total'],gas=gas)
    log(root,[event(case,'added',now,qty=public['qty'],cost_credits=public['total'],gas_credits=gas,
                    supply_seq=public['seq'],signal=case['signal'],inquiries=case['distinct_conversations'],
                    sale_median=case.get('sale_median'))])
    save(path,all_rows)


def reconcile(root,public,receipts,now,gas=205,exact=None):
    path=root/'demand-trials.json'
    for case in list(read(path,{}).values()):
        if case['status']!='pending':continue
        if (root/'home-pay'/case['sku']/'supply-payment.json').is_file():continue
        found=[r for r in receipts if r['sku']==case['sku'] and case['attempted_at']<=r['ts']<case['slot']+180]
        if len(found)==1 and found[0]['qty']==case['qty']:
            units=[{'unit':u,'cost':(exact or {}).get(u)} for u in found[0]['units']]
            conclude(root,case['case_id'],now,found[0],units,gas=gas)
        elif not found and now>=case['slot']+180:
            conclude(root,case['case_id'],now)
    cases=read(path,{})
    settle={r['data'].get('unit'):r for r in public if r['kind']=='settle' and r.get('round')==4}
    expired={u:r['ts'] for r in public if r['kind']=='expire' and r.get('round')==4 for u in (r['data'].get('units') or [])}
    journal=[]
    for case in cases.values():
        if case['status']!='active':continue
        start=case['bought_at']; end=start+WINDOW
        matched=[settle[u] for u in case['units'] if u in settle and start<=settle[u]['ts']<=end]
        for row in matched:
            journal.append(event(case,'sold',row['ts'],':'+str(row['seq']),settle_seq=row['seq'],
                                 value_credits=row['data'].get('amount')))
        short_expired=(case.get('signal')=='market_scan' and case.get('shelf_hours')==48 and
                       sum(start<=expired.get(uid,0)<=min(now,end) for uid in case['units'])>=2)
        if now<end and not short_expired:continue
        gone={r['data']['unit'] for r in matched}|{u for u in case['units'] if start<=expired.get(u,0)<=end}
        cogs=sum(case['units'][u] for u in gone if case['units'][u] is not None)
        costs_known=all(c is not None for c in case['units'].values())
        fees_known=all(type(r['data'].get('shop_fee')) is int for r in matched)
        overhead=case['total']-sum(case['units'].values())+case['gas'] if costs_known else None
        revenue=sum((r['data'].get('amount') or 0) for r in matched)
        net=revenue-cogs-overhead-sum(r['data']['shop_fee'] for r in matched) if costs_known and fees_known else None
        expired_n=sum(start<=expired.get(uid,0)<=end for uid in case['units'])
        early_expiry=case.get('signal')=='market_scan' and case.get('shelf_hours')==48 and expired_n>=2
        outcome='removed' if not matched or early_expiry else 'retain_candidate' if len(matched)>=2 else 'closed'
        case.update(status=outcome,ended_at=min(end,int(now)),sold=len(matched),expired=expired_n,net_credits=net)
        journal.append(event(case,'profit',now,sold=len(matched),revenue_credits=revenue,
                             net_credits=net,status=outcome))
        if outcome=='removed':
            journal.append(event(case,'removed',now,reason='short_shelf_two_expired' if early_expiry else 'no_settlement_6h'))
        if outcome=='retain_candidate':
            journal.append(event(case,'retain_candidate',now,sold=len(matched)))
    log(root,journal)
    if cases:save(path,cases)
    return cases


def scanner_options(report,owners,stock,excluded,history,now,limit):
    stamp=report.get('observed_at')
    if not (type(stamp) in (int,float) and 0<=now-stamp<HOUR) or limit<=0:return []
    stocked={u['sku'] for u in stock if u.get('status','stock')=='stock'
             and (u.get('expires_at') or now+1)>now}
    tried={r['sku'] for r in history.values()
           if r.get('signal')=='market_scan' or r['status'] in ('pending','active','retain_candidate')}
    seen=set(owners)|set(excluded)|tried
    out=[]
    for r in report.get('new_candidates',[]):
        sku=r.get('sku')
        price=r.get('sale_median')
        shelf=r.get('shelf_hours')
        if (not isinstance(sku,str) or sku in seen or r.get('market_sales_6h',0)<6
            or r.get('margin',0)<.10 or type(shelf) not in (int,float) or shelf<48
            or (shelf==48 and sku in stocked)
            or type(price) not in (int,float) or not 0<price<10**9):
            continue
        out.append({'sku':sku,'qty':2,'signal':'market_scan','keyword':None,'distinct_conversations':0,
                    'market_sales_6h':r['market_sales_6h'],'sale_median':int(round(price)),
                    'shelf_hours':shelf,'market_scan_at':stamp})
        seen.add(sku)
        if len(out)>=limit:break
    return out

def connected_scan(root,current,catalog,owners,live,skip,history,now):
    report=read(root/'market-demand.json',{})
    foods={r['sku'] for r in catalog if r.get('kind')=='food' and r.get('shelf_hours',0)>=48}
    verified={r.get('sku') for r in report.get('new_candidates',[]) if r.get('sku') not in foods}
    remaining=room(history,now)-len(current)
    return scanner_options(report,owners,live,skip|verified|{r['sku'] for r in current},history,now,remaining)

def plan_live(root,ctx,get,now):
    gas=ctx['policy']['TRIAL_GAS']
    recent=ctx['ops']['supply_total'](ctx['public'],ctx['owner_name'],now-WINDOW-180,now+2)
    history=reconcile(root,ctx['public'],recent,now,gas,ctx['basis'].get('exact'))
    used=sum(r['total']+r['gas'] for r in history.values() if r.get('bought_at',0)>now-HOUR)
    shared=ctx['separate']
    shared['demand_spent_before']=used
    shared['remaining']=max(0,shared['remaining']-used)
    context=ctx['floor_ctx'] or {}
    ordinary=ctx['brake']['remaining_credits']
    options=[]
    if context.get('wallet',0)>WALLET_MIN+gas and shared['remaining']>gas and ordinary>gas:
        live=get('/api/inventory')['units']
        sources=ctx['policy']['sales_and_cap'](ctx['public'],ctx['owner_name'],ctx['shop_url'],ctx['slot'])[0]
        market=get('/api/supply-prices')
        surge={x['sku'] for x in market['surge'] if x['factor']>1}
        owners=set(ctx['owner'])
        exclusion=read(root/'restock-exclusions.json',{})
        prevention=runpy.run_path('tools/restock_prevention_plan/logic.py')
        excluded=(set(exclusion.get('excluded',prevention['EXCLUDED_SEED'])) |
                  (set(exclusion.get('last_owner',()))-owners))-owners
        skip={sku for sku,_ in ctx['plan']}|surge|excluded
        rotation=read(root/'demand-rotation-153.json',{}).get('enabled') is True
        if rotation:
            feed=read(root/'demand-rotation-153-feed.json',{})
            row=feed.get('candidate') or {}
            qty,cap,stamp=row.get('qty'),row.get('budget_credits'),feed.get('checked_at')
            sku=row.get('sku')
            day,daily_slots,daily_cap,earlier=rotation_room(root,history,now)
            stocked=any(u.get('sku')==sku and u.get('grade') in ('A','B') and u.get('status','stock')=='stock'
                        and (u.get('expires_at') is None or u['expires_at']>now) for u in live)
            if (row.get('signal')=='market_scan_153' and type(stamp) is int and 0<=now-stamp<=360
                    and feed.get('day_start')==day and daily_slots>0
                    and qty==1 and type(cap) is int and min(cap,daily_cap)>gas and not earlier
                    and isinstance(sku,str) and sku not in skip|owners and not stocked
                    and not (root/'home-pay'/sku/'supply-payment.json').is_file()):
                options=[{**row,'budget_credits':min(cap,daily_cap),'day_start':day}]
        else:
            options=plan(root,ctx['catalog'],owners,live,sources,now,skip)
            options.extend(connected_scan(root,options,ctx['catalog'],owners,live,skip,history,now))
        candidates=[event({**r,'case_id':f"demand-{ctx['slot']}-{r['sku']}"},'candidate',now,
                          qty=r['qty'],signal=r['signal'],keyword=r['keyword'],
                          market_sales_6h=r.get('market_sales_6h'),market_sales_24h=r.get('market_sales_24h'),sale_median=r.get('sale_median')) for r in options]
        log(root,candidates)
    totals=Counter(r['status'] for r in history.values())
    report={'at':int(now),'slot':ctx['slot'],'candidates':options,'cases_by_status':dict(totals),
            'shared_trial_room':shared['remaining'],'brake_room':ordinary,
            'market_scan_cases':[{k:r.get(k) for k in ('case_id','sku','status','sale_median','sold','expired','net_credits')}
                                 for r in history.values() if r.get('signal')=='market_scan']}
    save(root/'demand-trial-summary.json',report)
    return {r['sku']:r for r in options}


def run(args,kit):
    return {'mode':'demand trial helper','quantity':2,'six_hour_sku_cap':MAX_SKUS,'shared_cap_credits':TRIAL_CAP}
