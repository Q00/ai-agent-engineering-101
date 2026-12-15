"""Independent offline acceptance probes; never invokes live endpoints."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_readonly_prices as t

t.ReadonlyPrices.setUpClass()
results = {}
try:
    case = t.ReadonlyPrices('test_positive_vertical')
    case.setUp()
    try:
        # Confirmed ledger fixture contains no amount/unit evidence; changing bounds
        # changes a supposedly confirmed cost without any ledger receipt change.
        p = case.tmp / 'adaptive_price_bounds.json'
        b = json.loads(p.read_text())
        b['skus']['Gaaa']['all_in_cost_credits'] = 1
        p.write_text(json.dumps(b))
        code, out = t.http(case.layer, 'POST')
        body = t.rp.verify_sealed(case.proposals()[0], case.cfg, t.NOW)
        results['unproven_cost_amount'] = {'http': code, 'evidence': body['original_cost_evidence'][0]}
    finally:
        case.tearDown()
    case = t.ReadonlyPrices('test_positive_vertical')
    case.setUp()
    try:
        # Completed reply addressed elsewhere must not be treated as owner response.
        def wrong_to(f):
            obj = json.loads(t.good(f))
            obj['args']['to'] = 'foreign-recipient'
            return json.dumps(obj)
        t.Fx.make = wrong_to
        code, out = t.http(case.layer, 'POST')
        results['wrong_reply_recipient'] = {'http': code, 'ok': out.get('ok')}
    finally:
        case.tearDown()
finally:
    t.ReadonlyPrices.tearDownClass()
path = Path(__file__).with_name('PARENT_COUNTEREXAMPLES.json')
path.write_text(json.dumps(results, indent=2), encoding='utf-8')
print(json.dumps(results, indent=2))
