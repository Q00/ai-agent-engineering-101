from collections import Counter
from fractions import Fraction
import json
from runpy import run_path
from math import isfinite

EGG='Gab7c8b3d'
PRIMARY_EGG_WINDOW_CAP=4
FRESH=(EGG,'G159be1f8','G0746760c','G02f9f99c','G5c96ee78','G0d8316fb','G045659e8','G82c2dc86')


SHORT_FISH={'G0d8316fb','G045659e8','G82c2dc86'}
# C-013 (owner 12/12 "품절기회비용 더 크면 더 매입"): keep A/B stock for 3h of max(2h/2, 1h) sales.
C013_COVER={'G08f8a849':6,'Gab7c8b3d':6,'G045659e8':6,'G159be1f8':6,'G5c96ee78':3,'G82c2dc86':3}


def c013_wanted(sku, wanted, sold_2h, sold_1h, plan_stock, owner_target):
    cap=C013_COVER.get(sku)
    if cap is None or type(owner_target) is not int:
        return wanted
    rate=max(Fraction(sold_2h,2),Fraction(sold_1h))
    target=-((-rate*3)//1)
    return max(wanted,min(cap,max(0,min(target,owner_target)-plan_stock)))
PEAK_TRIAL_SKUS=('G02f9f99c','Gab7c8b3d','G5c96ee78')
PEAK_TRIAL_WINDOWS=((1795757940,1795758240),(1795759140,1795759440))


def peak_trial_wanted(slot,sku,wanted,headroom):
    if not wanted or sku not in PEAK_TRIAL_SKUS or not any(lo<=slot<hi for lo,hi in PEAK_TRIAL_WINDOWS):
        return wanted
    return min(max(0,headroom),(3*wanted+1)//2)


def primary_budget(brake, slot, policy, risk, daily=None, *, boosted=False):
    if isinstance(daily,dict) and -180<=slot-daily.get('at',0)<=900 and type(daily.get('sold_cost')) is int:
        cost=max(brake['sold_cost_60m'],Fraction(daily['sold_cost'],24))
        multiplier=Fraction(5,2) if boosted else Fraction(3,2)
        cap=int(cost*multiplier)
        brake['primary_sold_cost_24h']=daily['sold_cost']
        brake['primary_sold_cost_24h_missing']=daily.get('missing_cost',0)
        brake['primary_cap_credits']=cap
        brake['live_primary_allocation']=True
        return max(0,cap-brake['bought_60m_before_credits']),str(float(multiplier))
    base=brake['remaining_credits']
    night=(slot+32400)%86400//60
    night=night>=1380 or night<390
    nominal=12 if night else 15
    same=risk.get('starts_at')==policy.get('starts_at')
    safe=(same and -60<=slot-risk.get('at',0)<=900 and
          risk.get('reliable') and not risk.get('rollback_at') and
          (slot<policy['starts_at']+21600 or risk.get('full_window')))
    extra=max(0,brake['sold_cost_60m']*nominal//10-brake['bought_60m_before_credits'])
    return (max(base,extra),str(nominal/10)) if safe else (base,'1.0' if night else '1.2')


def egg_expectation(units, evidence, now):
    if not isinstance(evidence,dict) or not -120<=now-evidence.get('at',0)<=3900:
        return None
    sold,expired=evidence.get('c_sold'),evidence.get('c_expired')
    if any(type(v) is not int or v<0 for v in (sold,expired)):
        return None
    net=evidence.get('grade_net',{})
    if not isinstance(net,dict) or any(type(net.get(u['grade'])) not in (int,float)
                                      or not isfinite(net[u['grade']]) for u in units):
        return None
    if any(type(u.get('cost')) is not int or u['cost']<=0 or type(u.get('expires_at')) not in (int,float)
           or not isfinite(u['expires_at']) or u['expires_at']<=now for u in units):
        return None
    p=Fraction(sold,sold+expired) if sold+expired>=4 else Fraction(2,5)
    gas=Fraction(205,len(units))
    return sum(p*Fraction(str(net['C']))-(1-p)*(u['cost']+gas) if u['grade']=='C'
               else Fraction(str(net[u['grade']])) for u in units)


def priority(context, inventory, owner, aliases, excluded, now, config, policy=None, reference=None,
             checkout=None, *, boosted=False):
    if not config.get('enabled') or now < config.get('starts_at',0):
        return []
    variants=config.get('sku',{})
    force={sku for sku in FRESH if sku in owner and variants.get(sku,True) and sku not in excluded}
    unavailable={sku for sku,_ in context['confirmed']}
    force-=unavailable
    if not force:return []
    sold=Counter()
    sold_1h=Counter()
    market=Counter()
    for row in context['public']:
        if row.get('kind')!='settle' or not now-7200<row['ts']<=now:
            continue
        data=row['data']
        sku=data.get('sku')
        if sku not in force:
            continue
        market[sku]+=1
        if data.get('grade') in ('A','B') and str(data.get('shop') or '').rstrip('/').casefold() in aliases:
            sold[sku]+=1
            if now-3600<row['ts']:sold_1h[sku]+=1
    live_ab=[row for row in inventory if row.get('sku') in force and row.get('grade') in ('A','B')
             and row.get('status','stock')=='stock' and (row.get('expires_at') or now+1)>now]
    try:
        blocked_ab,unknown_ab=checkout(live_ab,context.get('market',{}),now) if checkout else (set(),set())
    except (OSError,ValueError,TypeError,KeyError,ImportError,AttributeError):
        blocked_ab,unknown_ab=set(),{row.get('unit') for row in live_ab}
    stock=Counter(row['sku'] for row in live_ab
                  if row.get('unit') not in blocked_ab and row.get('unit') not in unknown_ab)
    unsellable=Counter(row['sku'] for row in live_ab if row.get('unit') in blocked_ab)
    unverified=Counter(row['sku'] for row in live_ab if row.get('unit') in unknown_ab)
    estimates={r['sku']:max(1,(3*r['list_price']+3)//4)
               for r in context['catalog'] if type(r.get('list_price')) is int and r['list_price']>0}
    remaining=[(sku,qty) for sku,qty in context['regular'] if sku not in force]
    brake=context['brake']
    daily=(reference or {}).get('sold_cost_24h',{})
    daily_ab=daily.get('ab_sales') if isinstance(daily,dict) and -180<=now-daily.get('at',0)<=900 else None
    prior_cap=brake['remaining_credits']
    left=prior_cap
    statistics={}
    if policy:
        left,multiplier=primary_budget(brake,context['slot'],policy,reference.get('primary_brake_risk',{}),
                                       reference.get('sold_cost_24h'),boosted=boosted)
        brake['primary_remaining_credits']=left
        brake['primary_multiplier']=multiplier
        statistics=reference.get('primary_statistics',{})
    initial=left
    blocked_plan=brake.get('blocked_plan',{})
    def evidence(sku):
        stats=statistics.get(sku,{})
        if not -120<=now-stats.get('at',0)<=3900:
            return None,None,0
        share,net=stats.get('share'),stats.get('ab_net')
        return share,net,market[sku]*share*net if share is not None and net is not None else 0
    def local_demand(sku, share, day_units):
        return (config.get('local_share_minimum') is True
                and blocked_plan.get(sku,{}).get('reason')=='24h_min_market_sales'
                and type(share) in (int,float) and isfinite(share) and .5<=share<=1
                and type(day_units) is int and day_units>=5)
    def order(sku):
        if policy:
            share,net,expected=evidence(sku)
            units=daily_ab.get(sku,0) if isinstance(daily_ab,dict) else None
            if local_demand(sku,share,units) and type(net) in (int,float):
                expected=max(expected,units*net/12)
            return stock[sku]+unverified[sku]>0,-expected,FRESH.index(sku)
        return -sold[sku],stock[sku]+unverified[sku],FRESH.index(sku)
    plan=[]
    for sku in sorted(force,key=order):
        plan_stock=stock[sku]+unverified[sku]
        substitute=market[sku]//4 if not sold[sku] and not plan_stock else 0
        window_cap=PRIMARY_EGG_WINDOW_CAP if sku==EGG else 2
        buffer=2 if sku==EGG else 1
        wanted=min(window_cap,max(0,min(owner[sku],max(sold[sku],substitute)+buffer)-plan_stock))
        day_units=daily_ab.get(sku,0) if isinstance(daily_ab,dict) else None
        if plan_stock==0 and type(day_units) is int:
            wanted=min(window_cap,owner[sku],max(1,(day_units+11)//12))
        base_wanted=wanted
        wanted=peak_trial_wanted(context['slot'],sku,wanted,owner[sku]-plan_stock)
        if sku==EGG:
            wanted=min(wanted,window_cap)
        pre_c013=wanted
        wanted=c013_wanted(sku,wanted,sold[sku],sold_1h[sku],plan_stock,owner[sku])
        skip=blocked_plan.get(sku,{}).get('reason')
        share,net,expected=evidence(sku)
        local=local_demand(sku,share,day_units)
        fish_room=None
        if local and sku in SHORT_FISH:
            fish_room=max(0,2-sum(row['qty'] for row in context.get('receipts',()) if row['sku']==sku))
            wanted=min(wanted,fish_room)
        eligible=skip in (None,'c_stock_cap') or local
        cost=estimates.get(sku)
        budget_before=left
        live=brake.get('live_primary_allocation',False) or (local and plan_stock==0)
        qty=(wanted if live else min(wanted,left//(cost+205))) if eligible and cost is not None else 0
        reason=None
        if wanted and not qty:
            if not eligible:reason=skip
            elif cost is None:reason='catalog_cost_unavailable'
            else:reason='brake_allocation' if initial>=cost+205 else 'brake_cap'
        if qty and not live:
            left-=qty*cost+205
        plan.append({'sku':sku,'stock_ab':stock[sku],'unsellable_ab':unsellable[sku],
                     'unverified_ab':unverified[sku],'sold_ab_2h':sold[sku],'wanted':wanted,'qty':qty,
                     'market_sold_2h':market[sku],'market_fallback_units':substitute,
                     'shop_share_24h':share,'ab_unit_net_24h':net,'expected_credits':expected,
                     'brake_before':budget_before,'needed_for_one':cost+205 if cost is not None else None,
                     'blocked':reason,'stockout_guarantee':live and plan_stock==0 and qty>0,
                     'own_ab_sales_24h':day_units,
                     **({'c013_sold_1h':sold_1h[sku],'c013_pre_wanted':pre_c013} if sku in C013_COVER else {}),
                     **({'local_share_minimum':True,'local_minimum_ab':5,
                         'supply_max_qty':fish_room} if local else {}),
                     **({'peak_trial_base_wanted':base_wanted,'peak_trial_wanted':wanted}
                        if sku in PEAK_TRIAL_SKUS and any(lo<=context['slot']<hi for lo,hi in PEAK_TRIAL_WINDOWS)
                        else {}),
                     'demand_basis':'24h_ab_sales' if plan_stock==0 and type(day_units) is int else '2h_ab_sales'})
    left=max(0,prior_cap-(initial-left))
    ordinary=[]
    for sku,qty in remaining:
        cost=estimates.get(sku)
        if cost is None:continue
        take=min(qty,max(0,(left-205)//cost))
        if take:
            ordinary.append((sku,take))
            left-=take*cost+205
    context['regular']=[(r['sku'],r['qty']) for r in plan if r['qty']]+ordinary
    context['floor']=[(sku,qty) for sku,qty in context['floor'] if sku not in force]
    # Primary SKUs share the brake even when an existing trial also lists them.
    context['trial']=[(sku,qty) for sku,qty in context['trial'] if sku not in force]
    if 'trial_skus' in context:
        context['trial_skus']=set(context['trial_skus'])-force
    for sku in force:
        (context.get('floor_report') or {}).get('planned',{}).pop(sku,None)
    return plan


def annotate(root, context, units, owner, aliases, blocked, now, policy=None, reference=None):
    path=root/'primary-ab-experiment.json'
    if not path.is_file():return
    try:config=json.loads(path.read_bytes())
    except (OSError,ValueError):return
    try:local=json.loads((root/'primary-local-demand.json').read_bytes())
    except (OSError,ValueError):local={}
    started=local.get('starts_at')
    if type(started) is int and 0<started<=now:
        config={**config,'local_share_minimum':True}
    rows=priority(context,units,owner,aliases,blocked,now,config,policy,reference,
                  checkout=run_path("tools/restock_payable_ab/logic.py")["checkout_ab"],
                  boosted=(root/'primary-brake-133.json').is_file())
    if rows:
        context['brake']['primary_ab']=rows
        with (root/'primary-ab-windows.jsonl').open('a',encoding='utf-8') as file:
            file.write(json.dumps({'at':int(now),'slot':context['slot'],'rows':rows,
                       'brake_cap':context['brake']['remaining_credits'],
                       'primary_cap':context['brake'].get('primary_remaining_credits'),
                       'primary_multiplier':context['brake'].get('primary_multiplier'),
                       'primary_cap_credits':context['brake'].get('primary_cap_credits'),
                       'sold_cost_24h':context['brake'].get('primary_sold_cost_24h')})+'\n')


def run(args,kit):
    if args.get('op')=='peak_trial_fixture' and kit.testing:
        return dict(wanted=peak_trial_wanted(args['slot'],args['sku'],args['wanted'],args['headroom']))
    return {'policy':'primary A/B small lots under the existing brake'}
