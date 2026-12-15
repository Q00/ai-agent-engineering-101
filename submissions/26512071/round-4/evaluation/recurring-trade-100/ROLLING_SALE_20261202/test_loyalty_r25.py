"""r25 (owner chat "3% for past buyers"): staged sale_native.loyalty_price_for / gate binding, staged sale_service
past_buyer() and chat facts. The forge v13 tool part is rehearsed by forge_r25_loyalty.py (FORGE_R25_REHEARSAL.json)."""
import json, sys, tempfile, time, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_converse_r15 as C                        # noqa: E402  (installs staged sale_native / sale_service)
ss = C.ss
sn = ss.sn
fee = lambda p: sn.maroo.fees(p)['shop']             # noqa: E731


def past_file(buyers, age=0):
    p = Path(tempfile.mkdtemp()) / 'past_buyers.json'
    p.write_text(json.dumps({'buyers': buyers, 'updated_at': time.time() - age}), encoding='utf-8')
    return p


class Rule(unittest.TestCase):
    def test_three_percent_above_floor(self):
        self.assertEqual(sn.loyalty_price_for(20000, 18000), 19400)
        self.assertEqual(sn.loyalty_price_for(9900, 6000), 9603)
        d = sn.loyalty_price_for(9900, 6000)
        self.assertGreater(d - fee(d), 6000)

    def test_never_below_floor(self):
        for price, floor in ((22966, 22526), (16625, 16248), (3435, 3190), (11577, 11251)):   # today's card: all at min
            self.assertIsNone(sn.loyalty_price_for(price, floor))
        self.assertIsNone(sn.loyalty_price_for(10, 0) if False else sn.loyalty_price_for(1, 0))
        self.assertIsNone(sn.loyalty_price_for(20000, None))
        self.assertIsNone(sn.loyalty_price_for('20000', 1))

    def test_gate_binding_in_source(self):
        s = Path(sn.__file__).read_text(encoding='utf-8') if Path(sn.__file__).name != 'sale_native.py' else \
            (HERE / 'staged' / 'sale_native.py').read_text(encoding='utf-8')
        self.assertIn("set(args['data']) <= {'sku', 'qty', 'loyalty_price'}", s)
        self.assertIn("if lp != (loyalty_price_for(issued, held['floor']) if loyalty else None):", s)
        self.assertIn("raise Refuse('loyalty_not_supported_for_offer')", s)
        self.assertIn("g = gate(root, inv, released, args, shop, now, clearance=clearance, held=held, loyalty=loyalty)", s)
        self.assertNotIn("'warranty_hours': 0, 'private': True}", s)          # r24 kept


class PastBuyer(unittest.TestCase):
    def test_lookup(self):
        p = past_file({'이영민-ac3a': 2})
        self.assertTrue(ss.past_buyer('이영민-ac3a', p))
        self.assertFalse(ss.past_buyer('남-0000', p))
        self.assertFalse(ss.past_buyer(None, p))
        self.assertFalse(ss.past_buyer('이영민-ac3a', past_file({'이영민-ac3a': 2}, age=3 * 3600)))   # stale file
        self.assertFalse(ss.past_buyer('이영민-ac3a', Path(tempfile.mkdtemp()) / 'missing.json'))


class Facts(unittest.TestCase):
    def run_conv(self, loyal):
        offs = [dict(C.OFFS[0], price=9900, price_source={'floor_credits': 6000}),
                dict(C.OFFS[1], price_source={'floor_credits': 14500})]
        s, m = C.fake()
        s.available_offers = lambda: offs
        orig = ss.past_buyer
        ss.past_buyer = lambda name, *a, **k: loyal and name == '이영민-ac3a'
        try:
            ss.SaleRuntime._converse(s, {'text': '또 왔어요', 'task_id': 't', 'claimed_from': '이영민-ac3a'})
        finally:
            ss.past_buyer = orig
        return C.facts_of(m)['offers']

    def test_past_buyer_sees_price(self):
        kim, kle = self.run_conv(True)
        self.assertEqual(kim['past_buyer_price_credits'], 9603)
        self.assertIn('단골 3% 할인가 9603크레딧', kim['past_buyer_note'])
        self.assertNotIn('past_buyer_price_credits', kle)                 # 14856 vs floor 14500: 3% would cross it
        self.assertIn('원가 수준', kle['past_buyer_note'])
        self.assertEqual(kim['price_credits'], 9900)                       # list price unchanged

    def test_others_see_nothing(self):
        for o in self.run_conv(False):
            self.assertNotIn('past_buyer_note', o)


if __name__ == '__main__':
    unittest.main(verbosity=2)
