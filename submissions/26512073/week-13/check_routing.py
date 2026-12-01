"""Check the lecturer's routing gate. This is not a completed trade or contract."""
import copy
import json
from pathlib import Path

from course_support.mock_payment import route_payment

ROOT = Path(__file__).resolve().parent


def main():
    scenario = json.loads((ROOT / 'scenario.json').read_text(encoding='utf-8'))
    mandate = json.loads((ROOT / 'mandate.json').read_text(encoding='utf-8'))
    # Minimal routing fixture only: no negotiated, authenticated contract yet.
    fixture = {'body': {'offer': {'total': scenario['total']},
                        'parties': {'seller': scenario['seller']}}}
    over_limit = copy.deepcopy(fixture)
    over_limit['body']['offer']['total'] = mandate['auto_limit'] + 1
    untrusted = copy.deepcopy(fixture)
    untrusted['body']['parties']['seller'] = 'Untrusted demo shop'
    blocked = dict(mandate, blocked=[scenario['seller']])
    results = {
        'trusted_below_limit': route_payment(fixture, mandate),
        'trusted_above_limit': route_payment(over_limit, mandate),
        'untrusted_seller': route_payment(untrusted, mandate),
        'blocked_seller': route_payment(fixture, blocked),
    }
    assert results == {'trusted_below_limit': 'auto',
                       'trusted_above_limit': 'confirm',
                       'untrusted_seller': 'confirm',
                       'blocked_seller': 'reject'}, results
    print(json.dumps({'stage': 'routing_only', 'scenario': scenario, 'mandate': mandate,
                      'results': results, 'checks': 'passed',
                      'settlement_executed': False, 'refund_executed': False}, indent=2))


if __name__ == '__main__':
    main()
