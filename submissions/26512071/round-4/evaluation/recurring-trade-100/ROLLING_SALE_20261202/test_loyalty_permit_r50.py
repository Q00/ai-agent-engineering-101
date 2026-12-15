"""r50: permit_open accepts the offer price or exactly the r25 loyalty price; nothing else. Offline, no network."""
import importlib.util, sys, types, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'OWNER_BATCH_1575881874717548565' / 'SALE_NATIVE_OPUS_20261201'
sys.path.insert(0, str(SALE))
spec = importlib.util.spec_from_file_location('sale_service_r50', HERE / 'staged' / 'sale_service.py')
ss = importlib.util.module_from_spec(spec); sys.modules['sale_service_r50'] = ss
ss.__file__ = str(SALE / 'sale_service.py'); spec.loader.exec_module(ss)
sn = ss.sn


class P:   # permit stand-in with the attributes permit_open reads
    def __init__(self, price, **kw):
        self.sku, self.unit, self.grade, self.shop_url, self.price = 'G767d2314', 'u-1', 'C', 'https://s', price
        self.__dict__.update(kw)


class T(unittest.TestCase):
    def rt(self, floor=4313, held=True):
        rt = ss.SaleRuntime.__new__(ss.SaleRuntime)
        rt.clock = lambda: 1000.0
        rt.is_open = lambda: True
        offer = {'sku': 'G767d2314', 'unit': 'u-1', 'grade': 'C', 'shop_url': 'https://s', 'price': 5178, 'not_after': 2000}
        ss.offers_of = lambda a: [offer]
        rt.activation = {}
        rt._held = (lambda v: {'price': v['price'], 'floor': floor}) if held else (lambda v: None)
        return rt

    def test_offer_price_ok(self):
        self.assertTrue(self.rt().permit_open(P(5178)))

    def test_loyalty_price_ok(self):
        lp = sn.loyalty_price_for(5178, 4313)
        self.assertEqual(lp, 5023)
        self.assertTrue(self.rt().permit_open(P(5023)))

    def test_other_prices_refused(self):
        for p in (5022, 5024, 5100, 5179, 1):
            self.assertFalse(self.rt().permit_open(P(p)), p)

    def test_loyalty_refused_when_below_floor(self):
        self.assertIsNone(sn.loyalty_price_for(5178, 4900))
        self.assertFalse(self.rt(floor=4900).permit_open(P(5023)))

    def test_loyalty_refused_without_held_terms(self):
        self.assertFalse(self.rt(held=False).permit_open(P(5023)))

    def test_other_fields_still_bound(self):
        self.assertFalse(self.rt().permit_open(P(5023, unit='u-2')))
        self.assertFalse(self.rt().permit_open(P(5023, shop_url='https://x')))

    def test_held_error_refuses(self):
        rt = self.rt()
        rt._held = lambda v: (_ for _ in ()).throw(ValueError('ledger'))
        self.assertFalse(rt.permit_open(P(5023)))
        self.assertTrue(rt.permit_open(P(5178)))


if __name__ == '__main__':
    unittest.main(verbosity=1)
