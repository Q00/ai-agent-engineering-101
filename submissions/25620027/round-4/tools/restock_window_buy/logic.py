"""A pre-payment sale-cap test for an immutable market supply quote."""
from dataclasses import dataclass
from hashlib import sha256

GRADES=frozenset({'A','B','C'})


@dataclass(frozen=True)
class LotDecision:
    blocked: tuple
    eligible: tuple
    unknown: tuple

    @property
    def requote_qty(self):
        return len(self.eligible) if self.blocked and not self.unknown else 0


def positive(value):
    return type(value) is int and value>0


def evaluate(order, offer, metadata, fees, floor_amount, sell_caps):
    """Never filter or pay a subset of the returned quote. Inspect its terms only."""
    sku,qty=order.get('sku'),order.get('qty')
    token,units=offer.get('quote'),offer.get('units')
    if (not isinstance(sku,str) or not positive(qty) or not isinstance(token,str)
            or not token.startswith('q-') or not isinstance(units,list) or len(units)!=qty
            or any(not isinstance(unit,dict) or unit.get('sku',sku)!=sku for unit in units)):
        return None
    identities=[unit.get('unit') or unit.get('id') for unit in units]
    if (any(not isinstance(uid,str) or not uid for uid in identities)
            or len(set(identities))!=qty or not positive(offer.get('total'))
            or any(not positive(row.get('cost')) or row.get('grade') not in GRADES for row in units)
            or offer['total']<sum(row['cost'] for row in units)):
        return None
    blocked,eligible,unknown=[],[],[]
    for uid,unit in zip(identities,units):
        grade=unit['grade']
        caps=sell_caps({**unit,'sku':sku})
        floor=floor_amount(unit,metadata,fees,qty)
        observed={'unit':sha256(uid.encode()).hexdigest()[:12],'grade':grade,
                  'cost':unit['cost'],'floor':floor}
        if (not positive(floor) or not isinstance(caps,dict) or caps.get('verified') is not True
                or not positive(caps.get('market')) or not positive(caps.get('grade'))
                or 'owner' not in caps or (caps['owner'] is not None and not positive(caps['owner']))):
            unknown.append(observed)
            continue
        caps={k:caps[k] for k in ('market','grade','owner')}
        high=min(v for v in caps.values() if v is not None)
        facts={**observed,'effective_ceiling':high,'caps':caps}
        if floor>high:
            blocked.append(facts)
        elif grade in ('A','B'):
            eligible.append(facts)
    return LotDecision(tuple(blocked),tuple(eligible),tuple(unknown))


def before_payment(post, order, metadata, fees, floor_amount, sell_caps, enabled, record):
    """Attach only a count to the rejection; never amend the quoted units or amount."""
    import httpx
    response=post(order)
    if not enabled or response.status_code!=402:
        return response
    try:
        quoted=response.json()
    except ValueError:
        return response
    if not isinstance(quoted,dict):
        return response
    decision=evaluate(order,quoted,metadata,fees,floor_amount,sell_caps)
    if decision is None or not decision.blocked:
        return response
    token=quoted['quote']
    qty=decision.requote_qty
    try:
        record({'sku':order['sku'],'quote_digest':sha256(token.encode()).hexdigest()[:12],
                'event':'supply_sellable_floor','blocked':list(decision.blocked),
                'eligible_ab':list(decision.eligible),'unknown':list(decision.unknown),'requote_qty':qty})
    except OSError:
        qty=0
    evidence=(token,qty)
    return httpx.Response(422,json={'error':'floor_above_effective_sell_ceiling'},
                          extensions={'restock_sellable_requote':evidence})


def allowed_requote(order, response, *, pending, now, closes_at, wait, used, cap_allowed, single_unit=False):
    """The existing quote throttle must permit this new, independently checked quote."""
    proof=response.extensions.get('restock_sellable_requote')
    if not isinstance(proof,tuple) or len(proof)!=2:
        return None
    token,qty=proof
    requested=order.get('qty')
    if (response.status_code!=422 or pending or used or not cap_allowed
            or not positive(requested) or not positive(qty) or not qty<requested
            or not isinstance(token,str) or not token.startswith('q-')
            or type(wait) not in (int,float) or wait<0 or now+wait>=closes_at-30):
        return None
    return {'sku':order['sku'],'qty':1 if single_unit else qty},token


def rollback_due(observed_minutes, baseline_minutes, *, comparable, primary=True):
    """A completed comparable primary-stockout window must exceed twice baseline."""
    if not comparable or not primary:
        return False
    if (type(observed_minutes) not in (int,float) or type(baseline_minutes) not in (int,float)
            or not (0<=observed_minutes<=24*60 and 0<baseline_minutes<=24*60)):
        return False
    return observed_minutes>2*baseline_minutes

def window_requote(window_buy, payment, window_state, state_file, save, coin, quote, get, kit,
                   scope, order, cap, clock, pause, end, quote_policy, seen_quotes, single_unit=False):
    """Reuse the official wallet deadline and leave accounting in the regular buy loop."""
    import httpx
    from pathlib import Path
    try:root=Path(state_file).parent
    except TypeError:root=Path(scope).parent.parent
    if (root/'close-liquidation.json').is_file():
        close=runpy.run_path('tools/shop_checkout_pricing/logic.py')
        if close['l4_stop'](root,clock()):return payment
        coin=close['l4_guarded_coin'](root,coin)
    attempted = window_state.get('sellable_floor_requote_skus', [])
    if not isinstance(attempted, list):
        return payment
    wait = quote_policy['REQUOTE_WAIT']
    decision = allowed_requote(order, payment, pending=(scope/'supply-payment.json').is_file(),
                              now=clock(), closes_at=end, wait=wait, used=order['sku'] in attempted,
                              cap_allowed=positive(cap),single_unit=single_unit)
    if decision is None:
        return payment
    smaller, old_token = decision
    pause(wait)
    if clock() >= end-30 or (scope/'supply-payment.json').is_file():
        return payment
    window_state['sellable_floor_requote_skus'] = [*attempted, order['sku']]
    save(state_file, window_state)

    def checked(body):
        response = quote(body)
        if response.status_code != 402 or body.get('sku') is None:
            return response
        try:
            data = response.json()
            token, total = data['quote'], data['total']
            units = data['units']
            valid = (isinstance(token, str) and token.startswith('q-') and token != old_token
                     and isinstance(units, list) and len(units) == smaller['qty']
                     and all(unit.get('grade') in ('A', 'B') and
                             unit.get('sku', smaller['sku']) == smaller['sku'] for unit in units)
                     and positive(total) and total <= cap)
        except (ValueError, KeyError, TypeError, AttributeError):
            valid = False
        if not valid:
            return httpx.Response(422, json={'error':'sellable_requote_invalid'})
        response.extensions['rice_requote_verified'] = (token, total)
        return response

    return window_buy(coin, checked, get, kit, scope, smaller, cap, clock, pause, old_token,
                      end, seen_quotes)

import json
import runpy
import httpx
from email.utils import parsedate_to_datetime

def primary_egg_order(sku, primary, is_floor, egg_sku):
    return sku == egg_sku and sku in primary and not is_floor


def priority_at(priority_end):
    return priority_end[0] if isinstance(priority_end,list) else priority_end


def ordinary_orders(orders, floor, late=(), *, early=(), priority_end=None):
    index=0
    while index<len(orders) and (priority_end is None or index<priority_at(priority_end)):
        yield index,orders[index],False
        index+=1
    for order in early:
        yield index,order,False
    while index<len(orders):
        yield index,orders[index],False
        index+=1
    for sku,entry in floor.items():
        yield index,(sku,entry['qty'],None),True
        index+=1
    for order in late:
        yield index,order,False


def queued_orders(orders, floor, late=(), *, early=(), priority_end=None, delayed=None,
                  carry=(), quote_ready=None, end=None):
    for order in carry:
        yield 0,order,False
    regular=ordinary_orders(orders,floor,late,early=early,priority_end=priority_end)
    if delayed is None or quote_ready is None:
        yield from regular
        for order in delayed or ():
            yield len(orders),order,False
        return
    for current in regular:
        while delayed:
            next_ready=min(range(len(delayed)),key=lambda i:delayed[i][2][3])
            if quote_ready()<delayed[next_ready][2][3] or quote_ready()>=end-30:
                break
            yield current[0],delayed.pop(next_ready),False
        yield current
    while delayed:
        next_ready=min(range(len(delayed)),key=lambda i:delayed[i][2][3])
        if max(quote_ready(),delayed[next_ready][2][3])>=end-30:
            break
        yield len(orders),delayed.pop(next_ready),False


def c019_cover_sort(head,root,get,now):
    import sqlite3
    units=get('/api/inventory')['units']
    skus={sku for sku,_,_ in head}
    stock={sku:0 for sku in skus}
    for r in units:
        if (r['sku'] in skus and r.get('status','stock')=='stock' and r.get('grade') in ('A','B')
                and (type(r.get('expires_at')) not in (int,float) or r['expires_at']>now+1800)):
            stock[r['sku']]+=1
    con=sqlite3.connect('file:'+str(root/'trades.sqlite3')+'?mode=ro',uri=True,timeout=2)
    try:
        sold=dict(con.execute("select ref,coalesce(sum(units),0) from events where kind='sale' and grade in ('A','B') and ts>=? group by ref",(int(now)-10800,)).fetchall())
    finally:
        con.close()
    hours={sku:stock[sku]/max((sold.get(sku) or 0)/3,1.0) for sku in skus}
    head=sorted(head,key=lambda o:hours[o[0]])
    return head,[[sku,round(hours[sku],2)] for sku,_,_ in head]


def c016_cover_room(row):
    if not isinstance(row,dict):return 0
    s2,s1,ab,unv=(row.get(k) for k in ('sold_ab_2h','c013_sold_1h','stock_ab','unverified_ab'))
    if not all(type(v) is int and v>=0 for v in (s2,s1,ab)):return 0
    unv=unv if type(unv) is int and unv>=0 else 0
    return max(0,max((3*s2+1)//2,3*s1)-ab-unv)


def keep_egg_lot(sku, qty, primary_egg, floor):
    if not primary_egg:
        return False
    if qty>2:
        return True
    row=floor.get(sku,{})
    stock=row.get('stock_ab')
    return qty==2 and row.get('raised_178') is True and row.get('target')==5 and type(stock) is int and stock<5


STOP_LABEL={'market_429':'market_429_sku_stopped','repeat_unit':'repeat_unit_sku_stopped','rotation_done':'rotation_done_sku_stopped'}


def record_requote_plan(root, record, slot, clock, sku, outcome, reason, qty=1):
    record(root,{'at':int(clock()),'slot':slot,'event':'primary_requote_plan','sku':sku,
                 'outcome':outcome,'reason':reason,'qty':qty})


EARLY_AB_REQUOTE={'G82c2dc86','G045659e8','Gab7c8b3d','G159be1f8'}

def floor_order_159(entry, receipts, received, brake, spent_now, open_spent, open_lots, gas):
    bought, bought_ab=received
    qty=min(entry['room']-bought,entry['qty']-bought_ab)
    sold=brake.get('sold_cost_60m')
    prior=brake.get('bought_60m_before_credits')
    bar=brake.get('remaining_credits')
    if any(type(n) is not int or n<0 for n in (sold,prior,bar)) or brake.get('unproven_sold_units')!=0:
        return 0,0
    bump=max(0,spent_now-open_spent)+(max(0,len(receipts)-open_lots)+1)*gas
    if entry.get('raised_178') is True:
        multiplier=entry.get('budget_multiplier',1.5)
        cap=(sold*2 if multiplier==2 else sold*3//2)
        return max(0,qty),max(0,cap-prior-open_spent-open_lots*gas-bump)
    return max(0,qty),max(0,min(bar,sold*6//5-prior)-bump)


def buy_window(result,root,get,post,kit,clock,pause,floor_tool,reservation,supply,final_policy,observer,
               state, file, end, slot, spent, limit, plan,
               blocked, regular_cap, receipts, regular_new, owner_left, confirmed, floor,
               regular, trial, turn, protected, public, now, market,
               catalog, booked, brake, floor_ctx, floor_report, separate, trial_skus,
               key, record, charges, since, ops, coin, policy,
               ledger, basis, owner, floor_report_args, demand=None, trial_tool=None, liquidation=None,
               ):
    if (root/'close-liquidation.json').is_file():
        close=runpy.run_path('tools/shop_checkout_pricing/logic.py')
        if close['l4_stop'](root,clock()):return {**result,'liquidation_deferred':'new_supply_stopped'}
    read,save,history,supply_total,remember,gas_proof,live_plan=(ops[k] for k in (
        'read','save','history','supply_total','remember','gas_proof','live_plan'))
    quote_policy=runpy.run_path('tools/restock_supply_execution_quote/logic.py')
    bind_quote=quote_policy['bind']
    attempt=runpy.run_path('tools/restock_supply_attempt/logic.py')
    stockout_order=quote_policy.get('stockout_order')
    attack_order=quote_policy.get('attack_order')
    floor_skus={sku for sku,_ in floor}
    separate_long=brake.get('long_stock',{})
    long_orders=separate_long.get('orders',())
    long_skus={sku for sku,_ in long_orders}
    long_functions=runpy.run_path('tools/restock_long_stock/logic.py') if long_skus else {}
    payday,catalog_map,sale_ab,signal=floor_report_args
    if observer:observer['append'](root,slot,'window',int(clock()),closes_at=end)
    gas=(205*10**15+market['credit_wei']-1)//market['credit_wei']
    if payday:result['purchase_brake']['payday']=final_policy['payday_room'](payday,public,kit.name,gas)
    state.update(next_at=end+2,spent=spent); save(file,state)
    remember(root,slot,end,len(plan),receipts,limit,end+2,brake)
    if blocked:return {**result,'error':'prior supply payment needs reconciliation'}
    fish=floor_tool['FISH']
    fish_hours=floor_tool["fish_floor_hours"](root,fish,clock()) if floor_skus.intersection(fish) else 12
    floor_report['fish_minimum_hours']=fish_hours
    regular_spent=sum(x['total'] for x in receipts if x['sku'] not in owner)
    goods={r['sku'] for r in catalog if r['kind']=='goods'}
    estimate={r['sku']:max(1,(3*r['list_price']+3)//4) for r in catalog if type(r.get('list_price')) is int}
    opening_spent=spent
    view_seen_by_sku = {}
    view_mode = 'current_effective'
    try:
        view_settings = read(root/'unified-buy-view-settings.json', {})
        if view_settings.get('price_cap_owner') == 'configured_owner':
            view_mode = 'configured_owner'
    except Exception:
        pass
    opening_lots=len(receipts)
    demand=demand or {}
    discount=runpy.run_path('tools/shop_reservation_trial_book/logic.py') if (root/'reservation-discount-trial.json').is_file() else None
    ranked=final_policy['rank'](regular+trial,catalog_map,sale_ab,signal,turn)
    ranked,primary=attempt['primary_order'](ranked,regular,brake)
    split=next((i for i,(sku,_) in enumerate(ranked) if sku in trial_skus),len(ranked))
    ordered=ranked[:split]+[(sku,r['qty']) for sku,r in demand.items()]+ranked[split:]
    priority_orders=[pair for pair in ordered if pair[0] in primary]
    other_orders=[pair for pair in ordered if pair[0] not in primary]
    pending_spent=0
    pending_skus=set(result.get('isolated_pending_skus',()))
    primary_plan=confirmed+floor+priority_orders
    orders=[(sku,qty,None) for sku,qty in primary_plan+list(long_orders)+other_orders]
    fast_requote=strategy_on(root,'rice_requote_116','rice-requote-116.json')
    unit_requote=fast_requote and strategy_on(root,'rice_requote_116','rice-requote-unit-116.json')
    retry_event='rice_requote_unit' if unit_requote else 'rice_requote'
    rotation_204=unit_requote and strategy_on(root,'rice_requote_rotation_204','rice-requote-rotation-204.json')
    rice_open_qty={}
    rice_front_204=rice_front_stockout(root,separate_long,long_orders)
    # C-015 (12/12): rice long and egg take the first quotes of every window; nothing else changes.
    rice_front_204=rice_front_204 or 'G08f8a849' in [sku for sku,_ in long_orders]
    primary_rotation_204=strategy_on(root,'primary_requote_rotation_204','primary-requote-rotation-204.json')
    primary_open_qty={}
    primary_rotated=set()
    if rice_front_204:
        orders.insert(0,orders.pop(len(primary_plan)+[sku for sku,_ in long_orders].index('G08f8a849')))
    egg_at=next((i for i,(sku,_,_) in enumerate(orders[:len(primary_plan)+(1 if rice_front_204 else 0)]) if sku=='Gab7c8b3d'),None)
    if egg_at is not None:
        orders.insert(1 if rice_front_204 else 0,orders.pop(egg_at))
    # C-019 (12/12): primary block runs shortest A/B cover hours first (stable); any failure keeps the order.
    c019_urgent=frozenset()   # C-019b: SKUs under 2h cover send their 1-unit requotes to the early lane
    try:
        c019_end=len(primary_plan)+(1 if rice_front_204 else 0)
        c019_head,c019_log=c019_cover_sort(orders[:c019_end],root,get,clock())
        orders[:c019_end]=c019_head
        c019_urgent=frozenset(sku for sku,hours in c019_log if hours<2.0)
        with (root/'c-prevention-windows.jsonl').open('a') as out:
            out.write(json.dumps({'event':'c019_cover_order','slot':slot,'ts':int(clock()),'order':c019_log})+'\n')
    except Exception:
        pass
    primary_enabled=(root/'primary-requote-unit-128.json').is_file()
    config=read(root/'primary-ab-unit-requote.json',{})
    primary_ab_enabled=isinstance(config,dict) and config.get('enabled') is True
    day_limit=primary_ab_day_limit(config)
    primary_ab_retries=set()
    primary_ab_stopped=set()
    stop_cause={}   # 기록 전용: 멈춘 첫 이유(판단에는 쓰지 않음)
    audit_429_pending=[]   # 기록 전용: 첫 429를 메모리에만 모아 두고 매입 루프가 끝난 뒤 한 번에 쓴다(매입 경로 시간 0)
    primary_ab_orders=[]
    delayed_429_orders=[]
    retry_policy=read(root/'primary-ab-stockout-429.json',{})
    stockout_429=isinstance(retry_policy,dict) and retry_policy.get('enabled') is True
    carry_path=root/'primary-ab-429-carry.json'
    carry_state=read(carry_path,{}) if primary_ab_enabled and stockout_429 else {}
    window_records=read(root/'restock-windows.json',{}) if carry_state else {}
    carry_entries,retry_carry=claim_429_carry(carry_state,window_records,slot)
    carry_writable=primary_ab_enabled and stockout_429
    if carry_state:
        try:
            save(carry_path,{'source_slot':slot,'entries':carry_entries})
        except (OSError,TypeError,ValueError):
            retry_carry=[]
            carry_writable=False
    early_primary_ab_orders=[]
    floor_ab_delivered={}
    retry_ab_delivered={}
    seen_requote_units={}
    seen_sellable_quotes=set()
    primary_retries={}
    primary_counts={}
    seen_quotes={}
    requote_log=runpy.run_path('tools/restock_c_prevention/logic.py')['record'] if fast_requote or primary_enabled or primary_ab_enabled else None
    retried=set()
    floor_159=brake.get('primary_floor_159',{})
    received_159={sku:(0,0) for sku in floor_159}
    opportunity_tool=runpy.run_path('tools/restock_prevention_plan/logic.py') if any(
        row.get('opportunity_178') for row in floor_159.values()) else None
    priority_end=[len(primary_plan)+1] if rice_front_204 else len(primary_plan)
    currently_planned={sku for sku,qty,_ in orders if type(qty) is int and qty>0}
    carried={item['sku']:item for item in retry_carry if item['sku'] in currently_planned}
    carry_orders=[]
    for item in carried.values():
        sku=item['sku']
        carry_orders.append((sku,1,('sha256:'+item['old_quote'],1,item['rejected_at'],item['ready'],True)))

    def queue_429(sku,rice_retry,cap,header,seen):
        ready=primary_429_ready(header,clock())
        if ready is None:
            return
        rejected={sha256(uid.encode()).hexdigest() for uid in seen if isinstance(uid,str) and uid}
        if not isinstance(rice_retry[0],str) or len(rejected)>64:
            return
        entry={'sku':sku,'cap':cap,'old_quote':sha256(rice_retry[0].encode()).hexdigest(),
               'rejected_at':rice_retry[2],'ready':ready,'rejected':sorted(rejected)}
        if carry_writable:
            try:
                save(carry_path,{'source_slot':slot,'entries':{**carry_entries,sku:entry}})
            except (OSError,TypeError,ValueError):
                record_requote_plan(root,requote_log,slot,clock,sku,'skipped','429_carry_not_saved')
            else:
                carry_entries[sku]=entry
        if same_window_retry_used(state,slot,sku):
            record_requote_plan(root,requote_log,slot,clock,sku,'carried' if sku in carry_entries else 'skipped',
                                'same_window_retry_used')
            return
        delayed_429_orders.append((sku,1,(*rice_retry[:3],ready)))
        record_requote_plan(root,requote_log,slot,clock,sku,'queued','stockout_429_after_30s')

    for index,(sku,requested,rice_retry),is_floor_159 in queued_orders(
            orders,floor_159,primary_ab_orders,early=early_primary_ab_orders,priority_end=priority_end,
            delayed=delayed_429_orders,carry=carry_orders,
            quote_ready=lambda:max(clock(),quote_clock(state)+QUOTE_GAP),end=end):
        carry_retry=rice_retry is not None and len(rice_retry)==5
        primary_retry=carry_retry or rice_retry is not None and sku in primary_retries
        primary_ab_retry=carry_retry or primary_retry and sku in primary_ab_retries
        after_429=primary_ab_retry and len(rice_retry)==4
        rice_429_lane=not primary_retry and rice_retry is not None and sku=='G08f8a849' and unit_requote
        if (primary_ab_retry or rice_429_lane) and sku in primary_ab_stopped and not after_429:
            record_requote_plan(root,requote_log,slot,clock,sku,'skipped',STOP_LABEL.get(stop_cause.get(sku),'sku_stopped_unknown'))
            continue
        def skip_ab(reason):
            if primary_ab_retry or rice_429_lane:
                record_requote_plan(root,requote_log,slot,clock,sku,'skipped',reason)
        is_long=sku in long_skus
        if sku==final_policy['TV']:continue
        scope=root/'home-pay'/sku
        if (sku in pending_skus or (scope/'supply-payment.json').is_file()
                or (not is_floor_159 and sku in state['attempted'] and rice_retry is None)):
            skip_ab('pending_payment_or_already_attempted')
            continue
        now=clock()
        raised_178=is_floor_159 and floor_159[sku].get('raised_178') is True
        opportunity=floor_159[sku].get('opportunity_178') if raised_178 else None
        cap_1_5=None
        decision_trace=({key:opportunity[key] for key in ('opp_cost','expiry_cost','decision','opportunity_quantity')}
                        if opportunity else None)
        if is_floor_159:
            if state.get('floor_159_slot')!=slot:
                state.update(floor_159_slot=slot,floor_159_attempted=[])
            if (pending_skus or sku in state['floor_159_attempted']
                    or sku in primary_retries and sku not in primary_ab_retries or now>=end-30):
                continue
            floor_brake=brake
            if raised_178:
                all_earlier=sum(row['total'] for row in supply_total(public,kit.name,slot-3600,slot))
                prior=brake.get('bought_60m_before_credits')
                if type(prior) is not int or prior<0:
                    continue
                floor_brake={**brake,'bought_60m_before_credits':max(prior,all_earlier)}
            entry=floor_159[sku]
            if opportunity:
                wallet=(floor_ctx or {}).get('wallet')
                spent_for_wallet=max(0,spent-opening_spent)+(max(0,len(receipts)-opening_lots)+1)*gas
                wallet_after=wallet-spent_for_wallet if type(wallet) is int else 0
                limit_2=max(0,opportunity['opportunity_quantity']-received_159[sku][1])
                _,cap_1_5=floor_order_159(entry,receipts,received_159[sku],floor_brake,
                                         spent,opening_spent,opening_lots,gas)
                needed=min(entry['qty']-received_159[sku][1],entry['room']-received_159[sku][0])
                upgrade_qty=min(needed,limit_2)
                normal_covers=cap_1_5>=max(0,upgrade_qty)*estimate[sku]
                if upgrade_qty>0 and wallet_after>=5_000_000 and (needed<=limit_2 or not normal_covers):
                    entry={**entry,'budget_multiplier':2,'qty':received_159[sku][1]+upgrade_qty}
            requested,additional_cap=floor_order_159(entry,receipts,received_159[sku],floor_brake,
                                                       spent,opening_spent,opening_lots,gas)
            if requested<=0 or additional_cap<=pending_spent:
                continue
        rolling=sum(r['data']['qty'] for r in public if r['kind']=='supply' and r['data'].get('shop')==kit.name and now-3600<=r['ts']<=now+1)
        booking=booked.get(sku)
        is_floor=sku in floor_skus and not raised_178
        is_owner=bool(booking) or is_long or owner_left.get(sku,0)>0
        stockout=next((r for r in brake.get('primary_ab',()) if r['sku']==sku and r.get('stock_ab')==0),None)
        attack_candidate=bool(attack_order and stockout and sku in primary and not
                              (is_floor_159 or is_floor or booking or is_long or sku in demand or sku in trial_skus or payday))
        if attack_candidate and 'peak_trial_wanted' not in stockout:
            target=owner.get(sku) if isinstance(owner,dict) else None
            requested=min(4,max(requested,target if type(target) is int else owner_left.get(sku,requested)))
        qty=policy['cap_qty'](rolling,requested,is_owner or is_floor)
        primary_egg=primary_egg_order(sku,primary,is_floor,floor_tool['EGG'])
        if attack_candidate or sku=='Gab7c8b3d' or sku in protected:
            cap_units=6 if sku in C012_WINDOW_6 else 4 if attack_candidate or primary_egg else 3
            qty=min(qty,max(0,cap_units-sum(r['qty'] for r in receipts if r['sku']==sku)))
        cap=limit-spent if is_owner or is_floor else min(limit-spent,regular_cap-regular_spent)
        is_trial=sku in trial_skus
        limit_left=(separate['remaining']-separate['actual_credits']-policy['TRIAL_GAS']
                    if is_trial else attempt['regular_room'](brake,sku,primary,regular_new))
        if is_long:
            limit_left=separate_long['room_credits']-separate_long['spent_credits']
        if raised_178 and not is_long:
            limit_left=additional_cap
        if booking:limit_left=limit-spent
        if is_floor:
            limit_left=floor_tool['room'](root,int(now),floor_ctx,spent-opening_spent+
                                         len(floor_report['actual'])*floor_ctx['gas'])
        if sku==floor_tool['EGG'] and not is_floor:
            egg_cap=floor_tool['egg_room'](public,set(basis.get('aliases') or []),now)
            # C-016 (12/12): the 1h egg cap never blocks filling up to the C-013 3h cover target.
            egg_row=next((r for r in brake.get('primary_ab',()) if r.get('sku')==sku),None)
            egg_cap=max(egg_cap,c016_cover_room(egg_row))
            qty=min(qty,egg_cap)
        cap=min(cap,limit_left)
        payday_status=final_policy['payday_room'](payday,public,kit.name,gas)
        if payday_status:
            cap=min(cap,payday_status['remaining']-gas)
            if sku==floor_tool['EGG']:qty=min(qty,payday_status['egg_remaining'])
        is_demand=sku in demand
        rotation_153=is_demand and demand[sku].get('signal')=='market_scan_153'
        if is_demand:
            cap=min(cap,separate['remaining']-separate['actual_credits']-gas,
                    brake['remaining_credits']-regular_new-gas,
                    floor_ctx['wallet']-3800000-(spent-opening_spent)-(len(receipts)-opening_lots+1)*gas)
            if rotation_153:
                budget=demand[sku].get('budget_credits')
                if type(budget) is not int or qty!=1:
                    continue
                cap=min(cap,budget-gas)
            elif qty!=2:continue
        single=quote_policy['single_lot'](sku,qty,is_trial,is_demand)
        # Let the larger primary-egg lot reach the existing 402 and economic gates.
        if is_floor_159:
            if raised_178:
                wallet=(floor_ctx or {}).get('wallet')
                if type(wallet) is not int:
                    continue
                cap=min(cap,wallet-3800000-max(0,spent-opening_spent)
                        -(max(0,len(receipts)-opening_lots)+1)*gas)
            cap=min(cap,additional_cap)
            single=False
        # C-013: a planned multi-unit lot for the 3h-cover SKUs is not collapsed to 1 (gates still apply).
        if single and sku in C012_WINDOW_6|C013_COVER_EXTRA and qty>1:
            single=False
        if single and not attack_candidate and not keep_egg_lot(sku,qty,primary_egg,floor_159):
            qty=1
        ordinary_cap=cap
        guarantee=False
        attack=False
        if attack_candidate and not payday_status:
            qty,cap,guarantee,attack=attack_order(brake,sku,qty,cap,limit-spent,(floor_ctx or {}).get('wallet'),
                                                      spent-opening_spent,len(receipts)-opening_lots,gas,estimate[sku])
        elif stockout_order and not (is_floor_159 or is_floor or booking or is_trial or is_demand or payday_status):
            qty,cap,guarantee=stockout_order(
                brake,sku,qty,cap,limit-spent,(floor_ctx or {}).get('wallet'),
                spent-opening_spent,len(receipts)-opening_lots,gas)
        # Preserve room for a transfer that may have succeeded in this window.
        cap-=pending_spent
        if primary_retry:
            qty=min(qty,1)
            cap=min(cap,ordinary_cap-pending_spent,carried[sku]['cap'] if carry_retry else primary_retries[sku])
        if carry_retry and (is_floor or booking or is_trial or is_demand or sku not in currently_planned):
            skip_ab('429_carry_plan_changed')
            continue
        if cap<=0 or qty<=0:
            skip_ab('budget_or_quantity_unavailable')
            continue
        if not (is_trial or is_demand):qty=min(qty,max(1,cap//estimate[sku]))
        wait=max(0,quote_clock(state)+QUOTE_GAP-now)
        if rice_retry is not None:
            old_token,previous_ab_qty,rejected_at=rice_retry[:3]
            if after_429 or carry_retry:
                wait=max(wait,rice_retry[3]-now)
            if rotation_204 and rice_429_lane:
                bought=sum(r['qty'] for r in receipts if r['sku']==sku)
                qty=rice_rotation_qty(min(qty,requested-bought),rice_open_qty,now)
                if qty<=0:
                    requote_log(root,{'at':int(clock()),'slot':slot,'event':retry_event,'sku':sku,
                                      'qty':0,'outcome':'skipped','reason':'rotation_no_fresh_quantity'})
                    continue
            elif fast_requote and not primary_retry:
                qty=min(qty,previous_ab_qty,requested)
            wait=max(wait,rejected_at+quote_policy['REQUOTE_WAIT']-now)
            if now+wait>=end-30:
                if primary_retry:
                    skip_ab('window_margin_or_429_backoff')
                    continue
                if fast_requote:
                    requote_log(root,{'at':int(clock()),'slot':slot,'event':retry_event,'sku':sku,
                                      'qty':qty,'outcome':'skipped','reason':'window_margin'})
                    continue
                break
        if is_floor_159 and now+wait>=end-30:
            continue
        if now+wait>=end-18:
            if primary_ab_enabled and index<priority_at(priority_end) and early_primary_ab_orders:
                # After earlier standard work consumes the window the retry guard
                # records each queued skip, without reopening any quote.
                for item,_,_ in early_primary_ab_orders:
                    record_requote_plan(root,requote_log,slot,clock,item,'skipped','window_ended_before_priority_boundary')
            break
        if wait:pause(wait)
        if (rice_retry is not None or is_floor_159) and ((scope/'supply-payment.json').is_file() or clock()>=end-30):
            skip_ab('pending_payment_or_window_margin')
            continue
        rotate_now=0
        if primary_ab_retry:
            units_needed=previous_ab_qty-floor_ab_delivered.get(sku,0)-retry_ab_delivered.get(sku,0)
            if units_needed<=0 or carry_retry and any(r['sku']==sku for r in receipts):
                if after_429 or carry_retry:skip_ab('429_retry_already_filled')
                continue
            if after_429 and same_window_retry_used(state,slot,sku):
                skip_ab('same_window_retry_used')
                continue
            if after_429 and sku in carry_entries:
                pending_carry=dict(carry_entries)
                del pending_carry[sku]
                try:
                    save(carry_path,{'source_slot':slot,'entries':pending_carry})
                except (OSError,TypeError,ValueError):
                    skip_ab('429_carry_not_consumed')
                    continue
                del carry_entries[sku]
            if after_429 or carry_retry:
                if not stockout_429 or clock()>=end-30:
                    skip_ab('window_margin_or_429_backoff')
                    continue
            if not take_primary_ab_retry(root,slot,sku,clock(),PRIMARY_AB_WINDOW_CAP,save,day_limit,after_429=after_429):
                skip_ab('requote_counter_or_cap')
                continue
            if after_429:
                claim_same_window_retry(state,slot,sku)
            if primary_rotation_204 and not (after_429 or carry_retry) and sku not in primary_rotated:
                rotate_now=primary_rotation_qty(min(units_needed,cap//estimate[sku]),primary_open_qty.get(sku,{}),clock())
                if rotate_now:
                    qty=rotate_now
        if liquidation is not None:
            close=runpy.run_path('tools/shop_checkout_pricing/logic.py')
            stage=int(clock());flag=liquidation['flag']
            if close['active'](flag,stage) and stage>=close['END']-24*3600:
                if stage>=close['END']-3*3600 or sku not in close['PRIMARY']:
                    skip_ab('close_liquidation_purchase_stop');continue
                if stage>=close['END']-6*3600:
                    if not liquidation['complete'] or sku not in owner or sku not in liquidation['stock'] or sku not in liquidation['sales'] or sku not in liquidation['target_skus']:
                        skip_ab('close_liquidation_evidence_missing');continue
                    wanted=close['target'](flag,stage,sku,None,owner[sku],liquidation['sales'][sku])
                    arrived=sum(r.get('qty',0) for r in receipts[liquidation['start_receipts']:] if r.get('sku')==sku)
                    qty=min(qty,max(0,wanted-liquidation['stock'][sku]-arrived))
                    if qty<=0:skip_ab('close_liquidation_target_reached');continue
        if not carry_retry:
            state['floor_159_attempted' if is_floor_159 else 'attempted'].append(sku)
        save(file,state)
        quote=bind_quote(post, observer, root, slot, clock, sku, booking, supply, market, goods, fish, fish_hours, is_floor, floor_tool, payday, discount, brake, 'market_scan_153' if rotation_153 else is_demand, cap, **({'ab_only':guarantee or attack or is_floor_159} if stockout_order or is_floor_159 else {}),
                         **({'short_fish_history': (public, kit.name)} if sku == 'G82c2dc86' and (root/'mackerel-b-9h.json').is_file() else {}))
        quote=_view_quote(quote, root, slot, sku, view_seen_by_sku.setdefault(sku,set()), None, view_mode,
                          payment_scope=scope, clock=clock)
        held_reservation=primary_ab_retry and not (after_429 or carry_retry)
        def reserve_429_retry(at):
            # A lane that already took its requote count reuses it: a 429 is refunded on the
            # existing path, so the retry stands in for that attempt rather than adding one.
            if held_reservation:
                return True
            return take_primary_ab_retry(root,slot,sku,at,PRIMARY_AB_WINDOW_CAP,save,day_limit)
        audit_429=first_429_recorder(observer,slot,audit_429_pending,clock)
        quote_once=guard_quote_timing(quote,state,file,save,scope,clock,pause,end,slot,reserve_429_retry,
                                      retry_allowed=False,on_429=audit_429)
        quote=guard_quote_timing(quote,state,file,save,scope,clock,pause,end,slot,reserve_429_retry,
                                 retry_allowed=not (after_429 or carry_retry),on_429=audit_429)
        order={'sku':sku,'qty':qty}
        reserve=floor_tool['reserve'](root,slot,sku,int(clock()),cap,floor_ctx['gas']) if is_floor else None
        if booking and not supply['paying'](reservation,root,booking[0],slot,int(clock()),qty):continue
        demand_key=trial_tool['start'](root,slot,demand[sku],clock()) if is_demand else None
        if is_demand and not demand_key:continue
        if is_floor_159:
            checked=floor_quote_159(quote,sku,qty,cap)
            if opportunity and cap_1_5 is not None:
                base_checked=checked
                active=floor_159[sku]['stock_ab']+received_159[sku][1]
                def checked(body):
                    response=base_checked(body)
                    if response.status_code!=402:
                        return response
                    data=response.json()
                    evaluated=opportunity_tool['quote_opportunity'](
                        opportunity['facts'],active,data['units'],data['total']+gas,int(clock()),
                        wallet_after-data['total'])
                    decision_trace.update(opportunity_tool['cost_trace'](evaluated))
                    if data['total']>cap_1_5 and evaluated.quantity<body['qty']:
                        decision_trace['decision']='quote_not_eligible_above_1_5'
                        return httpx.Response(422,json={'error':'primary_floor_178_opportunity_unproven'})
                    return response
            payment=rice_requote_supply(coin,checked,get,kit,scope,order,cap,clock,pause,None,end,
                                        seen_quotes.setdefault(sku,set()))
        elif primary_retry:
            unit_seen=seen_requote_units.setdefault(sku,set()) if primary_ab_retry else None
            quote_status=[]
            def capture_quote_status(body):
                response=quote(body)
                if body.get('sku')==sku:
                    response = stop_repeat_quote(response,unit_seen,carried[sku]['rejected'] if carry_retry else ())
                    if response.extensions.get('r4_repeat_unit'):
                        primary_ab_stopped.add(sku); stop_cause.setdefault(sku,'repeat_unit')
                        record_requote_plan(root,requote_log,slot,clock,sku,'skipped','returned_rejected_unit')
                    quote_status.append((response.status_code,response.headers.get('Retry-After')))
                return response
            selected_quote=capture_quote_status if primary_ab_retry else quote
            checked_primary=(primary_rotated_quote(selected_quote,sku,cap,unit_seen,root,slot,clock) if rotate_now
                             else primary_single_quote(selected_quote,sku,cap,unit_seen))
            payment=rice_requote_supply(coin,checked_primary,get,kit,scope,order,cap,
                                        clock,pause,old_token,end,seen_quotes.setdefault(sku,set()))
            if primary_rotation_204 and primary_ab_retry:
                if payment.status_code==200:
                    primary_open_qty.get(sku,{}).pop(qty,None)
                elif quote_status and quote_status[-1][0]!=429:
                    # 402든 사슬 거절 422든 시장 견적은 만들어져 열려 있다(429만 견적 없음).
                    primary_open_qty.setdefault(sku,{})[qty]=clock()
                if rotate_now:
                    primary_rotated.add(sku)
                    primary_ab_stopped.add(sku); stop_cause.setdefault(sku,'rotation_done')
                    record_requote_plan(root,requote_log,slot,clock,sku,'skipped','rotation_204_done',qty)
            if primary_ab_retry and quote_status:
                status,retry_after=quote_status[-1]
                market_429=status==429
                if market_429:
                    primary_ab_stopped.add(sku); stop_cause.setdefault(sku,'market_429')
                    stopped=stop_primary_ab_after_429(root,slot,sku,clock(),save,after_429=after_429)
                    if not stopped:
                        result['primary_requote_counter_error']='market_429_not_persisted'
                    if (stockout_429 and stopped and not after_429 and not carry_retry
                            and sku in PRIMARY_429_REQUOTE and sku not in carried
                            and received_159.get(sku,(0,0))[1]==0):
                        queue_429(sku,rice_retry,cap,retry_after,unit_seen)
                requote_log(root,{'at':int(clock()),'slot':slot,'event':'primary_requote_response',
                                  'sku':sku,'quote_status':status,'market_429':market_429,
                                  'stockout_after_429':after_429 or carry_retry,
                                  'carried_429':carry_retry,
                                  'market_retry_after_present':retry_after is not None})
            grade=payment.extensions.get('primary_single_grade')
            if payment.status_code==200:
                try:
                    arrivals=payment.json().get('units') or []
                    grade=arrivals[0].get('grade') if len(arrivals)==1 else None
                except (ValueError,AttributeError):
                    grade=None
            if payment.status_code!=200:
                record_primary_result(root,requote_log,primary_counts,slot,clock,sku,previous_ab_qty,grade,payment,False)
        elif rice_retry is not None:
            if unit_requote:
                rate_limit=[]
                def capture_rice_429(body):
                    response=quote(body)
                    if body.get('sku')==sku and response.status_code==429:
                        rate_limit.append(response.headers.get('Retry-After'))
                    return response
                payment=rice_requote_supply(coin,capture_rice_429 if rice_429_lane else quote,
                                            get,kit,scope,order,cap,clock,pause,old_token,end,
                                            seen_quotes.setdefault(sku,set()))
                if rotation_204 and rice_429_lane and payment.status_code!=200:
                    rice_open_qty[qty]=clock()
                if rice_429_lane and rate_limit and stockout_429:
                    primary_ab_stopped.add(sku); stop_cause.setdefault(sku,'market_429')
                    stopped=stop_primary_ab_after_429(root,slot,sku,clock(),save,unmetered=True)
                    requote_log(root,{'at':int(clock()),'slot':slot,'event':'primary_requote_response',
                                      'sku':sku,'quote_status':429,'market_429':True,
                                      'stockout_after_429':False,'carried_429':False,
                                      'market_retry_after_present':rate_limit[-1] is not None})
                    if stopped and sku not in carried:
                        primary_retries[sku]=cap
                        primary_ab_retries.add(sku)
                        queue_429(sku,rice_retry,cap,rate_limit[-1],seen_requote_units.get(sku,()))
            else:
                payment=rice_requote_supply(coin,quote,get,kit,scope,order,cap,clock,pause,old_token,end)
            if fast_requote:
                try: why=payment.json().get('error')
                except (ValueError,AttributeError):why=None
                requote_log(root,{'at':int(clock()),'slot':slot,'event':retry_event,'sku':sku,
                                  'qty':qty,'previous_ab_qty':previous_ab_qty,'outcome':'confirmed' if payment.status_code==200 else 'not_confirmed',
                                  'status':payment.status_code,'reason':why})
        else:
            standard=not (is_floor_159 or is_long or booking or is_floor or is_trial or is_demand)
            # A stockout tofu lot uses the same verified C-mixed proof and quota.
            tofu_stockout = sku == 'G5c96ee78' and attack and bool(stockout) and sku in primary
            eligible_ab = primary_ab_enabled and sku in PRIMARY_AB_REQUOTE and qty >= 2 and standard
            eligible_legacy=primary_enabled and sku in primary and standard
            attempt_args={'primary_mixed':'primary_ab'} if eligible_ab else (
                {'primary_mixed':True} if eligible_legacy else {})
            initial_quote = quote_once
            if eligible_ab:
                rejected_seen = seen_requote_units.setdefault(sku, set())

                def initial_quote(body):
                    response = quote_once(body)
                    if body.get('sku') != sku:
                        return response
                    result = stop_repeat_quote(response, rejected_seen)
                    if result.extensions.get('r4_repeat_unit'):
                        primary_ab_stopped.add(sku); stop_cause.setdefault(sku,'repeat_unit')
                        record_requote_plan(root, requote_log, slot, clock, sku, 'skipped', 'returned_rejected_unit')
                    return result
            payment=attempt['transact'](coin,initial_quote,get,kit,scope,order,cap,clock,pause,end,
                                        quote_policy,attack,single,state,save,file,observer,root,slot,**attempt_args)
            primary_stockout_floor_requote = (
                attack and stockout and sku in primary
                and payment.status_code == 422
                and bool(payment.extensions.get('restock_sellable_requote'))
            )
            price_proof = payment.extensions.get('restock_sellable_requote') if eligible_ab else None
            if standard and not primary_retry and not eligible_ab and not single and (not attack or primary_stockout_floor_requote):
                requote_cap = min(cap, ordinary_cap - pending_spent) if primary_stockout_floor_requote else cap
                payment = window_requote(rice_requote_supply, payment, state, file, save, coin, quote, get,
                                         kit, scope, order, requote_cap, clock, pause, end, quote_policy,
                                         seen_sellable_quotes, single_unit=primary_stockout_floor_requote)
            proof = payment.extensions.get('primary_ab_mixed_rejection') if eligible_ab else None
            if not proof and isinstance(price_proof, tuple) and len(price_proof) == 2:
                if (isinstance(price_proof[0], str) and price_proof[0].startswith('q-')
                        and type(price_proof[1]) is int and 0 < price_proof[1] < qty):
                    proof = price_proof
            split_ab=bool(proof)
            if not proof and eligible_legacy:
                proof=payment.extensions.get('primary_mixed_rejection')
            if proof and 0<proof[1]<qty and sku not in primary_retries and not (scope/'supply-payment.json').is_file():
                primary_retries[sku]=min(cap,ordinary_cap) if split_ab else ordinary_cap
                if split_ab:
                    primary_ab_retries.add(sku)
                    seen_requote_units.setdefault(sku, set()).update(payment.extensions.get('r4_rejected_units', ()))
                evidence=(*proof,clock())
                lane=(early_primary_ab_orders if sku in EARLY_AB_REQUOTE or sku in c019_urgent or tofu_stockout else primary_ab_orders) if split_ab else orders
                request_budget = PRIMARY_AB_WINDOW_CAP if split_ab else proof[1]
                lane.extend((sku,1,evidence) for _ in range(request_budget))
                if split_ab and primary_rotation_204:
                    primary_open_qty.setdefault(sku,{})[qty]=clock()
                if split_ab:
                    lane_name='before_long_and_non_primary' if lane is early_primary_ab_orders else 'after_regular_and_floor'
                    record_requote_plan(root,requote_log,slot,clock,sku,'queued',lane_name,proof[1])
            elif eligible_ab and payment.status_code==422 and not payment.extensions.get('r4_repeat_unit'):
                reason = 'price_or_life_not_eligible' if price_proof else 'mixed_proof_missing_or_pending'
                record_requote_plan(root, requote_log, slot, clock, sku, 'skipped', reason)
            pending_retry=rice_retry_entry(sku,qty,payment,scope,clock,fast_requote) if is_long and not (booking or reserve or demand_key) else None
            if pending_retry is not None and sku not in retried:
                retried.add(sku)
                if sku=='G08f8a849' and stockout_429:
                    seen_requote_units.setdefault(sku,set()).update(payment.extensions.get('r4_rejected_units',()))
                if unit_requote:
                    sku_retry,ab_qty,evidence=pending_retry
                    lot=qty if rotation_204 and sku_retry=='G08f8a849' else 1
                    if lot>1:
                        rice_open_qty[qty]=clock()
                    orders[index+1:index+1]=[(sku_retry,lot,evidence) for _ in range(ab_qty)]
                    if isinstance(priority_end,list) and index<priority_end[0]:
                        priority_end[0]+=ab_qty
                elif fast_requote:
                    orders.insert(index+1,pending_retry)
                    if isinstance(priority_end,list) and index<priority_end[0]:
                        priority_end[0]+=1
                else:
                    orders.append(pending_retry)
        if is_floor_159:
            details={'sku':sku,'qty':qty,'cost_limit':cap,'status':payment.status_code,
                     'basis_seq':floor_159[sku]['source_seq'],
                     **({'raised_178':True,'target':floor_159[sku]['target']} if raised_178 else {})}
            if decision_trace is not None:
                details.update(decision_trace)
                try:
                    with (root/'primary-ab-windows.jsonl').open('a') as out:
                        out.write(json.dumps({'at':int(clock()),'slot':slot,'event':'floor_178_opportunity',**details})+'\n')
                except OSError as error:
                    result['floor_178_opportunity_journal_error']=type(error).__name__
            result.setdefault('primary_floor_159',[]).append(details)
            if observer:
                try:observer['append'](root,slot,'floor_159',int(clock()),**details)
                except OSError:pass
        if payment.status_code!=200:
            pending=(scope/'supply-payment.json').is_file()
            if demand_key:
                try:reason=payment.json().get('error')
                except ValueError:reason=None
                if reason not in ('quote_exceeds_budget_or_invalid_components','food remaining life below 12 hours',
                                  'demand trial lot has no A/B unit'):
                    reason=f'supply_status_{payment.status_code}'
                trial_tool['conclude'](root,demand_key,clock(),uncertain=pending,reason=reason)
            if reserve:floor_tool['finish'](root,reserve,int(clock()),keep=pending)
            if booking:supply['finish'](reservation,root,booking[0],int(clock()),slot,uncertain=pending)
            if pending:
                value=attempt['scoped_pending_cost'](scope,sku,cap)
                if value is None:
                    return {**result,'error':'unscoped pending supply payment'}
                pending_spent+=value+gas
                pending_skus.add(sku)
                result['isolated_pending_skus']=sorted(pending_skus)
                result['pending_credits_this_run']=pending_spent
            continue
        delivered=payment.json()
        tx=delivered.get('tx_hash')
        policy['remember_costs'](basis,delivered.get('units') or [])
        save(root/'restock-cost-basis.json',basis)
        public=history(ledger,get,min(slot-43200,since))
        receipts=supply_total(public,kit.name,slot,end)
        row=next((r for r in receipts if r['tx_hash']==tx and r['sku']==sku),None)
        if primary_retry:
            record_primary_result(root,requote_log,primary_counts,slot,clock,sku,previous_ab_qty,grade,payment,bool(row))
        if not row:return {**result,'error':'payment not yet visible in public supply ledger'}
        if raised_178:
            note={'at':int(clock()),'slot':slot,'sku':sku,'tx_hash':tx,
                  'qty':row['qty'],'paid_credits':row['total']+gas,'target':floor_159[sku]['target']}
            try:
                with (root/'primary-floor-178-receipts.jsonl').open('a') as out:
                    out.write(json.dumps(note)+'\n')
            except OSError as error:
                result['floor_178_receipt_journal_error']=type(error).__name__
        if primary_ab_retry:
            if not carry_retry:
                primary_retries[sku]-=row['total']+gas
            retry_ab_delivered[sku]=retry_ab_delivered.get(sku,0)+row['qty']
        if sku in received_159:
            known=delivered.get('units') or []
            grades=[unit.get('grade') for unit in known if isinstance(unit,dict)]
            count_ab=(sum(grade in ('A','B') for grade in grades)
                      if len(grades)==row['qty'] and all(grade in ('A','B','C') for grade in grades) else row['qty'])
            parts,ab_parts=received_159[sku]
            received_159[sku]=(parts+row['qty'],ab_parts+count_ab)
            if is_floor_159 and sku in primary_ab_retries:
                floor_ab_delivered[sku]=count_ab
                prior_units=seen_requote_units.setdefault(sku,set())
                prior_units.update(unit.get('unit') or unit.get('id') for unit in known
                                   if isinstance(unit,dict) and unit.get('grade') in ('A','B'))
        if demand_key:
            trial_tool['conclude'](root,demand_key,clock(),row,delivered.get('units') or (),gas=gas)
            separate['actual_credits']+=row['total']+gas
            regular_new+=gas
        if discount:
            try:discount['mark_arrival'](root,sku,row,delivered.get('units') or (),clock())
            except (OSError,ValueError,KeyError,TypeError):pass
        if observer:observer['delivered'](root,slot,int(clock()),row,delivered.get('units'))
        if payday:result['purchase_brake']['payday']=final_policy['payday_room'](payday,public,kit.name,gas)
        if booking:
            booked_arrival=supply['finish'](reservation,root,booking[0],int(clock()),slot,row,delivered.get('units'))
            if booked_arrival:result['reservations_ready'].append(booked_arrival)
        regular_new=attempt['charge_receipt'](
            root,slot,sku,row,delivered,clock,floor_tool,floor_ctx,floor_report,reserve,
            is_long,separate_long,long_functions,is_trial,separate,policy,guarantee,
            ordinary_cap,brake,regular_new,record,charges,key,save)
        spent=sum(x['total'] for x in receipts)
        regular_spent=sum(x['total'] for x in receipts if x['sku'] not in owner)
        if sku in owner_left:owner_left[sku]=max(0,owner_left[sku]-row['qty'])
        result['bought'].append(row);result['spent']=spent
        state['spent']=spent
        state['first_skus']=list(dict.fromkeys([*state.get('first_skus',[]),sku]))
        save(file,state);gas_proof(root,receipts);remember(root,slot,end,len(plan),receipts,limit,end+2,brake)
    for sku,_,_ in delayed_429_orders:
        outcome='carried' if sku in carry_entries else 'skipped'
        record_requote_plan(root,requote_log,slot,clock,sku,outcome,'window_margin_or_429_backoff')
    flush_429_audit(observer,root,audit_429_pending)
    return result

def run(args,kit):
    return {'supported':'validated supply window execution'}


def rice_front_stockout(root,separate_long,long_orders):
    # 이번 창 장기 줄에 쌀 주문이 있고, 같은 계산의 쌀 A/B 재고(ab)가 정확히 0일 때만.
    if 'G08f8a849' not in [sku for sku,_ in long_orders]:
        return False
    rows=separate_long.get('rows') if isinstance(separate_long,dict) else None
    rice=[row for row in rows or () if isinstance(row,dict) and row.get('sku')=='G08f8a849']
    if len(rice)!=1 or rice[0].get('ab')!=0:
        return False
    return strategy_on(root,'rice_front_stockout_204','rice-front-stockout-204.json')


# C-012 (owner 12/12 "장사잘되는것만 매입 늘리자"): 48h top-4 sellers may take 6 units per window.
C013_COVER_EXTRA=frozenset({'G5c96ee78','G82c2dc86'})
C012_WINDOW_6=frozenset({'G08f8a849','Gab7c8b3d','G045659e8','G159be1f8'})
RICE_ROTATION=(3,4,2,5,1)
RICE_QUOTE_OPEN=115


def rice_rotation_qty(limit,open_qty,now):
    # 시장은 같은 SKU·같은 수량의 미결제 견적이 열려 있으면 그 견적을 그대로 준다.
    # 열린 수량을 피해 새 견적만 받는다. 없으면 0(칸을 쓰지 않음).
    for qty in RICE_ROTATION:
        if qty<=limit and now-open_qty.get(qty,-RICE_QUOTE_OPEN)>=RICE_QUOTE_OPEN:
            return qty
    return 0


def rice_retry_entry(sku,qty,response,scope,clock,fast_requote=False):
    if (sku!='G08f8a849' and not fast_requote) or response.status_code!=422 or (scope/'supply-payment.json').is_file():
        return None
    proof=response.extensions.get('rice_requote')
    if proof and 0<proof[1]<qty:
        return sku,proof[1],(*proof,clock())
    return None


class RiceWindowClosed(BaseException):
    pass


def rice_requote_supply(coin,quote,get,kit,scope,order,cap,clock,pause,old_token,end,seen_quotes=None):
    import httpx
    def fresh_clock():
        now=clock()
        if now>=end-30 and not (scope/'supply-payment.json').is_file():
            raise RiceWindowClosed()
        return now
    guarded=rice_requote_guard(quote,old_token,cap)
    quote_token=None
    def checked_quote(body):
        nonlocal quote_token
        if 'sku' not in body:
            return quote(body)
        fresh_clock()
        if type(body.get('qty')) is not int or not 0<body['qty']<=order['qty']:
            return httpx.Response(422,json={'error':'rice_requote_quantity_exceeds_request'})
        response=guarded(body)
        fresh_clock()
        if response.status_code==402:
            quote_token=response.extensions['rice_requote_verified'][0]
            if seen_quotes is not None:
                if quote_token in seen_quotes:
                    return httpx.Response(422,json={'error':'rice_requote_duplicate_quote'})
                seen_quotes.add(quote_token)
        return response
    def checked_get(path):
        if path!='/api/chain':
            return get(path)
        fresh_clock()
        response=get(path)
        fresh_clock()
        return response
    class DeadlineWallet:
        def __getattr__(self,name):
            return getattr(kit,name)

        def pay(self,to,wei,data,role):
            if clock()>=end-30:
                import hashlib,json
                journal=scope/'supply-payment.json'
                current=json.loads(journal.read_bytes())
                # The coin caller still holds this SKU lock. No wallet call has started.
                if (not quote_token or quote_token==old_token or current.get('quote')!=quote_token
                        or current.get('sku')!=order['sku'] or current.get('tx_hash')
                        or data!='0x'+hashlib.sha256(quote_token.encode()).hexdigest()):
                    raise ValueError('rice deadline journal cannot be safely identified')
                archive=journal.with_name('supply-window-expired-'+data[2:]+'.json')
                if archive.exists():
                    raise ValueError('rice deadline archive already exists')
                journal.rename(archive)
                raise RiceWindowClosed()
            return kit.pay(to,wei,data,role=role)

    try:
        return coin['supply'](checked_quote,checked_get,DeadlineWallet(),scope,order,cap,fresh_clock,pause)
    except RiceWindowClosed:
        return httpx.Response(422,json={'error':'rice_requote_window_closed'})


def rice_requote_guard(quote,old_token,cap):
    def checked(body):
        result=quote(body)
        if 'sku' in body and result.status_code==402:
            proof=result.extensions.get('rice_requote_verified')
            repeated=proof and (proof[0]==old_token or isinstance(old_token,str) and old_token.startswith('sha256:')
                                and 'sha256:'+sha256(proof[0].encode()).hexdigest()==old_token)
            if not proof or repeated or not 0<proof[1]<=cap:
                import httpx
                return httpx.Response(422,json={'error':'rice_requote_unverified'})
        return result
    return checked


def strategy_on(root, flag, marker):
    if not (root/'strategy-flags.json').is_file():
        return (root/marker).is_file()
    import runpy
    try:
        return runpy.run_path('tools/strategy_flags/logic.py')['enabled'](root,flag,marker)
    except (OSError, ValueError, TypeError, KeyError):
        return (root/marker).is_file()


def record_primary_result(root, record, counts, slot, clock, sku, maximum, grade, payment, delivered):
    attempted,bought=counts.get(sku,(0,0))
    counts[sku]=(attempted+1,bought+int(delivered))
    record(root,{'at':int(clock()),'slot':slot,'event':'primary_requote_unit','sku':sku,
                 'attempt':attempted+1,'max_attempts':maximum,'bought':int(delivered),
                 'bought_total':counts[sku][1],'grade':grade,'status':payment.status_code})


PRIMARY_AB_REQUOTE={'Gab7c8b3d','G02f9f99c','G159be1f8','G82c2dc86','G045659e8','G6e208aec','G5c96ee78'}
PRIMARY_429_REQUOTE=PRIMARY_AB_REQUOTE|{'G08f8a849'}
PRIMARY_AB_WINDOW_CAP=5
PRIMARY_AB_DAILY_CAP=36
PRIMARY_AB_ROLLBACK_DAILY_CAP=60


def primary_ab_day_limit(config):
    if not isinstance(config,dict) or 'maximum_requotes_per_day' not in config:
        return 12
    value=config['maximum_requotes_per_day']
    if value is None:
        return None
    return value if type(value) is int and value in (12,PRIMARY_AB_DAILY_CAP,PRIMARY_AB_ROLLBACK_DAILY_CAP,360) else 12


def claim_429_carry(saved,windows,slot):
    if not isinstance(saved,dict) or type(source:=saved.get('source_slot')) is not int:
        return {},[]
    entries=saved.get('entries')
    if not isinstance(entries,dict):
        return {},[]
    if source==slot:
        return entries,[]
    if not 0<slot-source<=1800 or not isinstance(windows,dict):
        return {},[]
    previous=max((r['slot'] for r in windows.values() if isinstance(r,dict)
                  and type(r.get('slot')) is int and r['slot']<slot),default=None)
    if previous!=source:
        return {},[]
    valid=[]
    for sku,entry in entries.items():
        if not isinstance(entry,dict) or sku not in PRIMARY_429_REQUOTE or entry.get('sku')!=sku:
            continue
        cap,ready,rejected_at=(entry.get(k) for k in ('cap','ready','rejected_at'))
        if (not positive(cap) or type(ready) not in (int,float) or type(rejected_at) not in (int,float)
                or not source<=rejected_at<source+180 or not rejected_at<=ready<=slot+150):
            continue
        digest,units=entry.get('old_quote'),entry.get('rejected')
        def sha256_hex(value):
            return isinstance(value,str) and len(value)==64 and all(c in '0123456789abcdef' for c in value)
        if not sha256_hex(digest) or not isinstance(units,list) or len(units)>64 or not all(map(sha256_hex,units)):
            continue
        valid.append(entry)
    return {},valid


QUOTE_GAP = 10.5


def quote_clock(state):
    # Time the market last answered a SKU quote (402/422/429).  Before the first guarded quote
    # the older last_quote stamp is used so a deploy mid-window still keeps its spacing.
    for key in ('quote_response_at','last_quote'):
        value=state.get(key)
        if type(value) in (int,float):
            return value
    return 0


def market_wait(response,now):
    try:
        payload=response.json()
    except ValueError:
        payload=None
    if isinstance(payload,dict) and 'wait' in payload:
        value=payload['wait']
        if type(value) in (int,float) and 0<value<=10:
            return value
    header=response.headers.get('Retry-After')
    if not header:
        return None
    if header.isascii() and header.isdecimal() and len(header)<=3:
        value=int(header)
        return value if 0<value<=10 else None
    try:
        stamp=parsedate_to_datetime(header)
        if stamp is not None and stamp.tzinfo is not None:
            value=stamp.timestamp()-now
            return value if 0<value<=10 else None
    except (ValueError,TypeError,OverflowError):
        pass
    return None


def same_window_retry_used(state,slot,sku):
    # 한 공급 창(slot)에서 최초 429 뒤 같은 SKU 재시도는 경로(가드 즉시·기존 지연 큐) 불문 합계 1회.
    mark=state.get('market_429_same_window')
    if not isinstance(mark,dict) or mark.get('slot')!=slot:
        return False
    claimed=mark.get('skus')
    return not isinstance(claimed,list) or sku in claimed


def claim_same_window_retry(state,slot,sku):
    if same_window_retry_used(state,slot,sku):
        return False
    mark=state.get('market_429_same_window')
    claimed=mark.get('skus') if isinstance(mark,dict) and mark.get('slot')==slot else []
    state['market_429_same_window']={'slot':slot,'skus':[*claimed,sku]}
    return True


def guard_quote_timing(post,state,state_file,save,scope,clock,pause,end,slot,reserve_retry,*,retry_allowed,on_429=None):
    def send(body):
        answer=post(body)
        if answer.status_code in (402,422,429):
            answered=clock()
            state['quote_response_at']=answered
            state['last_quote']=answered
            save(state_file,state)
        if on_429 is not None and answer.status_code==429:
            try:on_429(body,answer)        # 기록 전용: 응답 시각을 잰 뒤, 메모리에만 적는다. 실패해도 흐름은 그대로
            except Exception:pass
        return answer

    def request(body):
        sku=body.get('sku')
        if not sku:
            return post(body)
        def feasible(when):
            return when<end-30 and not (scope/'supply-payment.json').is_file()

        ready=max(clock(),quote_clock(state)+QUOTE_GAP)
        if not feasible(ready):
            return httpx.Response(422,json={'error':'quote_window_margin_or_payment_pending'})
        delay=max(0,ready-clock())
        if delay:
            pause(delay)
        if not feasible(clock()):
            return httpx.Response(422,json={'error':'quote_window_margin_or_payment_pending'})
        answer=send(body)
        if answer.status_code!=429 or not retry_allowed:
            return answer
        answered=state['quote_response_at']
        wait=market_wait(answer,answered)
        if same_window_retry_used(state,slot,sku) or wait is None:
            return answer
        ready=answered+wait+.5
        if not feasible(ready):
            return answer
        pause(max(0,ready-clock()))
        if not feasible(clock()) or not reserve_retry(clock()):
            return answer
        if not claim_same_window_retry(state,slot,sku):
            return answer
        save(state_file,state)
        return send(body)
    return request


def first_429_recorder(observer,slot,pending,clock):
    """시장 429 응답을 받은 사실을 메모리 목록에만 적는다(같은 응답은 한 번). 파일 쓰기는 flush_429_audit가 매입 루프 뒤에 한다.
    재시도 뒤 결과만 남던 첫 429를 보이게 하되, 매입 경로(응답 시각·재시도 마감)에 시간을 쓰지 않는다."""
    if not isinstance(observer,dict) or observer.get('_audit_append') is None:
        return None
    active=observer.get('_active_attempt')
    seen=[]
    def record(body,answer):
        if any(a is answer for a in seen):
            return
        seen.append(answer)
        frame=active.get() if active is not None else None
        pending.append(dict(request=frame.get('request') if isinstance(frame,dict) else None,slot=slot,
                            sku=body.get('sku') if isinstance(body.get('sku'),str) else None,
                            retry_after_present=answer.headers.get('Retry-After') is not None,observed_at=clock()))
    return record


def flush_429_audit(observer,root,pending):
    """매입 판단·요청이 모두 끝난 뒤 모아 둔 첫 429 기록을 감사 로그에 쓴다. 실패해도 결과는 그대로."""
    append=observer.get('_audit_append') if isinstance(observer,dict) else None
    if append is None:
        pending.clear(); return
    for fields in pending:
        try:append(root,'market_429',**fields)
        except Exception:pass
    pending.clear()


def primary_429_ready(header,now):
    if header is None:
        minimum=0
    elif header.isdecimal():
        if len(header)>3:
            return None
        minimum=int(header)
    else:
        try:
            stamp=parsedate_to_datetime(header)
            if stamp is None or stamp.tzinfo is None:
                return None
            minimum=stamp.timestamp()-now
        except (ValueError,TypeError,OverflowError):
            return None
    return now+max(30,minimum)


def stockout_retry_time(header,now,end):
    ready=primary_429_ready(header,now)
    return ready if ready is not None and ready==now+30 and ready<end-30 else None


def stockout_at_retry(get,sku,now):
    try:
        units=get('/api/inventory')['units']
        if not isinstance(units,list) or any(not isinstance(r,dict) or not r.get('sku') for r in units):
            return False
        return not any(r['sku']==sku and r.get('status','stock')=='stock'
                       and r.get('grade')!='C'
                       and (type(r.get('expires_at')) not in (int,float) or r['expires_at']>now)
                       for r in units)
    except (OSError,httpx.HTTPError,TypeError,KeyError,ValueError):
        return False


def primary_ab_counter(path,day):
    try:
        counter=json.loads(path.read_bytes())
    except FileNotFoundError:
        return {'day':day,'used':0,'windows':{},'stopped_429':[],'claimed_429':[]}
    if not isinstance(counter,dict):
        return None
    recorded=counter.get('day')
    checked=counter.get('windows')
    stopped=counter.get('stopped_429',[])
    claimed=counter.get('claimed_429',[])
    if (type(recorded) is not int or recorded>day or not isinstance(checked,dict)
            or any(type(v) is not int or v<=0 for v in checked.values())
            or type(counter.get('used')) is not int or counter['used']!=sum(checked.values())
            or not isinstance(stopped,list) or any(not isinstance(key,str) for key in stopped)
            or not isinstance(claimed,list) or any(not isinstance(key,str) or key not in stopped for key in claimed)):
        return None
    if recorded<day:
        return {'day':day,'used':0,'windows':{},'stopped_429':[],'claimed_429':[]}
    return {'day':day,'used':counter['used'],'windows':checked,'stopped_429':stopped,'claimed_429':claimed}


def take_primary_ab_retry(root,slot,sku,now,window_limit,save,day_limit=12,*,after_429=False):
    # The directed buy caller already holds the existing supply lock.
    path=root/'primary-ab-unit-requote-daily.json'
    # Keep the same official supply window together across KST midnight.
    day=int(slot+32400)//86400
    try:
        counter=primary_ab_counter(path,day)
        if counter is None:
            return False
        window=f'{slot}:{sku}'
        used=counter['windows'].get(window,0)
        previous_429=window in counter['stopped_429']
        if (previous_429 != after_429 or window in counter['claimed_429']
                or used+int(after_429)>=PRIMARY_AB_WINDOW_CAP or used>=window_limit
                or day_limit is not None and counter['used']>=day_limit):
            return False
        if after_429:
            counter['claimed_429'].append(window)
        counter['used']+=1
        counter['windows'][window]=used+1
        save(path,counter)
    except (OSError,ValueError,TypeError,AttributeError):
        return False
    return True


def stop_primary_ab_after_429(root,slot,sku,now,save,*,after_429=False,unmetered=False):
    path=root/'primary-ab-unit-requote-daily.json'
    # Keep the same official supply window together across KST midnight.
    day=int(slot+32400)//86400
    try:
        counter=primary_ab_counter(path,day)
        window=f'{slot}:{sku}'
        if counter is None:
            return False
        if after_429 and window not in counter['claimed_429']:
            return False
        if not after_429 and window in counter['stopped_429']:
            return True
        if unmetered:
            counter['stopped_429'].append(window)
            save(path,counter)
            return True
        used=counter['windows'].get(window,0)
        if used<=0:
            return False
        if used==1:
            del counter['windows'][window]
        else:
            counter['windows'][window]=used-1
        counter['used']-=1
        if not after_429:
            counter['stopped_429'].append(window)
        save(path,counter)
    except (OSError,ValueError,TypeError,AttributeError):
        return False
    return True


def stop_repeat_quote(response, seen, prior=()):
    identifiers = response.extensions.get('r4_source_units', ())
    if not identifiers and response.status_code == 402:
        try:
            rows = response.json().get('units', ())
            identifiers = tuple(u.get('unit') or u.get('id') for u in rows if isinstance(u, dict))
        except (ValueError, AttributeError, TypeError):
            identifiers = ()
    identifiers = tuple(uid for uid in identifiers if isinstance(uid, str) and uid)
    if any(uid in seen or (prior and sha256(uid.encode()).hexdigest() in prior) for uid in identifiers):
        return httpx.Response(422, json={'error':'primary_requote_returned_rejected_unit'},
                              extensions={'r4_repeat_unit':True})
    if response.status_code == 422:
        rejected = response.extensions.get('r4_rejected_units', identifiers)
        seen.update(uid for uid in rejected if isinstance(uid, str) and uid)
    return response


def primary_single_quote(quote, sku, cap, seen_units=None):
    def checked(body):
        if 'sku' not in body:
            return quote(body)
        if body.get('sku')!=sku or body.get('qty')!=1:
            return httpx.Response(422,json={'error':'primary_requote_wrong_order'})
        response=quote(body)
        if response.status_code!=402:
            return response
        try:
            data=response.json()
            token,total,units=data.get('quote'),data.get('total'),data.get('units')
            grade=units[0].get('grade') if isinstance(units,list) and len(units)==1 else None
        except (ValueError,AttributeError):
            token,total,grade=None,None,None
        if (grade not in ('A','B') or not isinstance(token,str) or not token.startswith('q-')
                or type(total) is not int or not 0<total<=cap):
            return httpx.Response(422,json={'error':'primary_requote_grade_or_budget'},
                                  extensions={'primary_single_grade':grade})
        if seen_units is not None:
            unit=units[0]
            uid=unit.get('unit') or unit.get('id')
            if (not isinstance(uid,str) or not uid or unit.get('sku',sku)!=sku or uid in seen_units):
                return httpx.Response(422,json={'error':'primary_requote_invalid_or_seen_unit'})
            seen_units.add(uid)
        response.extensions['rice_requote_verified']=(token,total)
        return response
    return checked


PRIMARY_QUOTE_OPEN=115


def primary_rotation_qty(units_needed,open_qty,now):
    # v41이 같은 견적을 받을 칸(수량 1 견적이 열려 있음)에서만 2, 그것도 열려 있으면 3. 남은 필요 이하.
    def is_open(qty):
        return now-open_qty.get(qty,-PRIMARY_QUOTE_OPEN)<PRIMARY_QUOTE_OPEN
    if not is_open(1):
        return 0
    for qty in (2,3):
        if qty<=units_needed and not is_open(qty):
            return qty
    return 0


def primary_mixed_gate():
    try:
        gate=runpy.run_path('tools/restock_quote_economics/logic.py').get('mixed_lot_gate')
    except Exception:
        return None
    return gate if callable(gate) else None


def primary_rotated_quote(quote, sku, cap, seen_units, root, slot, clock):
    def checked(body):
        if 'sku' not in body:
            return quote(body)
        if body.get('sku')!=sku or body.get('qty') not in (2,3):
            return httpx.Response(422,json={'error':'primary_requote_wrong_order'})
        response=quote(body)
        if response.status_code!=402:
            return response
        try:
            data=response.json()
            token,total,units=data.get('quote'),data.get('total'),data.get('units')
            grades=[u.get('grade') for u in units] if isinstance(units,list) else []
        except (ValueError,AttributeError):
            token,total,units,grades=None,None,None,[]
        if (len(grades)!=body['qty'] or any(g not in ('A','B','C') for g in grades)
                or not isinstance(token,str) or not token.startswith('q-')
                or type(total) is not int or not 0<total<=cap):
            return httpx.Response(422,json={'error':'primary_rotation_grade_or_budget'})
        uids=[u.get('unit') or u.get('id') for u in units]
        if any(not isinstance(uid,str) or not uid or u.get('sku',sku)!=sku for uid,u in zip(uids,units)):
            return httpx.Response(422,json={'error':'primary_requote_invalid_or_seen_unit'})
        if seen_units is not None and any(uid in seen_units for uid in uids):
            return httpx.Response(422,json={'error':'primary_requote_invalid_or_seen_unit'})
        if 'C' in grades:
            # 혼합 견적 v2 판정 함수 그대로(표식·상한·원장 모두 그 함수 안). 없거나 꺼져 있으면 거절.
            gate=primary_mixed_gate()
            try:
                accepted=gate is not None and gate(root,sku,units,int(clock()),slot) is True
            except Exception:
                accepted=False
            if not accepted:
                if seen_units is not None:
                    seen_units.update(uid for uid,g in zip(uids,grades) if g=='C')
                return httpx.Response(422,json={'error':'primary_rotation_c_not_accepted'})
        if seen_units is not None:
            seen_units.update(uids)
        response.extensions['rice_requote_verified']=(token,total)
        return response
    return checked


def floor_quote_159(quote, sku, limit, cap):
    def checked(body):
        if 'sku' not in body:
            return quote(body)
        quantity=body.get('qty')
        if body.get('sku')!=sku or type(quantity) is not int or not 0<quantity<=limit:
            return httpx.Response(422,json={'error':'primary_floor_159_wrong_order'})
        response=quote(body)
        if response.status_code!=402:
            return response
        try:
            data=response.json()
            token,total,units=data.get('quote'),data.get('total'),data.get('units')
        except (ValueError,AttributeError):
            token,total,units=None,None,None
        if (not isinstance(token,str) or not token.startswith('q-')
                or type(total) is not int or not 0<total<=cap or not isinstance(units,list)
                or len(units)!=quantity or any(not isinstance(row,dict) or row.get('sku',sku)!=sku
                                             or row.get('grade') not in ('A','B') for row in units)):
            return httpx.Response(422,json={'error':'primary_floor_159_unverified_grade_qty_or_budget'})
        response.extensions['rice_requote_verified']=(token,total)
        return response
    return checked


def _view_runtime():
    from fractions import Fraction

    import json

    import math

    from pathlib import Path

    HOUR = 3600

    AB = ("A", "B")

    EGG = "Gab7c8b3d"

    STRICT_C = {EGG}

    KIMCHI_C1 = "G02f9f99c"  # C-022

    FISH = {"G0d8316fb", "G045659e8", "G82c2dc86"}

    def reference_number(value):
        """The producer serializes int, decimal, or Fraction median (e.g. 4999/2)."""
        if isinstance(value, bool) or not isinstance(value, (int, float, str, Fraction)):
            return None
        try:
            return Fraction(str(value))
        except (ValueError, ZeroDivisionError, OverflowError):
            return None

    def valid_price(pair):
        return (isinstance(pair, (list, tuple)) and len(pair) == 2
                and all(type(n) in (float, int) and math.isfinite(n) and n > 0 for n in pair))

    def lot_override(sku, units, now, c_median, context):
        """Original guard inputs only. Never consult a stored accepted flag or settlement."""
        counts = [u for u in units if u["grade"] == "C"]
        if not counts:
            return True, "ab_grade"
        if context is None or type(context.get("stock_c_at_quote")) is not int:
            return None, "stock_c_unknown"
        if context["stock_c_at_quote"] >= (12 if sku == "G08f8a849" else 5):
            return False, "c_exception_on_hand_limit"
        mixed = len(counts) == 1 and len(units) > 1
        if sku in FISH or (sku == EGG and context.get("egg_policy_enabled") is True):
            if not mixed:
                return False, "c_exception_requires_exactly_one_mixed"
            if any(type(u.get("expires_at")) not in (int,float) or not math.isfinite(u["expires_at"]) or u["expires_at"] <= now for u in units):
                return False, "c_exception_evidence_invalid"
            field = "egg_expected_credits" if sku == EGG else "fish_expected_credits"
            value = reference_number(context.get(field))
            if value is None:
                return False, field + "_unproven"
            if sku in FISH and context.get("fish_enabled") is not True:
                return None, "fish_enabled_unproven"
            return value > 0, field + ("_positive" if value > 0 else "_not_positive")
        if sku == EGG and context.get("egg_policy_enabled") is not False:
            return None, "egg_policy_unknown"
        if sku == KIMCHI_C1:
            if not mixed:
                return False, "c_exception_requires_exactly_one_mixed"
            c = counts[0]
            if (type(c.get("cost")) is not int or c["cost"] <= 0 or type(c.get("expires_at")) not in (int, float)
                    or not math.isfinite(c["expires_at"])):
                return False, "c_exception_evidence_invalid"
            median = reference_number(c_median)
            if median is None or median <= 0:
                return False, "c_reference_missing"
            if 10 * c["cost"] > 7 * median:
                return False, "c_cost_over_70_pct"
            if c["expires_at"] - now < 72 * HOUR:
                return False, "c_life_below_72h"
            return True, "kimchi_c1"
        if sku in STRICT_C:
            return False, "strict_c_rejected"
        turnover = reference_number(context.get("turnover_24h"))
        if turnover is None:
            return None, "turnover_unknown"
        if turnover >= Fraction(1, 2):
            if mixed and (type(counts[0].get("cost")) is not int or counts[0]["cost"] <= 0
                          or type(counts[0].get("expires_at")) not in (int,float) or counts[0]["expires_at"] <= now):
                return False, "c_exception_evidence_invalid"
            return mixed, "turnover_mixed" if mixed else "c_exception_requires_exactly_one_mixed"
        median = reference_number(c_median)
        if median is None or median <= 0:
            return None, "c_reference_missing"
        if any(10 * u["cost"] > 7 * median for u in counts):
            return False, "c_cost_over_70_pct"
        if any(u["expires_at"] - now < (min(72 * HOUR, 1797260340 - int(now) + 600) if sku == "G5c96ee78" and now < 1797260340 else 72 * HOUR) for u in counts):   # C-039 두부 C만
            return False, "c_life_below_72h"
        return True, "base_c"

    grade_lot_policy = lot_override

    def judge_unit(unit, now, *, floor=None, ceiling=None, min_life_h=12, c_median=None,
                   c_min_life_h=72, c_max_cost_ratio=0.7):
        if not isinstance(unit, dict) or unit.get("grade") not in ("A", "B", "C"):
            return False, "unit_unknown"
        expires, cost = unit.get("expires_at"), unit.get("cost")
        if type(now) not in (int, float) or not math.isfinite(now) or type(expires) not in (int, float) or not math.isfinite(expires) or type(cost) is not int or cost <= 0:
            return False, "unit_unknown"
        if expires - now < min_life_h * HOUR:
            return False, "life_below_min"
        if unit["grade"] == "C":
            if expires - now < c_min_life_h * HOUR:
                return False, "c_life_below_72h"
            median = reference_number(c_median)
            if median is None or median <= 0:
                return None, "c_reference_missing"
            if cost > Fraction(str(c_max_cost_ratio)) * median:
                return False, "c_cost_over_70_pct"
        if not valid_price((floor, ceiling)):
            return None, "effective_price_missing"
        if floor > ceiling:
            return False, "floor_above_ceiling"
        return True, None

    def judge_lot(sku, qty, units, now, *, price=None, seen=(), lot_override=None, lot_context=None, **unit_rules):
        """Unknown falls through to the existing path. An exception can only affect C-grade rules."""
        if type(qty) is not int or qty < 1 or not isinstance(units, list) or len(units) != qty:
            return {"action":"stop", "reason":"quote_units_unknown", "verdicts":[]}
        ids = [u.get("unit") if isinstance(u,dict) else None for u in units]
        if not all(isinstance(i,str) and i for i in ids):
            return {"action":"stop", "reason":"unit_id_unknown", "verdicts":[]}
        if any(u.get("sku", sku) != sku for u in units):
            return {"action":"stop", "reason":"unit_sku_mismatch", "verdicts":[]}
        if len(set(ids)) != qty:
            return {"action":"stop", "reason":"duplicate_units", "verdicts":[]}
        if any(uid in seen for uid in ids):
            return {"action":"stop", "reason":"seen_unit", "verdicts":[]}
        verdicts = []
        c_policy, policy_reason = None, None
        if lot_context is not None:
            if any(unit.get("grade") not in ("A", "B", "C") or type(unit.get("cost")) is not int or unit["cost"] <= 0
                   or type(unit.get("expires_at")) not in (int, float) or not math.isfinite(unit["expires_at"]) for unit in units):
                return {"action":"stop", "reason":"unit_unknown", "verdicts":[]}
            c_policy, policy_reason = grade_lot_policy(sku,units,now,unit_rules.get("c_median"),lot_context)
        elif lot_override is not None:
            c_policy = lot_override(units) is True
            policy_reason = "supplied_c_grade_override"

        for uid, unit in zip(ids, units):
            pair = price(unit) if price else None
            floor, cap = pair if valid_price(pair) else (None, None)
            ok, reason = judge_unit(unit, now, floor=floor, ceiling=cap, **unit_rules)
            if unit.get("grade") == "C" and (lot_context is not None or c_policy is True):
                # Apply the existing policy only inside C grading. Identity, life and price remain binding.
                required_h = max(12, unit_rules.get("min_life_h", 12))
                if reason != "unit_unknown" and unit["expires_at"] - now < required_h * HOUR:
                    ok, reason = False, "life_below_min"
                elif reason != "unit_unknown":
                    if c_policy is not True:
                        ok, reason = c_policy, policy_reason
                    elif not valid_price(pair):
                        ok, reason = None, "effective_price_missing"
                    elif floor > cap:
                        ok, reason = False, "floor_above_ceiling"
                    else:
                        ok, reason = True, None
            verdicts.append((uid,unit.get("grade"),ok,reason))
        result = {"verdicts":verdicts, "policy_reason":policy_reason}
        if any(v[2] is None for v in verdicts):
            return dict(result,action="unknown",reason=next(v[3] for v in verdicts if v[2] is None))
        if all(v[2] is True for v in verdicts):
            return dict(result,action="buy",qty=qty,override=bool(c_policy and any(u["grade"]=="C" for u in units)))
        survivors = [v[0] for v in verdicts if v[2] and v[1] in AB]
        if survivors:
            return dict(result,action="requote",qty=len(survivors),eligible=survivors,exclude=[v[0] for v in verdicts if not v[2]])
        return dict(result,action="stop",reason="no_eligible_ab")

    def decide_observed(sku, units, now, prices, *, c_median=None, seen=(), override=None, lot_context=None):
        if not isinstance(units, list):
            return {"action":"stop","reason":"quote_units_unknown","verdicts":[]}
        if type(now) not in (int, float) or not math.isfinite(now):
            return {"action":"unknown","reason":"observation_time_missing","verdicts":[]}
        if not isinstance(prices, dict):
            prices = {}
        # A checking pass may not convert missing price data into an implicit acceptance.
        if any(not isinstance(u,dict) or not isinstance(u.get("unit"),str) or not u["unit"] for u in units):
            return {"action":"stop","reason":"unit_id_unknown","verdicts":[]}
        if any(not valid_price(prices.get(u["unit"])) for u in units):
            return {"action":"unknown","reason":"effective_price_missing","verdicts":[]}
        if any(u.get("grade") == "C" for u in units) and lot_context is None and override is None:
            return {"action":"unknown","reason":"lot_policy_context_missing","verdicts":[]}
        return judge_lot(sku,len(units),units,now,price=lambda u:prices.get(u["unit"]),seen=seen,
                         lot_override=override,lot_context=lot_context,c_median=c_median)
    return decide_observed
_view_judge=_view_runtime()

"""Call the read-only judge around one v32 quote call. This code never issues a request."""
import hashlib
import json

_VIEW_INPUTS = ('supply-402-price-eligibility', 'restock-sellable-floor', 'c-prevention-windows', 'primary-purchase-headroom-cohorts')

def _view_deltas(paths, offsets):
    deltas = {}
    for name, path in paths.items():
        if not path.is_file():
            deltas[name] = []
            continue
        with path.open('rb') as stream:
            stream.seek(offsets[name])
            chunk = stream.read(262145)
        if len(chunk) > 262144:
            raise ValueError('quote journal delta exceeds observation limit')
        deltas[name] = [json.loads(line) for line in chunk.splitlines() if line]
    return deltas

def _view_price_inputs(q, floor_rows, mode, headroom_rows=()):
    digest = q['quote_hash'][:12]
    exact = [r for r in floor_rows if r.get('quote_digest') == digest and r.get('sku') == q['sku']]
    unit_set = {hashlib.sha256(u['unit'].encode()).hexdigest()[:12] for u in q['units'] if u.get('unit')}
    overrides = [r for r in floor_rows if r.get('event')=='owner_cap_stockout_approved'
                 and r.get('sku')==q['sku'] and r.get('slot')==q['slot']
                 and {v.get('unit') for v in r.get('eligible_ab') or ()}==unit_set]
    if len(overrides)==1:exact=overrides
    elif overrides:exact=[]
    headroom = [r for r in headroom_rows if r.get('quote_sha256')==q['quote_hash'] and not r.get('event')]
    prices = {}
    for u in q['units']:
        uid = u.get('unit') or u.get('id')
        if not uid:
            continue
        short = hashlib.sha256(uid.encode()).hexdigest()[:12]
        hits = [b for r in exact for group in ('blocked', 'eligible_ab') for b in r.get(group) or ()
                if isinstance(b, dict) and b.get('unit') == short]
        pairs = {(b.get('floor'), b.get('effective_ceiling')) for b in hits}
        if mode == 'current_effective' and len(pairs) == 1:
            prices[uid] = pairs.pop()
        if mode == 'current_effective' and len(headroom)==1:
            pair = {(v.get('floor'),v.get('cap')) for v in headroom[0].get('units',[]) if v.get('unit')==uid}
            if len(pair)==1: prices[uid]=pair.pop()
        elif mode == 'configured_owner':
            prices[uid] = (u.get('economic_floor_credits'), u.get('planned_sale_credits'))
    return prices

def _view_price_observation(q,floor_rows,mode):
    # These values describe the quote. The router uses its existing independent inputs.
    try:
        existing=_view_price_inputs(q,floor_rows,mode) if mode=='current_effective' else {}
    except (ValueError,TypeError,KeyError,AttributeError):
        existing={}
    observed=[]
    identities=[u.get('unit') or u.get('id') for u in q['units']]
    if (type(q.get('qty')) is not int or q['qty']!=len(identities)
            or not all(isinstance(uid,str) and uid for uid in identities)
            or len(set(identities))!=len(identities)):
        return {'price_observation_reason':'quote_unit_identity_incomplete'}
    for identity,unit in zip(identities,q['units']):
        pair=existing.get(identity)
        source='sellable_floor'
        if not (pair and all(type(value) is int and value>0 for value in pair)):
            pair=(unit.get('economic_floor_credits'),unit.get('planned_sale_credits'))
            source='eligibility_402'
        if all(type(value) is int and value>0 for value in pair):
            observed.append({'unit':hashlib.sha256(identity.encode()).hexdigest()[:16],
                             'floor':pair[0],'sale_price':pair[1],'price_source':source})
    output={'price_observations':observed}
    if observed:
        sources={row['price_source'] for row in observed}
        output['price_source']='eligibility_402' if 'eligibility_402' in sources else 'sellable_floor'
    if len(observed)!=len(identities):
        output['price_observation_reason']='partial_unit_price_evidence' if observed else 'effective_price_missing'
    return output


def _view_decision(q, floor_rows, grades, seen, mode, headroom=()):
    sku, units = q['sku'], q['units']
    if q.get('qty') != len(units):
        return {'action':'unknown','reason':'request_quantity_mismatch'}
    # v12 can reject cost above the tighter baseline margin even when floor <= median.
    # Never report that unit as payable merely because the projected price pair passes.
    effective_digest = q['quote_hash'][:12]
    for row in floor_rows:
        if row.get('sku')!=sku or row.get('quote_digest')!=effective_digest or row.get('rule')!='primary_market_headroom':
            continue
        for loss in row.get('blocked') or ():
            floor, ceiling = loss.get('floor'), loss.get('effective_ceiling')
            if type(floor) is int and type(ceiling) is int and floor <= ceiling:
                return {'action':'unknown','reason':'existing_extra_cost_guard'}
    matches = [r for r in grades if r.get('sku') == sku and r.get('slot') == q['slot']
               and r.get('event') in ('quote','quote_grade_gate') and r.get('qty') == q['qty']
               and r.get('grades') == [u.get('grade') for u in units]]
    context = dict(matches[0]) if len(matches) == 1 else None
    if context:
        if context.get('egg_expected_credits') is not None:
            context['egg_policy_enabled'] = True
        if context.get('fish_expected_credits') is not None:
            context['fish_enabled'] = True
    return _view_judge(sku, units, q['at'], _view_price_inputs(q, floor_rows, mode, headroom), seen=seen,
                       c_median=context.get('ab_median') if context else None, lot_context=context)

def _view_append(root, row):
    # Only the new shadow journal is written. No token, raw request, wallet, or customer text.
    with (root/'unified-buy-view.jsonl').open('a', encoding='utf-8') as sink:
        sink.write(json.dumps(row, separators=(',',':'))+'\n')

def _view_quote(original, root, slot, sku, seen, scope, mode, *, payment_scope=None, clock=None):
    paths = {name:root/(name+'.jsonl') for name in _VIEW_INPUTS}
    def captured(request):
        if request.get('sku') != sku:
            return original(request)
        try:
            offsets = {name:path.stat().st_size if path.is_file() else 0 for name,path in paths.items()}
        except OSError:
            return original(request)
        # The original path runs exactly once and retains ownership of every exception and response.
        response = original(request)
        try:
            added = _view_deltas(paths, offsets)
            rows=[q for q in added[_VIEW_INPUTS[0]] if q.get('slot')==slot and q.get('sku')==sku]
            final=response
            for q in rows:
                units=q.get('units') or []
                decision = (_view_decision(q, added[_VIEW_INPUTS[1]], added[_VIEW_INPUTS[2]], seen, mode, added[_VIEW_INPUTS[3]])
                            if scope is None or sku in scope else {'action':'legacy','reason':'outside_partial_scope'})
                unit_keys=[u.get('unit') or u.get('id') for u in units]
                final, resolved = _decision_apply(response, request, rows, decision, slot=slot,
                                                  sku=sku, mode=mode, payment_scope=payment_scope, clock=clock)
                if (len(rows)==1 and response.status_code==422
                        and response.extensions.get('long_primary_c_rejection')==q.get('quote_hash')):
                    decision={'action':'stop','reason':'long_target_ab_only'}
                elif resolved=='purchase_stockout_exact':
                    decision={'action':'buy','reason':'purchase_stockout_exact'}
                rejected = getattr(final,'status_code',None)==422
                _view_append(root, {'at':q['at'],'slot':slot,'sku':sku,'quote':q['quote_hash'][:12],
                    'count':len(units),'unit_keys':[hashlib.sha256(x.encode()).hexdigest()[:16] for x in unit_keys if x],
                    'action':decision['action'],'reason':decision.get('reason'),
                    'status':getattr(response,'status_code',None),'mode':mode,
                    'effective_status':getattr(final,'status_code',None),'decision_route':resolved,
                    **(_view_price_observation(q,added[_VIEW_INPUTS[1]],mode)
                       if len(rows)==1 else {'price_observation_reason':'ambiguous_quote_observation'})})
                if rejected:
                    seen.update(x for x in unit_keys if x)
            return final
        except Exception as exc:
            # Never change a transaction in response to a shadow/audit fault.
            try:_view_append(root,{'slot':slot,'sku':sku,'action':'audit_fault','reason':type(exc).__name__})
            except Exception:pass
        return response
    return captured

from dataclasses import dataclass
import re

DIGEST=re.compile(r"[0-9a-f]{64}")

@dataclass(frozen=True)
class QuoteFrame:
    digest: str
    sku: str
    slot: int
    units: tuple[str,...]
    evidence_complete: bool
    market_http_status: int

def route(old, observed, verdict, *, enabled, pending_payment, original_split_proof=False):
    """Legacy transport stays the owner of 402, retries, 429/limits and settlement."""
    if enabled is not True or pending_payment is not False:
        return 'legacy'
    if not isinstance(old,QuoteFrame) or not isinstance(observed,QuoteFrame) or not isinstance(verdict,dict):
        return 'legacy'
    origin=(old.digest,old.sku,old.slot,old.units,old.market_http_status)
    proof=(observed.digest,observed.sku,observed.slot,observed.units,observed.market_http_status)
    if (origin!=proof or observed.evidence_complete is not True or not isinstance(observed.digest,str)
            or not DIGEST.fullmatch(observed.digest) or not observed.units
            or not all(isinstance(unit,str) and unit for unit in observed.units) or len(set(observed.units))!=len(observed.units)):
        return 'legacy'
    action=verdict.get('action')
    if old.market_http_status!=402:
        # An existing guarded split may be observed; it already owns the queue and counters.
        return 'existing_split' if old.market_http_status==422 and original_split_proof is True and action=='requote' else 'legacy'
    if action=='unknown':
        return 'legacy'
    details=verdict.get('verdicts')
    if not isinstance(details,list) or len(details)!=len(old.units) or any(
        not isinstance(row,(list,tuple)) or len(row)!=4 for row in details):
        return 'legacy'
    if tuple(r[0] for r in details)!=old.units:
        return 'legacy'
    bools=[r[2] for r in details]
    if any(value is not True and value is not False for value in bools):
        return 'legacy'
    if action=='buy' and all(bools):
        return 'allow_existing_402'
    if action=='stop' and not any(bools):
        return 'decline_before_payment'
    # New single-unit quote paths must use a genuine existing proof and its own counters.
    return 'legacy'

# Active decisions depend on exact 402 evidence. Existing quote/coin functions own all payment.
def _decision_apply(response, request, quotes, decision, *, slot, sku, mode, payment_scope, clock):
    if response.status_code != 402 or mode!='current_effective' or payment_scope is None or clock is None:
        return response, 'legacy'
    if len(quotes)!=1 or (payment_scope/'supply-payment.json').exists():
        return response, 'legacy'
    q=quotes[0]
    if type(q.get('at')) is not int or not slot<=q['at']<=slot+180 or not 0<=int(clock())-q['at']<=3:
        return response, 'legacy'
    units=q.get('units')
    verdicts=decision.get('verdicts')
    if not isinstance(units,list) or not units or not isinstance(verdicts,list):
        return response, 'legacy'
    if q.get('sku')!=sku or type(request.get('qty')) is not int or request['qty']!=q.get('qty') or q['qty']!=len(units):
        return response, 'legacy'
    payload=response.json()
    token=payload.get('quote')
    returned=payload.get('units')
    if not isinstance(token,str) or not token.startswith('q-') or not isinstance(returned,list) or len(returned)!=len(units):
        return response, 'legacy'
    digest=hashlib.sha256(token.encode()).hexdigest()
    if digest!=q.get('quote_hash'):
        return response, 'legacy'
    def facts(seq):
        return [(u.get('unit') or u.get('id'),u.get('grade'),u.get('cost'),u.get('expires_at')) for u in seq]
    if (not all(isinstance(u,dict) and u.get('sku',sku)==sku for u in returned)
            or facts(returned)!=facts(units)):
        return response, 'legacy'
    ids=tuple(u[0] for u in facts(units))
    exception=response.extensions.get('r4_purchase_stockout_exact')
    if (isinstance(exception,dict) and q['qty']==1 and exception.get('quote_digest')==digest
            and exception.get('unit')==ids[0] and exception.get('sku')==sku
            and exception.get('grade')==units[0]['grade'] and exception.get('cost')==units[0]['cost']
            and exception.get('total_quote')==payload.get('total')):
        return response,'purchase_stockout_exact'
    frozen=QuoteFrame(digest,sku,slot,ids,True,402)
    action=route(frozen,frozen,decision,enabled=True,pending_payment=False)
    if action!='decline_before_payment':
        return response, action
    # Only independently proved floor-versus-cap rejection of a whole A/B lot is active.
    # Mixed C, age/identity cutoffs and all selective requotes remain with their current owners.
    if not all(grade in ('A','B') and ok is False and why=='floor_above_ceiling'
               for _,grade,ok,why in verdicts):
        return response, 'legacy'
    if (payment_scope/'supply-payment.json').exists():
        return response, 'legacy'
    reply=httpx.Response(422,json={'error':'unified_buy_floor_above_ceiling'},
                         extensions={'r4_unified_buy_decision':'decline_before_payment'})
    return reply, action

