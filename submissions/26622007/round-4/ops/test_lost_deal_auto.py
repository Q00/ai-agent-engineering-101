"""ops/lost_deal_auto.py: unpaid checkouts become one lost-deal row per order (main 12/01 #2)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lost_deal_auto as L  # noqa: E402

NOW = 1_800_000_000


def issued(order, buyer, sku, ts, digest, price=5000, holder=None):
    return {'event': 'issued', 'ts': ts, 'order': order, 'unit': 'u-' + digest, 'sku': sku, 'price': price,
            'grade': 'B', 'warranty_hours': 0, 'digest_hex': digest, 'holder': holder or order, 'buyer': buyer}


class Auto(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / 'logs').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, rows):
        with open(self.d / 'logs' / name, 'w', encoding='utf-8') as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + '\n')
            f.write('not json\n')

    def lost(self):
        p = self.d / 'logs' / 'lost_deals.jsonl'
        return [json.loads(l) for l in p.read_text(encoding='utf-8').splitlines() if l.startswith('{')] if p.exists() else []

    def test_rows_and_dedup(self):
        H = 3600
        self.write('checkouts.jsonl', [
            issued('o1', '갑-0001', 'S1', NOW - 2 * H, 'a1'),                 # unpaid: lost
            issued('o1', '갑-0001', 'S1', NOW - 2 * H + 60, 'a1b'),           # same order reissued: one row
            issued('o2', '을-0002', 'S2', NOW - 2 * H, 'b1'),                 # paid: not lost
            issued('o3', '병-0003', 'S3', NOW - 3 * H, 'c1'),                 # reissued later in another order and paid
            issued('o4', '병-0003', 'S3', NOW - 2 * H, 'c2'),
            issued('o5', '정-0004', 'S4', NOW - 30 * 60, 'd1'),               # too new
            issued('o6', '무-0005', 'S5', NOW - 30 * H, 'e1'),                # too old: no backfill
            issued('o7', '을-0002', 'S9', NOW - 2 * H, 'f1'),                 # paid another item: this one still lost
            {'event': 'delivery_bound', 'order': 'o1', 'ts': NOW - H},
        ])
        self.write('sales.jsonl', [{'ts': NOW - H, 'checkout_digest_hex': 'b1', 'checkout_order': 'o2'},
                                   {'ts': NOW - H, 'checkout_digest_hex': 'c2', 'checkout_order': 'o4'}])
        self.write('messages.jsonl', [{'dir': 'in', 'task': 'o1', 'text': '처음 말'},
                                      {'dir': 'out', 'task': 'o1', 'text': '가게 답'},
                                      {'dir': 'in', 'task': 'o1', 'text': '조금 생각해 볼게요'}])
        self.assertEqual(L.record(self.d, NOW), 2)
        rows = self.lost()
        self.assertEqual(sorted(r['order'] for r in rows), ['o1', 'o7'])
        r = [r for r in rows if r['order'] == 'o1'][0]
        self.assertEqual((r['customer'], r['sku'], r['offered_price'], r['last_message'], r['by']),
                         ('갑-0001', 'S1', 5000, '조금 생각해 볼게요', 'lost_deal_auto'))
        for w in ('재고없음', '재고 없음', '품절'):
            self.assertNotIn(w, r['reason'])
        self.assertEqual(L.record(self.d, NOW + 120), 0)                       # the next cron run writes nothing again
        self.assertEqual(len(self.lost()), 2)

    def test_reissue_in_the_same_conversation_and_no_buyer(self):     # review r1 I: live shape
        H = 3600
        t = 'd9a1159d-0000-4000-8000-a64b0b3dcff3'
        self.write('checkouts.jsonl', [
            issued(t, None, 'S1', NOW - 2 * H, 'a1'),                         # buyer None, unpaid
            issued(t + '-2', None, 'S1', NOW - 2 * H + 93, 'a2'),             # its reissue was paid
            issued('u1', None, 'S2', NOW - 2 * H, 'b1'),
            issued('u1-2', None, 'S2', NOW - 2 * H + 60, 'b2'),              # both unpaid: one row
            issued('v1', None, 'S3', NOW - 2 * H, 'c1'),                     # the same unit sold elsewhere
            issued('w1', '갑-0001', 'S4', NOW - 2 * H, 'e1'),                # the customer's no is already a row
        ])
        self.write('sales.jsonl', [{'ts': NOW - H, 'checkout_digest_hex': 'a2', 'checkout_order': t + '-2', 'sku': 'S1'},
                                   {'ts': NOW - H, 'checkout_digest_hex': 'zz', 'checkout_order': 'x', 'sku': 'S3',
                                    'unit': 'u-c1'}])
        self.write('lost_deals.jsonl', [{'ts': NOW - 2 * H + 30, 'customer': '갑-0001', 'sku': 'S4',
                                         'reason': '손님 거절: 가격', 'by': 'restock_shoutout'}])
        self.assertEqual(L.record(self.d, NOW), 1)
        rows = [r for r in self.lost() if r.get('by') == L.BY]
        self.assertEqual([(r['order'], r['customer']) for r in rows], [('u1-2', '(익명)')])
        self.assertEqual(L.record(self.d, NOW + 120), 0)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools', 'food_candidates'))
        import importlib.util
        spec = importlib.util.spec_from_file_location('fc', os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                                          'tools_src', 'food_candidates', 'logic.py'))
        fc = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fc)
        for r in self.lost():                                              # never a reason to buy
            self.assertFalse(fc.out_of_stock(r), r)

    def test_no_files(self):
        self.assertEqual(L.record(self.d, NOW), 0)
        self.assertFalse((self.d / 'logs' / 'lost_deals.jsonl').exists())

    def test_watch_calls_it_and_survives_its_failure(self):
        import checkout_watch
        self.write('checkouts.jsonl', [issued('o1', '갑-0001', 'S1', int(time.time()) - 7200, 'a1')])   # main() reads the clock
        saved = L.record
        try:
            L.record = lambda d: (_ for _ in ()).throw(RuntimeError('x'))
            self.assertEqual(checkout_watch.main(['--dir', str(self.d)]), 0)
        finally:
            L.record = saved
        self.assertEqual(checkout_watch.main(['--dir', str(self.d)]), 0)
        self.assertEqual([r['order'] for r in self.lost()], ['o1'])


if __name__ == '__main__':
    unittest.main()
