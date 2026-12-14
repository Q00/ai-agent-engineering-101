from collections import Counter
from fractions import Fraction
import json
from hashlib import sha256
from runpy import run_path
from math import ceil,isfinite

CAP=500000
KLEENEX="Ge7c7a1f6"
ZERO_SALES_TRIALS=('G0467ce40','G3c4127d8',KLEENEX)
# C-021 (12/13 owner "추천대로 ㄱㄱ"): owner-approved long trials, bought with no sales history, 2 per window,
# stopped once a first receipt sees 24h with no sale.
OWNER_TRIAL_1213=frozenset({'G0746760c','G65142db1','G096c38d0'})
HOUR=3600

def read(path,default):
    try:return json.loads(path.read_bytes())
    except (OSError,ValueError):return default

def write(path,value):
    draft=path.with_suffix('.tmp')
    draft.write_text(json.dumps(value)+'\n')
    draft.replace(path)

def long_skus(catalog):
    return {r['sku'] for r in catalog if r['sku']==KLEENEX or
            type(r.get('shelf_hours')) in (int,float) and r['shelf_hours']>=720}

def inventory_basis(units, skus, now):
    ab=Counter(); costs=[]; seen=set()
    for unit in units:
        sku=unit.get('sku'); identity=unit.get('unit'); expiry=unit.get('expires_at')
        if sku not in skus or unit.get('status','stock')!='stock' or unit.get('grade') not in ('A','B'):
            continue
        if expiry is not None:
            if type(expiry) not in (float,int) or not isfinite(expiry):return None,ab
            if expiry<=now:continue
        if not identity or identity in seen:
            continue
        seen.add(identity)
        cost=unit.get('cost')
        if type(cost) not in (int,float) or not isfinite(cost) or cost<=0:
            return None,ab
        costs.append(cost)
        ab[sku]+=1
    return ceil(sum(costs)),ab

def lane_plan(catalog,owner,units,score,excluded,confirmed,now,market24=None,trials=None,tissue_refunded=False, recovery=False):
    market24=market24 or {}
    trials=trials or {}
    scope=set(owner)&long_skus(catalog)
    selected=scope-set(excluded)
    held,ab=inventory_basis(units,scope,now)
    sales=score.get('items',{})
    left=max(0,CAP-held) if held is not None else 0
    plan=[]; journal=[]
    prior_trials={sku:row for sku,row in trials.items() if sku in ZERO_SALES_TRIALS and isinstance(row,dict)}
    trial_running=any(now-row['at']<6*HOUR for row in prior_trials.values() if type(row.get('at')) is int)
    for item in catalog:
        sku=item['sku']
        if sku not in selected:continue
        history=sales.get(sku,{})
        sold=history.get('sold')
        target=owner[sku]
        wanted=max(0,target-ab[sku])
        blocked=None
        qty=0
        price=item.get('list_price')
        market_sales=market24.get(sku,0)
        trial_candidate=(sku in ZERO_SALES_TRIALS and sold==0 and not ab[sku] and type(market_sales) is int and market_sales>=10)
        stockout_recovery=(recovery and sku not in ZERO_SALES_TRIALS and sold==0 and ab[sku]==0
                           and type(market_sales) is int and market_sales>=10)
        prior=prior_trials.get(sku)
        owner_trial=sku in OWNER_TRIAL_1213
        owner_prior=trials.get(sku) if owner_trial and isinstance(trials.get(sku),dict) else None
        if sku==KLEENEX and tissue_refunded:blocked='kleenex_refund_stop'
        elif (owner_prior and type(owner_prior.get('at')) in (int,float) and now-owner_prior['at']>=24*HOUR
              and max(owner_prior.get('last_sold',0),owner_prior['at'])<=now-24*HOUR):
            blocked='owner_trial_zero_24h'
        elif (sku==KLEENEX and prior and now-prior['at']>=24*HOUR and sold==0
              and max(prior.get('last_sold',0),prior['at'])<=now-24*HOUR):
            blocked='kleenex_zero_24h'
        elif sku in confirmed:blocked='other_lane_booked'
        elif not wanted:blocked='ab_target_met'
        elif sold==0 and prior:
            blocked=('trial_zero_next_scorecard' if score.get('at',0)>=prior['at']+6*HOUR
                     else 'trial_wait_next_scorecard')
        elif trial_candidate and trial_running:blocked='trial_one_sku_at_a_time'
        elif owner_trial:
            if type(price) is not int or price<=0:blocked='cost_estimate_missing'
            else:
                estimate=max(1,(3*price+3)//4)
                qty=min(wanted,2,left//estimate)
                if qty:
                    plan.append((sku,qty));left-=qty*estimate
                else:blocked='long_inventory_cap'
        elif recovery and (type(history.get('net_credits')) not in (int,float)
                           or not isfinite(history['net_credits'])):blocked='scorecard_unavailable'
        elif sold==0 and not (trial_candidate or stockout_recovery):blocked='sold_zero_6h'
        elif type(sold) is not int or sold<0:blocked='scorecard_missing'
        elif type(price) is not int or price<=0:blocked='cost_estimate_missing'
        else:
            estimate=max(1,(3*price+3)//4)
            qty=min(wanted,2 if trial_candidate else wanted,left//estimate)
            if qty:
                plan.append((sku,qty));left-=qty*estimate
                if trial_candidate:trial_running=True
            else:blocked='long_inventory_cap'
        journal.append({'sku':sku,'target':target,'ab':ab[sku],'sold_6h':sold,'wanted':wanted,
                        'qty':qty,'blocked':blocked,'market_sales_24h':market_sales,
                        'zero_sales_trial':bool(qty and trial_candidate),
                        'trial_received_at':prior['at'] if prior else None})
        if qty and stockout_recovery:
            journal[-1]['reason']='stockout_recovery'
        if owner_trial:
            journal[-1]['owner_trial_1213']=True
    return selected,held,plan,journal

def quote_check(units,quantity,median,now):
    if not isinstance(units,list) or len(units)!=quantity or any(not isinstance(u,dict) or u.get('grade') not in ('A','B','C') for u in units):
        return 'long_quote_grade_unknown'
    if not any(u['grade'] in ('A','B') for u in units):
        return 'long_needs_ab'
    for unit in units:
        if unit['grade']!='C':continue
        cost,life=unit.get('cost'),unit.get('expires_at')
        if type(cost) is not int or cost<=0 or median is None or median<=0 or 10*cost>7*median:
            return 'long_c_cost_over_limit_or_unproven'
        if type(life) not in (int,float) or not isfinite(life) or life-now<72*3600:
            return 'long_c_life_below_72h'
    return None

def targeted_grade(units, wanted, sku=None, c1_check=None):
    # C-020 (12/13 owner "ㅇㅇ 실시"): a rice lot of 2+ with exactly one C passes here only when that
    # C unit already passes quote_check (C cost <= median x 0.7, life >= 72h); any doubt keeps the old rejection.
    if (sku=='G08f8a849' and c1_check is not None and isinstance(units,list) and len(units)==wanted and len(units)>=2
            and all(isinstance(u,dict) and u.get('grade') in ('A','B','C') for u in units)
            and sum(u['grade']=='C' for u in units)==1):
        try:
            if c1_check(units) is True:
                return None
        except Exception:
            pass
    if (isinstance(units,list) and len(units)==wanted and all(isinstance(u,dict)
            and u.get('grade') in ('A','B','C') for u in units) and any(u['grade']=='C' for u in units)):
        return 'long_target_ab_only'
    return None


def guard_targeted(root, post, clock, slot, targets, record, c1_check=None):
    import httpx
    def guard(body):
        response=post(body)
        sku=body.get('sku')
        if response.status_code!=402 or sku not in targets:
            return response
        try:
            quote=response.json()
        except ValueError:
            return response
        units=quote.get('units')
        reason=targeted_grade(units,body.get('qty'),sku,c1_check) if quote.get('quote') else None
        if not reason:
            return response
        if reason=='long_target_ab_only' and _mixed_lot_accept(root,sku,units,clock(),slot):
            return response
        record(root,{'at':int(clock()),'slot':slot,'event':'long_quote','sku':sku,'qty':body.get('qty'),
                     'accepted':False,'reason':reason,'grades':[u['grade'] for u in units]})
        return httpx.Response(422,json={'error':reason})
    return guard


def recover_scorecard(root, score):
    items=score.get('items',{})
    if type(score.get('net_credits')) in (int,float):
        return items
    # The publisher can null every row. Recover only from its exact shared source.
    try:
        with (root/'week1/sku-scorecard.jsonl').open(encoding='utf-8') as cards:
            for line in cards:
                try:
                    card=json.loads(line)
                    encoded=json.dumps(card,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()
                except ValueError:
                    continue
                if sha256(encoded).hexdigest()!=score.get('version') or card.get('window_h')!=6:
                    continue
                amounts={r['sku']:round(1000*r['net']) for r in card['rows']
                         if type(r.get('net')) in (int,float) and isfinite(r['net'])}
                return {sku:{**row,'net_credits':amounts.get(sku,row.get('net_credits'))}
                        for sku,row in items.items()}
    except OSError:
        pass
    return items


def setup(root,context,inventory,owner,blocked,now,shop):
    start=read(root/'long-restock-policy.json',{}).get('starts_at',0)
    if not 0<start<=now:return {}
    score=read(root/'long-restock-scorecard.json',{})
    fresh=-60<=now-score.get('at',0)<=6*3600+900
    recovery=strategy_on(root,'long_restock_114','long-restock-114.json')
    if recovery and fresh:
        score={**score,'items':recover_scorecard(root,score)}
    ref=read(root/'c-prevention-market.json',{})
    market24=ref.get('market_sales_24h',{}) if -60<=now-ref.get('at',0)<=900 else {}
    trial_path=root/'long-restock-zero-trials.json'
    trial_prior=read(trial_path,{})
    aliases=context.get('basis',{}).get('aliases',())
    trial_rules=run_path('tools/restock_long_trial_state/logic.py')
    trials=trial_rules['reconcile_trials'](trial_prior,context['public'],shop,now,aliases)
    bought_tissue=trials['confirmed'].get(KLEENEX)
    stopped_tissue=bool(trials.get('kleenex_refund_stop') or trial_rules['refund_stop'](context['public'],
        read(root/'refund-journal.json',{}),shop,bought_tissue,aliases))
    if stopped_tissue:
        trials['kleenex_refund_stop']=True
    selected,held,ordered,rows=lane_plan(context['catalog'],owner,inventory,score if fresh else {},
                                      blocked,{s for s,_ in context['confirmed']},now,market24,trials['confirmed'],
                                      stopped_tissue,recovery)
    journal_path=root/'long-restock-debits.json'
    raw=read(journal_path,{})
    debit={key:ts for key,ts in raw.items() if type(ts) is int and now-7200<=ts<=now+2}
    brake=context['brake']
    if debit:
        rolling=context['ops']['supply_total'](context['public'],shop,now-3600,now+2)
        key=context['key']
        earlier=sum(r['total'] for r in rolling if key(r) in debit and key(r) not in context['record'])
        brake['bought_60m_before_credits']=max(0,brake['bought_60m_before_credits']-earlier)
        brake['remaining_credits']=max(0,brake['cap_credits']-brake['bought_60m_before_credits'])
        brake['regular_actual']=max(0,brake['regular_actual']-sum(r['total'] for r in context['receipts'] if key(r) in debit))
    state_path=root/'long-restock-safety.json'
    state=read(state_path,{})
    stopped=state.get('reason') if state.get('starts_at')==start else None
    if stopped=='inventory_cost_over_300' or (state.get('partial_scorecard_114') and not recovery):stopped=None
    net=score.get('net_credits')
    if recovery:
        known=[r['net_credits'] for r in score.get('items',{}).values()
               if type(r.get('net_credits')) in (int,float) and isfinite(r['net_credits'])]
        net=sum(known) if known else None
    if not stopped and (held is not None and held>CAP or fresh and type(net) in (float,int) and net<0):
        stopped='inventory_cost_over_500' if held is not None and held>CAP else 'loss_in_six_hour_scorecard'
        safety={'starts_at':start,'at':int(now),'reason':stopped,'held_credits':held,'net_6h':net}
        if recovery and stopped=='loss_in_six_hour_scorecard' and type(score.get('net_credits')) not in (int,float):
            safety['partial_scorecard_114']=True
        write(state_path,safety)
    available=fresh and held is not None and type(net) in (int,float)
    if not stopped:
        for lane in ('floor','regular','trial'):
            context[lane]=[(s,n) for s,n in context[lane] if s not in selected]
        context['trial_skus']=set(context.get('trial_skus',()))-selected
        context['demand']={s:v for s,v in context.get('demand',{}).items() if s not in selected}
    active=not stopped and available
    if not active:
        ordered=[]
        for row in rows:
            if row['wanted'] and row['blocked']!='sold_zero_6h':
                row['qty']=0
                row['blocked']=stopped or ('inventory_cost_unproven' if held is None else 'scorecard_unavailable')
    snapshot={'at':int(now),'slot':context['slot'],'orders':ordered,'rows':rows,'separate_skus':sorted(selected) if not stopped else [],
              'held_credits':held,'cap_credits':CAP,'room_credits':max(0,CAP-held) if active else 0,
              'net_6h_credits':net,'scorecard_at':score.get('at'),'rolled_back':stopped,'spent_credits':0}
    if active:
        planned={r['sku']:r['qty'] for r in rows if r['zero_sales_trial'] or r.get('owner_trial_1213') and r['qty']}
        if planned:
            slot=str(context['slot'])
            end=context['end']
            previous=trials['pending'].get(slot,{}).get('orders',{})
            trials['pending'][slot]={'start':context['slot'],'end':end,'orders':{**previous,**planned}}
    if trials!=trial_prior:
        write(trial_path,trials)
    brake['long_stock']=snapshot
    with (root/'long-restock-windows.jsonl').open('a',encoding='utf-8') as out:
        out.write(json.dumps(snapshot)+'\n')
    return {'rows':snapshot,'debit':debit}

def remember(root,key,now):
    path=root/'long-restock-debits.json'
    entries={k:t for k,t in read(path,{}).items() if type(t) is int and now-7200<=t<=now+2}
    write(path,{**entries,key:int(now)})

def run(args,kit):
    return {'supported':'long-stock certified inventory cap','cap_credits':CAP}


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()


def _mixed_lot_accept(root, sku, units, now, slot=None):
    """Ask the one mixed C lot decision (restock_quote_economics.mixed_lot_gate). Off -> False."""
    try:
        import json as _json
        from pathlib import Path as _Path
        marker = _json.loads((_Path(root) / 'mixed-lot-autonomy.json').read_bytes())
        if not isinstance(marker, dict) or marker.get('enabled') is not True:
            return False
        from runpy import run_path as _run_path
        gate = _run_path('tools/restock_quote_economics/logic.py')['mixed_lot_gate']
        return gate(root, sku, units, now, slot) is True
    except Exception:
        return False
