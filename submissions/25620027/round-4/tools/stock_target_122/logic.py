"""122's decision kernel. It has no market, filesystem, or payment capabilities."""

HOUR = 3600
MAINS = frozenset({'Gab7c8b3d','G02f9f99c','G159be1f8','G82c2dc86','G045659e8',
                   'G6e208aec','G08f8a849','G5c96ee78'})


def decision_input(data, sku, now, inventory=None):
    recent = [w for w in data['windows'] if w['sku']==sku and now-6*HOUR<=w['at']<now]
    latest = max(recent,key=lambda w:w['at'],default={})
    stock = latest.get('stock_ab') if inventory is None else inventory.get(sku)
    active = [w for w in recent if type(w['wanted']) is int and w['wanted']>0]
    wanted = sum(w['wanted'] for w in active)
    got = sum(min(w['wanted'], w['bought']) for w in active)
    observed = sum(w['observed'] for w in active)
    priced_out = sum(w['price_blocks'] for w in active)
    price_block = bool(observed and 2*priced_out>=observed)
    covered = bool(wanted and all(w.get('evidence_complete') is True for w in active))
    signal = ('price' if price_block else 'missing' if not covered else
              'ok' if got*5>=wanted*4 else 'buying')
    events = [r for r in data['events'] if now-6*HOUR<=r['at']<now]
    sales_known = data['complete_ledger'] is True and not any(
        r['kind']=='unresolved_sale' for r in events)
    own = sum(r['count'] for r in events if r['sku']==sku and r['kind']=='sale')
    demand = sum(r['count'] for r in data['inquiries'] if r['sku']==sku and now-6*HOUR<=r['at']<now)
    budget, unit = latest.get('budget'), latest.get('unit_budget')
    cap = budget//unit if type(budget) is int and type(unit) is int and budget>=0 and unit>0 and now-latest['at']<=HOUR else None
    return {'sale_6h':own,'inquiry_6h':demand,'ab':stock,
            'stockout_windows':sum(w['stock_ab']==0 for w in recent),
            'capture':got/wanted if wanted else None,'capture_wanted':wanted,
            'capture_received':got,'price_blocks':priced_out,'observed_ab':observed,
            'price_block_share':priced_out/observed if observed else None,'signal':signal,
            'sales_known':sales_known,'budget_target_cap':cap,'inquiries_known':data.get('inquiries_known',True)}


def review_input(data, sku, at):
    lo,hi=at-2*HOUR,at+2*HOUR
    result={'complete':data['complete_ledger'] is True and data['start']<=lo and data['end']>=hi,
            'sale_before':0,'sale_after':0,'loss_before':0,'loss_after':0,
            'market_before':0,'market_after':0,'c_coverage':data.get('c_coverage') is True}
    for r in data['events']:
        if r['kind']=='unresolved_c' and r['sku']==sku and r['at']<hi and r['until']>lo:
            result['c_coverage']=False
        if not lo<=r['at']<hi:
            continue
        suffix='before' if r['at']<at else 'after'
        if r['kind'] in ('unresolved_sale','unresolved_expiry'):
            result['complete']=False
        if r['sku']!=sku:
            continue
        if r['kind']=='sale':
            result['sale_'+suffix]+=r['count']
        if r['kind'] in ('sale','market_sale'):
            result['market_'+suffix]+=r['count']
        if r['kind'] in ('expire','c_drop'):
            result['loss_'+suffix]+=r['count']
    # Observed expiries alone are insufficient to compare the combined metric
    # when either period's C transition observations are missing.
    return result


def review_sku(metrics):
    if not metrics['complete'] or not metrics['c_coverage']:
        return 'hold_incomplete'
    return ('rollback' if metrics['sale_after']<metrics['sale_before']
            and metrics['loss_after']>metrics['loss_before'] else 'keep')


def pick(targets, scope, frames, cooldowns, *, now, restores=()):
    forbidden = set(scope['trials']) | set(scope['exclusions'])
    for prior, evidence in sorted(restores,key=lambda pair:(pair[0]['at'],pair[0]['sku'])):
        sku=prior['sku']
        floor=max(1,scope['primary_floors'].get(sku,0),scope['owner_floors'].get(sku,0))
        if (review_sku(evidence)=='rollback' and sku in MAINS-forbidden and
                type(prior['from']) is int and floor<=prior['from']<prior['to'] and
                targets.get(sku)==prior['to']):
            return {'sku':sku,'from':prior['to'],'to':prior['from'],'rule':'sku_review_restore',
                    'metric':evidence,'review_apply_at':prior['at'],'restored_owner_row_sha':prior['row_sha']}
    candidates=[]
    for sku, old in targets.items():
        if sku not in MAINS-forbidden or cooldowns.get(sku,0)>now or type(old) is not int or not 1<=old<=20:
            continue
        row=frames.get(sku)
        if not row or row['sales_known'] is not True:
            continue
        floor=max(1,scope['primary_floors'].get(sku,0),scope['owner_floors'].get(sku,0))
        if (row['stockout_windows']>=2 and (row['sale_6h']>0 or
                (row['inquiries_known'] and row['inquiry_6h']>0)) and row['signal']=='ok'):
            cap=row['budget_target_cap']
            if type(cap) is not int:
                continue
            increase=2 if row['stockout_windows']>=4 else 1
            new=min(old+increase, (3*old)//2, cap,20)
            if new>old and new>=floor:
                candidates.append(((-row['stockout_windows'],-row['sale_6h'],sku),
                                   {'sku':sku,'from':old,'to':new,'rule':'sku_stockout_6h','metric':row}))
        elif type(row.get('ab')) is int and row['ab']>=old and row['sale_6h']==0 and old>floor:
            candidates.append(((0,0,sku),{'sku':sku,'from':old,'to':old-1,'rule':'sku_no_sales_6h','metric':row}))
    return min(candidates,key=lambda it:it[0])[1] if candidates else None


def package_guard(*, first=None, recent=None, payment_mismatch=False, before=None, after=None):
    if payment_mismatch is True:
        return 'payment_unit_mismatch'
    if first is not None and first<4:
        return 'first5_orders_below4'
    if recent is not None and recent<5:
        return 'recent10_orders_below5'
    if before is not None and after is not None and (
            after['book']<before['book'] and after['ab_up']*before['ab_total']<before['ab_up']*after['ab_total']
            and after['ab_total']>0 and before['ab_total']>0 and after['expired']>before['expired']):
        return 'paired_two_hour_all_worse'
    return None



"""Pure decision rules for a single 122 owner. The host writer remains the only writer."""
from math import isfinite

MIN_MARKET_PROFIT_CREDITS = 500
MAX_TARGET = 20
MAX_HOURLY_TARGET_CHANGE = 5


def number(metrics, name):
    value = metrics.get(name)
    return value if type(value) in (int, float) and isfinite(value) else None


def decide(targets, metrics, *, owner_floors, primary_floors, exclusions, trials, cooldown):
    proposals = []
    net_change = 0
    for sku, row in sorted(metrics.items()):
        if sku in trials or sku in cooldown:
            continue
        current = targets.get(sku, 0)
        bounds = (owner_floors.get(sku, 0), primary_floors.get(sku, 0))
        if any(type(value) is not int or not 0 <= value <= MAX_TARGET for value in (current, *bounds)):
            raise ValueError('invalid target or floor')
        floor = max(bounds)
        if not current:
            sold = number(row, 'market_sales_24h')
            profit = number(row, 'market_profit_per_unit_credits')
            if (sku in exclusions or row.get('market_complete_24h') is not True
                    or sold is None or sold < 20 or profit is None or profit < MIN_MARKET_PROFIT_CREDITS):
                continue
            new, reason = max(2, floor), 'qualifying_market_demand'
        else:
            new, reason = existing_target(current, floor, sku in exclusions, row)
        change = new - current
        if not change or abs(net_change + change) > MAX_HOURLY_TARGET_CHANGE:
            continue
        proposals.append({'sku': sku, 'from': current, 'to': new, 'rule': reason})
        net_change += change
    return proposals


def existing_target(current, floor, excluded, row):
    expiry = number(row, 'expiry_cost_24h')
    opportunity = number(row, 'stockout_opportunity_credits')
    profit = number(row, 'sales_profit_24h')
    sold = number(row, 'own_ab_sales_24h')
    bought = number(row, 'own_ab_bought_24h')
    shelf = number(row, 'shelf_hours')
    can_reduce = (expiry is not None and opportunity is not None and 0 <= opportunity <= expiry)
    if can_reduce and row.get('own_complete_48h') is True and number(row, 'own_sales_48h') == 0 and not floor:
        return 0, 'no_own_sales_48h'
    if (can_reduce and row.get('own_complete_24h') is True and profit is not None
            and expiry > profit and current > max(1, floor)):
        return current - 1, 'expiry_loss_above_sales_profit'
    if (not excluded and row.get('own_complete_24h') is True and row.get('certified_ab_stock') == 0
            and row.get('expiries_24h') == 0 and bought is not None and bought > 0
            and sold is not None and sold >= bought and shelf is not None and shelf > 0):
        cap = min(MAX_TARGET, int(sold * shelf / 48))
        if current < cap:
            return current + 1, 'sold_through_24h'
    return current, None

"""Calculate and journal bounded stock-target proposals and apply requests."""

from pathlib import Path
import fcntl
import hashlib
import json
import time

HOUR = 3600
PRIMARY = frozenset(('G08f8a849', 'Gab7c8b3d', 'G045659e8', 'G82c2dc86',
                     'G02f9f99c', 'G159be1f8'))


def proposals(targets, metrics, bought_value, revenue, review, cooldown, min_signals=None):
    balance = 100 * bought_value > 90 * revenue
    changes = []
    delta = 0

    def add(sku, target, rule):
        nonlocal delta
        old = targets[sku]
        floor = 2 if sku in PRIMARY else 1
        row=metrics[sku]
        if min_signals is not None and sku in PRIMARY and target < old:
            net=row.get('net_24h_credits')
            if (target != old - 1 or not row['bought'] or 10*row['expired'] < row['bought']
                    or type(net) not in (int,float) or not -float('inf') < net <= 0):
                return False
        if sku in cooldown or any(row['sku'] == sku for row in changes):
            return False
        if (target and not floor <= target <= 8) or (not target and sku in PRIMARY):
            return False
        if target == old or abs(delta + target - old) > 5:
            return False
        changes.append({'sku': sku, 'from': old, 'to': target, 'rule': rule,
                        'metric': {**metrics[sku], 'buy_1h': bought_value, 'revenue_1h': revenue}})
        delta += target - old
        return True

    if balance:
        lowered = 0
        for sku in sorted(targets.keys() - PRIMARY, key=lambda sku: (metrics[sku]['sold'], sku)):
            if lowered == 3:
                break
            lowered += add(sku, targets[sku] - 1, 'inventory_balance') if targets[sku] > 1 else 0

    for sku, old in targets.items():
        row = metrics[sku]
        if row['mixed_rejections'] >= 3 and old > 2:
            if add(sku, old-1 if min_signals is not None and sku in PRIMARY else 2, 'long_mixed_rejections'):
                continue
        if (not balance and min_signals is not None and row.get('review_stockout_complete') is True
                and type(row.get('review_stockout_buyers')) is int and row['review_stockout_buyers']>=min_signals
                and add(sku,old+1,'review_stockout')):
            continue
        if not review or not row['bought']:
            continue
        floor = 2 if sku in PRIMARY else 1
        if row['sold'] == 0 and row['market'] < 10 and sku not in PRIMARY:
            add(sku, 0, 'no_demand')
        elif 20 * row['expired'] >= row['bought']:
            add(sku, max(floor, old - 1), 'expiry_rate')
        elif (not balance and row['sold'] >= row['bought'] and row['expired'] == 0
              and row['ab'] is not None and 2 * row['ab'] <= old and row['shelf_hours'] is not None):
            cap = min(8, int(row['sold'] * row['shelf_hours'] / 48))
            if old < cap:
                add(sku, old + 1, 'sold_through')
    return changes


def run(args, kit):
    state = Path('state')
    marker = state / 'stock-targets-122.json'
    if not marker.is_file():
        return {'state': 'off'}
    policy = json.loads(marker.read_bytes())
    now = int(time.time())
    dry_run = policy.get('dry_run')
    if dry_run is not True and not (dry_run is False and type(policy.get('apply_enabled_at')) is int
                                    and policy.get('review_not_before', now + 1) <= policy['apply_enabled_at'] <= now):
        return {'state': 'review_required'}
    sample = args['sample']
    if not 0 <= now - sample['at'] <= 180:
        return {'state': 'stale_input'}
    slot = (now - 4 * 60) // HOUR
    journal = state / 'stock-target-decisions.jsonl'
    with journal.open('a+', encoding='utf-8') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        last = None
        applied = None
        for line in stream:
            record = json.loads(line)
            if record.get('kind') == 'hour':
                last = record
            elif record.get('kind') == 'apply':
                applied = record
        if last and last['slot'] >= slot and (not policy.get('single_manager') or 'single_boundary' in last):
            return {'state': 'already_recorded'}
        owner = (state / 'owner-buy-list.json').read_bytes()
        digest = hashlib.sha256(owner).hexdigest()
        if sample['owner_sha256'] != digest:
            return {'state': 'owner_changed_during_read'}
        targets = {}
        owner_rows = {}
        for row in json.loads(owner):
            sku, qty = row['sku'], row['qty']
            if sku in owner_rows:
                return {'state': 'owner_input_invalid'}
            row_bytes = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
            owner_rows[sku] = hashlib.sha256(row_bytes).hexdigest()
            if row.get('mode', 'target') == 'target':
                if type(qty) is not int or qty < 1:
                    return {'state': 'owner_input_invalid'}
                targets[sku] = qty
        cooldown = dict(last.get('cooldown', {})) if last else {}
        previous = last['owner_rows'] if last else {}
        previous_sha = last['owner_sha256'] if last else None
        if last and applied and applied['slot'] == last['slot']:
            previous = applied['owner_rows']
            previous_sha = applied['owner_sha256']
        if last and previous_sha != digest:
            for sku in previous.keys() | owner_rows.keys():
                if previous.get(sku) != owner_rows.get(sku):
                    cooldown[sku] = now + 6 * HOUR
        cooldown = {sku: until for sku, until in cooldown.items() if until > now}
        review = not last or slot // 6 > last['slot'] // 6
        from runpy import run_path
        review_source=Path('tools/review_listen/logic.py')
        min_signals=(run_path(str(review_source))['review_threshold'](state)
                     if review_source.is_file() and (state/'review-listen-136.json').is_file() else None)
        paused = sample.get('recovery_blocked',{})
        blocked = {**cooldown, **{sku:stamp for sku,stamp in paused.items() if sku in targets}}
        automation = policy.get('sku_automation') is True and policy.get('single_manager') is True
        if automation:
            unified = sample.get('sku_automation')
            if unified is None:
                return {'state':'sku_automation_input_missing'}
            decision=pick(targets,unified['scope'],unified['frames'],
                          {**blocked,**{s:max(blocked.get(s,0),until) for s,until in unified['cooldowns'].items()}},
                          now=now,restores=unified['reviews'] if policy.get('auto_rollback') is True else ())
            decisions=[decision] if decision else []
        elif policy.get('single_manager') is True:
            unified = sample.get('unified')
            if unified is None:
                return {'state':'single_input_missing'}
            scope = unified['scope']
            unmanaged = set(owner_rows)-set(targets)
            decisions = decide(targets,unified['metrics'],owner_floors=scope['owner_floors'],
                               primary_floors=scope['primary_floors'], exclusions=set(scope['exclusions']),
                               trials=set(scope['trials'])|unmanaged,cooldown=blocked)
            for decision in decisions:
                decision['metric']=sample['metrics'].get(decision['sku'],{})
        else:
            decisions = proposals(targets, sample['metrics'], sample['buy'], sample['revenue'],
                              review, blocked, min_signals)
        frame = {'kind': 'hour', 'at': now, 'slot': slot, 'dry_run': dry_run,
                 'owner_sha256': digest, 'owner_rows': owner_rows, 'cooldown': cooldown,
                 'ledger_seq': sample['seq'], 'review_24h': review,
                 'proposal_count': len(decisions), 'decisions': decisions if not dry_run else []}
        if policy.get('single_manager') is True:
            frame['single_boundary']=unified['boundary']
        if automation:
            frame['automation']=True
        records = [{'at': now, 'slot': slot, 'dry_run': dry_run, **row} for row in decisions]
        stream.write(''.join(json.dumps(row, ensure_ascii=False) + '\n'
                             for row in [*records, frame]))
        stream.flush()
        return {'state': 'recorded', 'at': now, 'proposals': len(decisions)}
