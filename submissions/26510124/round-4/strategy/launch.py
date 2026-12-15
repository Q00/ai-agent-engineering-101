"""Initial stock and service priorities from normalized evidence; no API tools."""
from strategy.economy import natural, timestamp
from strategy.bootstrap import unpaid_charges
from strategy.sales_first import phase, food_priority


def service_priority(data, now):
    """Missing reconciliation is not evidence that no customer is owed money."""
    try:
        service = data['service']
        if not 0 <= now - timestamp(service['checked_at']) <= 300:
            raise ValueError('Refresh payment/settlement/refund reconciliation')
        issues = service['unresolved']
        if not isinstance(issues, list):
            raise ValueError('Verified unresolved transaction list required')
        for issue in issues:
            if (not isinstance(issue, dict) or not isinstance(issue.get('id'), str)
                    or not issue['id'] or issue.get('kind') not in
                    ('paid_unsettled', 'refund_due', 'uncertain_payment', 'tool_failure')):
                raise ValueError('Unknown service incident')
        return {'phase': 'recover' if issues else 'trade', 'restock_allowed': not issues,
                'issues': issues[:32], 'requires_sales_history': False,
                'next': 'Verify and resolve incidents before new stock purchases' if issues
                        else 'Observe demand, buy a small supported lot, sell and reconcile'}
    except (KeyError, TypeError, ValueError):
        return {'phase': 'discover', 'restock_allowed': False, 'requires_sales_history': False,
                'next': 'Forge/read current cards and reconcile wallet, payments, stock and refunds first'}


def launch_plan(data, cfg, now, stock_budget, total_budget, held):
    """Demand-backed launch limits, with the current sales-first policy overlay.

Counters are lifetime confirmed wholesale acquisitions and all-in spending, from
durable receipts; never infer them from current stock or reset when stock is sold.
"""
    limits = cfg['initial_stock']
    from strategy.validation_batch import eligible
    batch=data.get('validation_batch',{})
    history = data['launch']
    acquired = natural(history['acquired_units'])
    spent = natural(history['spent_credits'])
    capital = natural(history['capital_credits'])  # Actual initial grant received, not promised.
    remaining_units = max(0, limits['max_units_total'] - acquired)
    remaining_budget = max(0, capital * limits['max_capital_percent'] // 100 - spent)
    stage = phase(data, cfg, now)
    purchased = set()
    reactive_enabled = False
    if stage:
        # held_cost: only stock still owned counts, so lifetime spending is not a second cap.
        remaining_budget = (stage['remaining_spend_credits'] if stage.get('spend_basis') == 'held_cost'
                            else min(remaining_budget, stage['remaining_spend_credits']))
        if stage['name'] == 'sell_first':
            remaining_units = 0
        elif stage['name'] == 'seed':
            remaining_units = min(1, remaining_units)
        else:
            skus = history.get('purchased_skus')
            if not isinstance(skus, list) or any(not isinstance(s, str) or not s for s in skus):
                skus = None
            if skus is not None and (len(set(skus)) > acquired or (acquired > 0 and not skus)):
                skus = None
            purchased = set(skus or [])
            reactive_enabled = skus is not None
            remaining_units = (max(0, stage['max_distinct_skus'] - len(purchased)) if skus is not None else 0)
    if batch.get('enabled'):
        remaining_units=batch['remaining_units'] if batch.get('status')=='acquiring' else 0
        reactive_enabled=False
    total_cap = min(total_budget, remaining_budget)
    # Old storage/forum dues are part of the supply quote, even for the first lot.
    unpaid = unpaid_charges(data)
    stock_cap = min(stock_budget, max(0, total_cap - unpaid))
    signals = data['demand_signals']
    if not isinstance(signals, list):
        raise ValueError('Observed demand list required')
    candidates, seen = {}, set()
    base_remaining = remaining_units
    reactive_slots = max(0, (stage['max_distinct_skus'] if stage else limits['max_skus'])-len({u['sku'] for u in data['units']}))
    for signal in signals:
        sku, event = signal['sku'], signal['event_id']
        if not isinstance(sku, str) or not sku or not isinstance(event, str) or not event:
            raise ValueError('Demand must name a SKU and an observed event')
        if event in seen:
            continue
        reactive = signal.get('reactive') is True and signal.get('request_count',0) >= 2
        if (not 0 <= now - timestamp(signal['at']) <= (21600 if reactive else limits['demand_max_age_seconds'])
                or signal['kind'] not in ('customer_request', 'public_sale')
                or not str(signal['source']).startswith('https://')):
            continue
        if batch.get('enabled'):
            if not eligible(batch,sku) or held.get(sku,0)>=batch['max_units_per_sku']:continue
        elif held.get(sku,0) or sku in purchased:continue
        product = data['catalog'].get(sku, {})
        # A real request without a wholesale cost is a QUOTE candidate, not an
        # invalid accounting snapshot or permission to buy at catalog list_price.
        if (type(product.get('unit_cost_credits')) is not int or product['unit_cost_credits'] <= 0
                or type(product.get('expected_net_profit_credits')) is not int):
            continue
        if product['kind'] not in ('food', 'goods'):
            continue
        cost = natural(product['unit_cost_credits'], 1)
        profit = product['expected_net_profit_credits']
        if type(profit) is not int or profit <= 0:
            continue
        if (product['kind'] == 'food'
                and natural(product['shelf_seconds']) < limits['min_food_shelf_seconds']):
            continue
        seen.add(event)  # An unpriced alternative must not hide a later quoted SKU.
        candidate = candidates.setdefault(sku, {'sku': sku, 'kind': product['kind'], 'unit_cost_credits': cost,
                                    'signals': 0, 'customer_requests': 0, 'expected_net_profit_credits': profit,
                                    'repeat_requests':signal.get('request_count',0) if reactive else 0,
                                    'food_priority': food_priority(product, cfg) if stage else 0})
        candidate['signals'] += 1
        candidate['customer_requests'] += int(signal['kind'] == 'customer_request')
    targets, budget_left, food_spent = [], stock_cap, 0
    food_cap = max(0, stock_cap * cfg['restock']['max_food_cost_percent'] // 100
                   - sum(natural(u['cost'], 1) for u in data['units'] if u['kind'] == 'food'))
    if stage and not cfg['sales_first'].get('require_first_settlement', True):
        # The 50k cumulative cap already ring-fences a small food experiment.
        # Applying the legacy 10% food fraction AGAIN would exclude a single rice/egg unit.
        held_food = sum(natural(u['cost'], 1) for u in data['units'] if u['kind'] == 'food')
        food_cap = min(stock_cap, max(0, stage['max_total_spend_credits'] - held_food))
    if reactive_enabled and stage and stage['name']=='pilot' and any(s.get('reactive') and s.get('request_count',0)>=2
            and 0<=now-s.get('at',0)<=21600 and not held.get(s.get('sku'),0) and s.get('sku') not in purchased for s in signals):
        remaining_units=max(remaining_units,reactive_slots)
    for item in sorted(candidates.values(), key=lambda x: (-x['repeat_requests'], -bool(x['customer_requests']), -x['food_priority'], -x['signals'], x['unit_cost_credits'], x['sku'])):
        capacity = reactive_slots if reactive_enabled and stage and stage['name']=='pilot' and item['repeat_requests']>=2 else base_remaining
        if len(targets) >= min(capacity, stage['max_distinct_skus'] if stage else limits['max_skus']): continue
        cost = item['unit_cost_credits']
        if cost > budget_left:
            continue
        if item['kind'] == 'food' and food_spent + cost > food_cap:
            continue
        available=held.get(item['sku'],0) if batch.get('enabled') else 0
        targets.append(dict(item, available=available, confirmed_sales_last_hour=0, target=available+1, needed=1,
                            basis='pilot_observed_demand' if stage and stage['name'] == 'pilot'
                                  else 'initial_observed_demand'))
        budget_left -= cost
        if item['kind'] == 'food':
            food_spent += cost
    return {'targets': targets, 'remaining_units': remaining_units, 'sales_first': stage,
            'max_new_stock_cost_credits': stock_cap, 'max_supply_total_credits': total_cap,
            'qualification': ('One unit per transaction within current held-SKU or legacy batch limits. Estimates require a fresh profitable supply quote; no payment authority.'
                              if batch.get('enabled') else 'One unit per SKU. Estimates require a fresh profitable supply quote; no payment authority.')}
