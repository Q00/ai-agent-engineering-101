def run(args, kit):
    def get(record, key):
        if type(record) is dict and key in record:
            return record[key]
        return None

    def positive(value):
        return type(value) is int and value > 0

    def nonblank(value):
        return type(value) is str and any(char not in ' \t\r\n\v\f' for char in value)

    alert = get(args, 'alert')
    current = get(args, 'current')
    alert_id = get(alert, 'id')
    if not nonblank(alert_id):
        alert_id = None

    def result(reason, proposal=None):
        return {'reason': reason, 'proposal': proposal, 'alert_id': alert_id}

    identity = ('sku', 'grade', 'unit')
    for key in identity:
        past, present = get(alert, key), get(current, key)
        if not nonblank(past) or not nonblank(present) or past != present:
            return result('identity_missing_or_mismatched')
    if current['grade'] not in ('A', 'B'):
        return result('unsupported_grade')
    if get(alert, 'source') != 'authenticated_inventory' or get(current, 'source') != 'authenticated_inventory':
        return result('inventory_not_authenticated')
    now = get(args, 'now')
    last = get(alert, 'last_at')
    seen = get(current, 'seen_at')
    since = get(alert, 'since')
    if not all(positive(value) for value in (now, last, seen, since)):
        return result('invalid_timestamps')
    if not (0 <= now - last <= 360 and 0 <= now - seen <= 360) or seen < last:
        return result('stale_or_out_of_order_evidence')
    if last - since < 1800:
        return result('insufficient_observation_window')
    if alert_id is None or 'final' not in alert or 'final' not in current:
        return result('incomplete_inventory_evidence')
    if alert['final'] is not None or current['final'] is not None or get(current, 'stock') is not True:
        return result('unpriced_stock_not_confirmed')
    if get(current, 'held') is not False or get(current, 'p1_pending') is not False:
        return result('hold_or_pending_status_not_cleared')

    floor = get(current, 'floor')
    cap = get(current, 'cap')
    cost = get(current, 'cost')
    owner_cap = get(current, 'owner_cap')
    old_floor, old_cap = get(alert, 'floor'), get(alert, 'cap')
    if not all(positive(value) for value in (floor, cap, cost, owner_cap, old_floor, old_cap)):
        return result('incomplete_economic_evidence')
    if get(alert, 'reason') != 'floor_above_ceiling' or old_floor <= old_cap:
        return result('alert_cause_unconfirmed')
    if floor <= cost:
        return result('economic_floor_not_above_cost')
    if floor <= cap:
        return result('floor_not_above_current_cap')

    reason = 'floor_above_ceiling'
    if owner_cap != cap:
        reason += ' | effective_cap_differs_from_owner_cap'
    bound = get(current, 'higher_grade_bound')
    exact = get(current, 'exact_price')
    if 'higher_grade_bound' not in current:
        reason += ' | higher_grade_bound_unknown'
    elif bound is not None and (not positive(bound) or bound < floor):
        reason += ' | higher_grade_bound_invalid_or_below_floor'
    if 'exact_price' not in current:
        reason += ' | exact_price_unknown'
    elif exact is not None and (not positive(exact) or exact != floor):
        reason += ' | exact_price_invalid_or_differs_from_floor'
    if reason != 'floor_above_ceiling':
        return result(reason)

    settlements = get(args, 'settlements')
    if type(settlements) is not list:
        return result('public_settlement_evidence_missing')
    for row in settlements:
        if type(row) is not dict or ('public' in row and row['public'] is not True):
            continue
        if get(row, 'sku') != current['sku'] or get(row, 'grade') != current['grade']:
            continue
        at, price = get(row, 'at'), get(row, 'price')
        if positive(at) and 0 < now - at < 86400 and positive(price) and price >= floor:
            break
    else:
        return result('no_qualifying_public_settlement')

    proof = get(args, 'what_if')
    for key in identity:
        if get(proof, key) != current[key]:
            return result('what_if_identity_unconfirmed')
    proof_cap, proof_price = get(proof, 'cap'), get(proof, 'price')
    if get(proof, 'eligible') is not True or not positive(proof_cap) or not positive(proof_price) or proof_cap != floor or proof_price != floor:
        return result('what_if_price_or_eligibility_unconfirmed')
    return result('floor_above_ceiling_verified', floor)
