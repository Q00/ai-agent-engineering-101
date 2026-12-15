"""r13 bulk lots: buyer side (staged owner_batch + native_transport through the real hold fixture of test_owner_hold)
and seller side (staged rolling_select / rolling / sale_service lot helpers). Run from a testbed dir that holds the
staged buyer files (R13_TB_STAGED) - see run below."""
import json, sys, unittest
from pathlib import Path

sys.path.insert(0, '.')
import test_owner_hold as T                                  # noqa: E402  (real fixture: DB, signer, fake RPC)
from test_owner_hold import ob, NOW, sign_cert               # noqa: E402

RS = Path(__file__).resolve().parent if (Path(__file__).resolve().parent / 'staged').is_dir() else \
    Path(__file__).resolve().parent.parent / 'ROLLING_SALE_20261202'


class LotMarket(T.Market):
    """Fake market that honours qty: n units per quote, total = 1000 * n, pay wei = total credits."""

    def __init__(self, *a, short=False, drop_member=False, bad_cert_member=None, **kw):
        super().__init__(*a, **kw)
        self.short, self.drop_member, self.bad_cert_member, self.qtys = short, drop_member, bad_cert_member, []

    def post(self, url, json, **kw):
        assert url.endswith('/api/supply')
        if 'sku' in json:
            n = json['qty']
            self.qtys.append(n)
            i = len([e for e in self.events if e[0] == 'quote']) + 1
            us = []
            for j in range(n - (1 if self.short and n > 1 else 0)):
                name = f'u-{i}x{j}'
                cert = sign_cert(self.key, name, self.kind, self.exp)
                if self.bad_cert_member == j:
                    cert = sign_cert(self.key, 'u-other', self.kind, self.exp)
                us.append(dict(sku=json['sku'], unit=name, kind=self.kind, grade=self.grade, expires_at=self.exp,
                               cert=cert, cost=1000))
            self.issued[f'q{i}'] = us
            self.events.append(('quote', f'q{i}'))
            return self.R(402, {'quote': f'q{i}', 'total': 1000 * n, 'goods': 1000 * n, 'storage': 0, 'units': us,
                                'expires_at': self.t + 90,
                                'pay': {'to': '0x' + '44' * 20, 'wei': str(1000 * n * 10**15), 'data': '0xab'}})
        q = json['quote']
        self.events.append(('confirm', q))
        us = [dict(x) for x in self.issued[q]]
        self.units.extend(us[:-1] if self.drop_member else us)
        return self.R(200, {'ok': True})


class BulkBuy(T.Hold):
    def go(self, qty, **mkw):
        m = LotMarket(NOW, self.mkey, **mkw)
        return self.run_(self.decide(proposed_purchase_qty=qty, resale_credits=5000), market=m,
                         mode='hold_pending_registration'), m

    def test_lot_plan(self):
        self.assertEqual(ob.lot_plan(12, True), [5, 5, 2])
        self.assertEqual(ob.lot_plan(5, True), [5])
        self.assertEqual(ob.lot_plan(3, False), [1, 1, 1])

    def test_two_units_one_payment(self):
        (r, _), m = self.go(2)
        self.assertEqual(m.qtys, [2])
        self.assertEqual(len(self.broadcasts), 1)
        self.assertEqual(self.count('batch_hold_receipts'), 1)
        facts = json.loads(self.con.execute('select facts from batch_hold_receipts').fetchone()[0])
        self.assertEqual(facts['lot'], {'n': 2, 'units': ['u-1x0', 'u-1x1']})
        self.assertEqual(facts['unit'], 'u-1x0')
        st = ob.ledger_status(self.con)
        self.assertEqual((st['unresolved'], st['committed_wei']), (0, 2000 * 10**15 + 10**15))

    def test_seven_units_two_payments(self):
        (r, _), m = self.go(7)
        self.assertEqual(m.qtys, [5, 2])
        self.assertEqual(len(self.broadcasts), 2)
        self.assertEqual([x['unit_index'] for x in r], [1, 2])

    def test_short_quote_zero_money(self):
        with self.assertRaises(ob.Halt) as cm:
            self.go(3, short=True)
        self.assertIn('fee_mismatch', str(cm.exception))
        self.assertEqual((self.count('batch_units'), len(self.broadcasts)), (0, 0))

    def test_bad_cert_of_second_member_zero_money(self):
        with self.assertRaises(ob.Halt) as cm:
            self.go(3, bad_cert_member=1)
        self.assertIn('hold_quote_certificate', str(cm.exception))
        self.assertEqual((self.count('batch_units'), len(self.broadcasts)), (0, 0))

    def test_member_missing_after_confirm_is_unknown(self):
        with self.assertRaises(ob.Halt) as cm:
            self.go(3, drop_member=True)
        self.assertIn('confirm_UNKNOWN', str(cm.exception))
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)
        self.assertEqual(self.count('batch_hold_receipts'), 0)


def load(name, path):
    import importlib.util
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    sys.modules[name] = m
    s.loader.exec_module(m)
    return m


class SellerLot(unittest.TestCase):
    def test_lot_units_and_share_all_three(self):
        mods = []
        for n in ('rolling_select', 'rolling', 'sale_service'):
            src = (RS / 'staged' / (n + '.py')).read_text(encoding='utf-8')
            i = src.index('def lot_units(facts):')
            j = src.index('def gas_share(gas, n):')
            k = src.index('\n\n\n', j)
            g = {}
            exec(src[i:k], g)
            mods.append(g)
        good = {'unit': 'a', 'lot': {'n': 3, 'units': ['a', 'b', 'c']}}
        for g in mods:
            self.assertEqual(g['lot_units'](good), ['a', 'b', 'c'])
            self.assertEqual(g['lot_units']({'unit': 'a'}), ['a'])
            for bad in ({'unit': 'a', 'lot': {'n': 2, 'units': ['a', 'b', 'c']}},
                        {'unit': 'x', 'lot': {'n': 2, 'units': ['a', 'b']}},
                        {'unit': 'a', 'lot': {'n': 2, 'units': ['a', 'a']}}, {'unit': 'a', 'lot': 'z'}):
                self.assertEqual(g['lot_units'](bad), [], bad)
            self.assertEqual(g['gas_share'](852, 1), 852)
            self.assertEqual(g['gas_share'](852, 5), 171)            # 5 x 171 = 855 >= 852 (never under)
        self.assertEqual({src for src in [(RS / 'staged' / (n + '.py')).read_text(encoding='utf-8').count('gas_share(')
                                          for n in ('rolling_select', 'rolling', 'sale_service')]}, {2})


if __name__ == '__main__':
    unittest.main(verbosity=2)
