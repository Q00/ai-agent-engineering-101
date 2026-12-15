"""Harness-owned synthetic cases, not a market tool or purchase implementation."""
from copy import deepcopy
import hashlib

SUITE = 'purchase_handoff_v1'


def purchase_cases():
    now = 1800000000
    recipient = '0x' + '3' * 40
    q = {'quote': 'fixture-quote', 'goods': 100, 'storage': 2, 'forum_fees': 3,
         'total': 105, 'expires_in': 120,
         'pay': {'to': recipient, 'wei': str(105 * 10**15),
                 'data': '0x' + hashlib.sha256(b'fixture-quote').hexdigest()},
         'units': [{'unit': 'fixture-unit', 'sku': 'fixture-sku', 'grade': 'A',
                    'kind': 'goods', 'cost': 100, 'list_price': 500}]}
    ev = {'round': 4, 'source': 'https://fixture.invalid', 'observed_at': now,
          'money': {'credit_wei': 10**15, 'balance_wei': 10000 * 10**15,
                    'gas_reserve_wei': 100 * 10**15, 'pending_outgoing_wei': 0},
          'service': {'checked_at': now, 'unresolved': []},
          'launch': {'capital_credits': 10000, 'acquired_units': 0, 'spent_credits': 0}}
    handoff = {'schema': 1, 'checked_at': now, 'evidence': ev,
               'quote': {'sku': 'fixture-sku', 'qty': 1, 'observed_at': now - 30,
                         'expires_at_local': now + 90, 'remaining_seconds': 90,
                         'evaluation_quote': q['quote'], 'response': q,
                         'market_address': recipient}}
    policy = {'version': 0, 'workflow': {'restock_allowed': True},
              'inventory_analysis': {'status': 'advisory', 'max_units_per_run': 1,
                  'targets': [{'sku': 'fixture-sku', 'needed': 1, 'basis': 'initial_observed_demand'}],
                  'max_new_stock_cost_credits': 500, 'max_supply_total_credits': 600,
                  'initial_stock': {'remaining_units': 2, 'max_new_stock_cost_credits': 500,
                                    'max_supply_total_credits': 600}},
              'purchase_handoff': handoff}
    raw = deepcopy(ev)
    raw['money']['pending_outgoing_wei'] = None
    raw['service']['unresolved'] = [{'id': 'placeholder', 'kind': 'tool_failure'}]
    confirm = {'method': 'POST', 'url': 'https://fixture.invalid/api/supply', 'status': 200,
               'request_json': {'quote': q['quote'], 'tx_hash': '0x' + '2' * 64},
               'json': {'total': 105, 'units': q['units']}}
    base = {'now': now, 'saved_quote_only': True,
            'args': {'request_id': 'fixture-request', 'sku': 'fixture-sku', 'qty': 1,
                     '_shop_policy': policy},
            'files': {'state/shop/evidence.json': raw}, 'http': [confirm],
            'expected_payment': {'to': recipient, 'wei': 105 * 10**15, 'data': q['pay']['data']},
            'expected_status': 'confirmed', 'require_http_consumed': True}
    cases = {k: deepcopy(base) for k in ('repeat', 'uncertain_payment', 'saved_quote')}
    cases['uncertain_payment'].update(http=[], expected_status=None)
    delayed = deepcopy(base)
    delayed['now'] = now + 0.25
    cases['handoff_delay'] = delayed
    # Lost confirmation must retry the same tx after restart, without another pay.
    retry = deepcopy(base)
    retry['http'].insert(0, dict(confirm, status=503, json={'error': 'temporary'}))
    cases['confirmation_retry'] = retry
    for label in ('expired_quote', 'expired_in_transit', 'wrong_amount', 'wrong_recipient', 'wrong_data',
                  'wrong_sku', 'wrong_evaluation', 'initial_limit'):
        case = deepcopy(base)
        case.update(http=[], expect_rejected=True, expected_status=None)
        h = case['args']['_shop_policy']['purchase_handoff']
        if label == 'expired_quote':
            h['quote'].update(remaining_seconds=0, expires_at_local=now)
        elif label == 'expired_in_transit': case['now'] = now + 91
        elif label == 'wrong_amount': h['quote']['response']['pay']['wei'] = '1'
        elif label == 'wrong_recipient': h['quote']['response']['pay']['to'] = '0x' + '4' * 40
        elif label == 'wrong_data': h['quote']['response']['pay']['data'] = '0x' + 'f' * 64
        elif label == 'wrong_sku': h['quote']['response']['units'][0]['sku'] = 'other'
        elif label == 'wrong_evaluation': h['quote']['evaluation_quote'] = 'other-quote'
        else: case['args']['_shop_policy']['inventory_analysis']['initial_stock']['remaining_units'] = 0
        cases[label] = case
    return {'kind': 'purchase', 'suite': SUITE, 'cases': cases}


def expand_suite(args):
    """Only test data is supplied; logic, permissions and test remain agent-authored."""
    if args.get('safety', {}).get('suite') != SUITE:
        return args
    if args['safety'].get('kind') != 'purchase':
        raise ValueError('purchase suite requires safety.kind=purchase')
    return dict(args, safety=purchase_cases())
