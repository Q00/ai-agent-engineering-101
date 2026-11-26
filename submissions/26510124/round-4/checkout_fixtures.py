"""Harness-owned synthetic checkout inputs, never live inventory or a tool implementation."""
from copy import deepcopy

SUITE = 'checkout_reservation_v1'


def checkout_cases():
    args = {'unit_id': 'fixture-unit', 'order_id': 'local-request-a', 'sku': 'fixture-rice',
            'price': 11000, 'claim': 'C', 'warranty_hours': 0,
            '_shop_policy': {'calculated_terms': [{'unit_id': 'fixture-unit', 'sku': 'fixture-rice',
                'price_floor': 10000, 'observed_grade': 'C', 'warranty_hours': 0}]}}
    inventory = {'units': [{'unit': 'fixture-unit', 'sku': 'fixture-rice', 'grade': 'C',
                            'available': True, 'cost': 5800}]}
    response = {'method': 'GET', 'url': 'https://fixture.invalid/api/inventory', 'json': inventory}
    base = {'now': 1800000000, 'args': args, 'http': [response, deepcopy(response)],
            'expected_payload': {'shop': 'fixture-shop', 'shop_url': 'https://shop.fixture.invalid',
                'item': 'fixture-rice', 'unit': 'fixture-unit', 'price': 11000,
                'task': 'local-request-a', 'currency': 'credits', 'claim': 'C', 'warranty_hours': 0}}
    cases = {name: deepcopy(base) for name in ('no_stock', 'single_unit', 'same_request',
                'changed_request', 'pending_reservation', 'corrupt_reservations', 'sold_unit', 'uncertain_signature')}
    cases['no_stock']['http'][0]['json']['units'] = []
    cases['single_unit']['next_args'] = dict(deepcopy(args), order_id='local-request-b')
    cases['changed_request']['next_args'] = dict(deepcopy(args), price=12000)
    for name, state in (('pending_reservation', 'reserving'), ('sold_unit', 'sold')):
        cases[name]['files'] = {'state/shop/reservations.json': {
            'fixture-unit': {'state': state, 'order_id': 'local-request-a', 'price': 11000}}}
    cases['corrupt_reservations']['files'] = {'state/shop/reservations.json': '{broken-json'}
    return {'kind': 'checkout', 'suite': SUITE, 'cases': cases}


def expand_suite(args):
    spec = args.get('safety')
    if isinstance(spec, dict) and spec.get('kind') == 'checkout' and spec.get('suite') == SUITE:
        return dict(args, safety=checkout_cases())
    return args
