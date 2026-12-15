"""RED repro of the CURRENT seam (no new code imported): a market-model stub picks a legitimate G02 price below the
current automatic ask and above the fee-inclusive no-loss floor. Today neither the desk offer contract nor the
actual v12 issuer can carry that exact price. Every assertion states the DESIRED behaviour, so this file is expected
to FAIL against unchanged code. Temp cwd, fixture market HTTP, fixture eth_account key; no live effects."""
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [os.path.join(ROOT, 'evaluation', 'market-pricing-claude'), ROOT]
import test_price_checkout as PC      # noqa: E402
import customer_desk                  # noqa: E402
import price_reader                   # noqa: E402


def g02_floor(root):
    b = json.load(open(os.path.join(root, price_reader.BOUNDS), encoding='utf-8'))
    s = b['skus']['G02f9f99c']
    return price_reader.floor_price(max(s['all_in_cost_credits'], s.get('cost_upper_bound_credits', 0)), b['seller_fee'])


class Model:
    def __init__(self, out):
        self.out, self.seen = out, []

    def complete(self, messages, **kw):
        self.seen.append(messages)
        return json.dumps(self.out, ensure_ascii=False)


class Red(PC.Checkout):
    def setUp(self):
        super().setUp()
        self.good()
        self.activate()                                   # active automatic ask 7300 for the C unit
        self.ask = price_reader.price_for('.', 'G02f9f99c', grades={PC.UNIT: 'C'})
        self.floor = g02_floor('.')
        self.pick = (self.floor + self.ask) // 2          # explicit model-chosen fixture price strictly inside
        assert self.floor < self.pick < self.ask, (self.floor, self.pick, self.ask)

    def offers(self):
        o = {'unit': PC.UNIT, 'sku': 'G02f9f99c', 'name': 'kimchi', 'price': self.ask, 'currency': 'credits',
             'grade': 'C', 'kind': 'food', 'expires_at': None, 'remaining_hours': 10.0, 'checkout_available': True,
             'note': None}
        return [o]

    def test_desk_offer_contract_carries_model_counteroffer(self):
        m = Model({'action': 'reply', 'args': {'text': '조금 낮춰 드릴게요.', 'offer': PC.UNIT, 'checkout': None,
                                               'discount_price': self.pick}})
        desk = customer_desk.Desk(m, self.offers, lambda o, a: None, log=lambda *_: None)
        out = desk.handle({'task_id': 'red-1', 'text': 'C등급에 기한도 짧은데 깎아주세요'})
        self.assertIn('concession', json.dumps(m.seen[0], ensure_ascii=False))   # model never sees a range today
        self.assertEqual(out['data']['offer']['price'], self.pick)               # today: ask, the pick is dropped

    def test_actual_v12_issuer_signs_agreed_discount(self):
        out, signed = self.buy('red-2', price=self.pick, claim='C', grade='C')
        self.assertEqual(out.get('state'), 'completed', out)                     # today: price_mismatch
        self.assertEqual(signed[0]['price'], self.pick)


if __name__ == '__main__':
    unittest.main()
