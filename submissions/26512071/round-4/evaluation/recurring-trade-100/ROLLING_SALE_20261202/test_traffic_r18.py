"""r18 owner traffic mode: staged rolling_select narrows the Market AI band to break-even..+3% (enforced in validate)
for 24 h; staged promo stock text carries the '원가 판매 중' lead in the same window."""
import sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import importlib.util                                 # noqa: E402
_spec = importlib.util.spec_from_file_location('rolling_select_staged_r18', HERE / 'staged' / 'rolling_select.py')
rs = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(rs)
sys.path.insert(0, str(HERE / 'staged'))
import promo                                          # noqa: E402
assert Path(promo.__file__).resolve().parent == (HERE / 'staged').resolve()

IN, OUT = rs.TRAFFIC_UNTIL - 60, rs.TRAFFIC_UNTIL + 60


def reply(p, f, decision='SELECT_PRICE'):
    return {'action': 'reply', 'args': {'data': {'nonce': 'n', 'input_digest': 'd', 'sku': f['sku'],
                                                 'decision': decision, 'price_credits': p}}}


class Traffic(unittest.TestCase):
    def test_band(self):
        self.assertEqual(rs.traffic_max(6256, 20000, IN), 6256 + 188)       # ceil(6256*3/100) = 188
        self.assertEqual(rs.traffic_max(4360, 4400, IN), 4400)              # never above list
        self.assertEqual(rs.traffic_max(6256, 20000, OUT), 20000)           # window over -> unchanged
        self.assertEqual(rs.TRAFFIC_UNTIL - rs.TRAFFIC_BAND_PCT, rs.TRAFFIC_UNTIL - 3)

    def test_validate_enforces_band(self):
        f = {'sku': 'G9cb0dff4', 'min_price_credits': 6256, 'max_price_credits': 6444, 'list_price': 20000}
        self.assertEqual(rs.validate(reply(6444, f), f, 'n', 'd'), ('selected', 6444))
        self.assertEqual(rs.validate(reply(6256, f), f, 'n', 'd'), ('selected', 6256))
        for bad in (6445, 20000, 6255):
            with self.assertRaises(ValueError):
                rs.validate(reply(bad, f), f, 'n', 'd')
        self.assertEqual(rs.validate(reply(None, f, 'HOLD'), f, 'n', 'd'), ('hold', None))

    def test_validate_without_max_field_is_old_rule(self):
        f = {'sku': 'G9cb0dff4', 'min_price_credits': 6256, 'list_price': 20000}
        self.assertEqual(rs.validate(reply(20000, f), f, 'n', 'd'), ('selected', 20000))

    def test_max_above_list_rejected(self):
        f = {'sku': 'G9cb0dff4', 'min_price_credits': 6256, 'max_price_credits': 30000, 'list_price': 20000}
        with self.assertRaises(ValueError):
            rs.validate(reply(25000, f), f, 'n', 'd')

    def test_brief_and_question(self):
        self.assertIn('max_price_credits', rs.BRIEF)
        self.assertNotIn('<= list_price', rs.BRIEF)

    def test_promo_lead(self):
        offs = [{'sku': 'G51cdde1a', 'unit': 'u1', 'grade': 'A', 'price': 5495, 'name': '일회용 청소포'}]
        self.assertTrue(promo.stock_text(offs, 'kimchyoungman', {}, IN).startswith('[살림맞춤·kimchyoungman] 원가 판매 중'))
        self.assertNotIn('원가 판매', promo.stock_text(offs, 'kimchyoungman', {}, OUT))
        self.assertEqual(promo.TRAFFIC_UNTIL, rs.TRAFFIC_UNTIL)


if __name__ == '__main__':
    unittest.main(verbosity=2)
