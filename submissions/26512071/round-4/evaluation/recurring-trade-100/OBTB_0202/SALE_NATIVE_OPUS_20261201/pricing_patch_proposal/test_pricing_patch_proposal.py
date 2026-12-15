"""Pricing proposal tests: real price_reader.floor_price, real bound row, real SDK WORLD/FORMAT, real supply unit;
FakeModel stands in for the actor model (no network). Clock is a labelled FIXTURE clock; nothing is written live."""
import copy, hashlib, json, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import sale_native as sn  # noqa: E402  (SDK path)
import agent_kit  # noqa: E402
import pricing_patch_proposal as pp  # noqa: E402

ROOT, SKU, NOW = sn.ROOT, 'Ge7c7a1f6', 1_900_000_000.0
READER = sn.load_reader(ROOT)
BOUNDS = json.loads((ROOT / 'adaptive_price_bounds.json').read_text(encoding='utf-8'))


class FakeModel:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def complete(self, messages, max_tokens=4000, timeout=180):
        self.calls.append(messages)
        nonce = json.loads(messages[1]['content'].split('\n')[2])['server_nonce']
        return self.reply(nonce) if callable(self.reply) else self.reply


def inputs():
    u = json.loads((ROOT / 'demand_supply_records/demand_supply_intent_Ge7c7a1f6.json').read_text(encoding='utf-8'))['result']['units'][0]
    units = [dict(u), {'unit': 'u-other-1', 'sku': 'Gfb75cab6', 'grade': 'B'}, {'unit': 'u-other-2', 'sku': 'G0026722f', 'grade': 'A'}]
    texts = [{'source': 'fixture-post-1', 'text': 'need a hold-able item'}]
    for t in texts:
        t['sha256'] = hashlib.sha256(t['text'].encode()).hexdigest()
    return ({'observed_at': NOW - 10, 'units': units}, BOUNDS['skus'][SKU],
            {'observed_at': NOW - 10, 'items': [{'sku': SKU, 'list_price': 26500}]}, texts)


def run(reply, **over):
    inv, b, cat, texts = inputs()
    a = dict(inventory=inv, bound=b, catalog=cat, buyer_texts=texts); a.update(over)
    m = FakeModel(reply)
    return pp.propose(m, agent_kit, SKU, a['inventory'], a['bound'], a['catalog'], a['buyer_texts'],
                      BOUNDS['seller_fee'], READER['floor_price'], NOW), m


def ok(price):
    return lambda n: json.dumps({'move': 'reply', 'args': {'to': n, 'data': {'sku': SKU, 'price': price}}})


class Pricing(unittest.TestCase):
    def test_positive_schema_and_system(self):
        snap, m = run(ok(12000))
        self.assertEqual(m.calls[0][0]['content'], agent_kit.WORLD + '\n\n' + agent_kit.FORMAT)
        self.assertIn('need a hold-able item', m.calls[0][1]['content'])
        self.assertEqual((snap['schema'], snap['status']), ('adaptive-price-proposal-v1', 'proposed_not_active'))
        e = snap['prices'][SKU]
        self.assertEqual((e['price'], e['unit'], e['grade']), (12000, 'u-dd53f4c44960', 'C'))
        self.assertEqual(e['owned_floor'], READER['floor_price'](8927.41, BOUNDS['seller_fee']))
        print('PRICING_POSITIVE_FIXTURE', json.dumps(e))

    def test_rejections(self):
        inv, b, cat, texts = inputs()
        floor = READER['floor_price'](8927.41, BOUNDS['seller_fee'])
        bad_replies = {'bool': ok(True), 'float': ok(12000.0), 'str': ok('12000'), 'below_floor': ok(floor - 1),
                       'above_ceiling': ok(20001), 'malformed': lambda n: '{"args":', 'nan': lambda n: '{"args": NaN}',
                       'dup': lambda n: '{"args": {"to": "%s", "data": {"sku": "%s", "price": 1, "price": 12000}}}' % (n, SKU),
                       'wrong_nonce': lambda n: ok(12000)('0' * 32), 'wrong_sku': lambda n: json.dumps({'args': {'to': n, 'data': {'sku': 'X', 'price': 12000}}}),
                       'extra_field': lambda n: json.dumps({'args': {'to': n, 'data': {'sku': SKU, 'price': 12000, 'ttl': 9e9}}})}
        res = {}
        for k, r in bad_replies.items():
            with self.assertRaises(pp.Reject):
                run(r)
            res[k] = 'rejected'
        stale = dict(inv, observed_at=NOW - 10_000)
        two = dict(inv, units=inv['units'][:2])
        dupsku = dict(inv, units=[inv['units'][0], dict(inv['units'][0], unit='u-x'), inv['units'][2]])
        wrong_bound = dict(b, unit='u-held-unreleased')
        bad_text = [dict(texts[0], text='tampered')]
        for k, over in {'stale_inventory': {'inventory': stale}, 'not_real3': {'inventory': two},
                        'dup_sku_unit': {'inventory': dupsku}, 'wrong_bound_unit': {'bound': wrong_bound},
                        'stale_catalog': {'catalog': dict(cat, observed_at=NOW - 10_000)},
                        'no_buyer_texts': {'buyer_texts': []}, 'buyer_text_provenance': {'buyer_texts': bad_text}}.items():
            with self.assertRaises(pp.Reject):
                run(ok(12000), **over)
            res[k] = 'rejected'
        print('PRICING_REJECTIONS', json.dumps(res))

    def test_no_live_policy_write(self):
        before = sn.sha(ROOT / 'adaptive_price_proposal.json')
        run(ok(12000))
        self.assertEqual(sn.sha(ROOT / 'adaptive_price_proposal.json'), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
