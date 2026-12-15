"""r11 (owner chat "실제 가스비로"): the three staged consumers agree on the actual receipt gas and fall back safely."""
import json, sys, tempfile, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_rolling_start as TR                     # noqa: E402  (installs the staged modules first)
ss, rl, rs = TR.ss, TR.rl, TR.rs

H = '0xABCDEF'
VALUE, TOTAL = 4158 * 10 ** 15, 4158 * 10 ** 15 + 113490 * 9 * 10 ** 12      # reservation 1021.41 -> 1022 credits
USED, PRICE = 94575, 9 * 10 ** 12                                               # actual 851.175 -> 852 credits


def root_with(rec):
    d = Path(tempfile.mkdtemp())
    if rec is not None:
        p = d / ss.GAS_RECEIPTS; p.parent.mkdir(parents=True)
        p.write_text(json.dumps({H.lower(): rec}), encoding='utf-8')
    return d


GOOD = {'status': 1, 'gas_used': USED, 'effective_gas_price': PRICE, 'fee_wei': USED * PRICE}


class ActualGas(unittest.TestCase):
    def all3(self, root):
        return {m.__name__: m.actual_gas_credits(root, H, VALUE, TOTAL) for m in (ss, rl, rs)}

    def test_verified_receipt_used_by_all(self):
        self.assertEqual(set(self.all3(root_with(GOOD)).values()), {852})

    def test_fallbacks_to_reservation(self):
        for rec in (None, dict(GOOD, status=0), dict(GOOD, fee_wei=USED * PRICE + 1), dict(GOOD, fee_wei=0, gas_used=0),
                    dict(GOOD, gas_used=200000, fee_wei=200000 * PRICE), dict(GOOD, fee_wei=str(USED * PRICE)), {'x': 1}):
            self.assertEqual(set(self.all3(root_with(rec)).values()), {1022}, rec)

    def test_hash_case_insensitive(self):
        r = root_with(GOOD)
        self.assertEqual(ss.actual_gas_credits(r, H.upper(), VALUE, TOTAL), 852)

    def test_stock_fallback(self):
        self.assertEqual(rs.GAS_FALLBACK, 852)


if __name__ == '__main__':
    unittest.main(verbosity=2)
