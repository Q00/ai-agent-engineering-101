"""r52: permit_open accepts an offer of the just-replaced activation only during the swap grace. Offline."""
import importlib.util, sys, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
sys.path.insert(0, str(SALE))
spec = importlib.util.spec_from_file_location('sale_service_r52', HERE / 'staged' / 'sale_service.py')
ss = importlib.util.module_from_spec(spec); sys.modules['sale_service_r52'] = ss
ss.__file__ = str(SALE / 'sale_service.py'); spec.loader.exec_module(ss)


class P:
    def __init__(self, **kw):
        self.sku, self.unit, self.grade, self.shop_url, self.price = 'G18ec050a', 'u-old', 'B', 'https://s', 15322
        self.__dict__.update(kw)


OLD = {'sku': 'G18ec050a', 'unit': 'u-old', 'grade': 'B', 'shop_url': 'https://s', 'price': 15322, 'not_after': 5000}
NEW = {'sku': 'G0dc76743', 'unit': 'u-new', 'grade': 'C', 'shop_url': 'https://s', 'price': 10847, 'not_after': 5000}


class T(unittest.TestCase):
    def rt(self, now=1000.0, prev=True, until=1120.0, revoked=()):
        rt = ss.SaleRuntime.__new__(ss.SaleRuntime)
        rt.clock = lambda: now
        rt.is_open = lambda: True
        rt._held = lambda v: None
        rt._revoked = lambda aid: aid in revoked
        rt.activation = {'activation_id': 'B', 'offers': [NEW]}
        if prev:
            rt._prev_activation, rt._prev_until = {'activation_id': 'A', 'offers': [OLD]}, until
        ss.offers_of = lambda a: a.get('offers') or []
        return rt

    def test_current_offer_ok(self):
        self.assertTrue(self.rt().permit_open(P(sku='G0dc76743', unit='u-new', grade='C', price=10847)))

    def test_dropped_offer_ok_within_grace(self):
        self.assertTrue(self.rt().permit_open(P()))

    def test_dropped_offer_refused_after_grace(self):
        self.assertFalse(self.rt(now=1121.0).permit_open(P()))

    def test_refused_without_prev(self):
        self.assertFalse(self.rt(prev=False).permit_open(P()))

    def test_refused_if_prev_revoked(self):
        self.assertFalse(self.rt(revoked={'A'}).permit_open(P()))

    def test_prev_fields_still_bound(self):
        for kw in ({'price': 15000}, {'unit': 'u-x'}, {'shop_url': 'https://x'}, {'grade': 'A'}):
            self.assertFalse(self.rt().permit_open(P(**kw)), kw)

    def test_prev_offer_expired_refused(self):
        self.assertFalse(self.rt(now=5001.0, until=6000.0).permit_open(P()))

    def test_swap_records_prev(self):
        src = (HERE / 'staged' / 'sale_service.py').read_text(encoding='utf-8')
        self.assertIn('self._prev_activation, self._prev_until = a, self.clock() + SWAP_GRACE_S', src)
        self.assertEqual(ss.SWAP_GRACE_S, 120)


if __name__ == '__main__':
    unittest.main()
