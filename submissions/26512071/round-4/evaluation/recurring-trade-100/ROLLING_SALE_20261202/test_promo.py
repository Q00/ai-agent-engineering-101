"""ROLLING_SALE_20261202 promo.post offline: fake SDK market, injected fixture runtime (never the real Root)."""
import json, tempfile, time, types, unittest
from pathlib import Path
import promo

NOW = 1796180000.0


class R:
    def __init__(self, code, body):
        self.status_code, self.body, self.text = code, body, json.dumps(body)

    def json(self):
        return self.body

    def raise_for_status(self):
        pass


class Market:
    posts = []

    def __init__(self, base):
        self.token = None

    def call(self, method, path, role='buyer', **kw):
        if method == 'GET':
            return R(200, {'units': [{'unit': 'u-f', 'expires_at': NOW + 86400}]})
        Market.posts.append((path, role, kw['json']))
        return R(200, {'id': 1})


class RT:
    def __init__(self, offs):
        self.offs = offs

    def is_open(self):
        return True

    def available_offers(self):
        return self.offs


OFFS = [{'sku': 'Ge7c7a1f6', 'unit': 'u-k', 'grade': 'C', 'price': 10000, 'name': '크리넥스 3겹 데코&소프트 와이드 35mX24롤'},
        {'sku': 'Gfb75cab6', 'unit': 'u-f', 'grade': 'B', 'price': 7164, 'name': '[하남돼지집] 국내산 양념 돼지갈비 포갈비 500g'}]


def svc(offs=OFFS):
    root = Path(tempfile.mkdtemp())
    return types.SimpleNamespace(kit=types.SimpleNamespace(mk=types.SimpleNamespace(Market=Market)),
                                 ctx={'market': 'https://fixture.invalid', 'tokens': {'shop': 't'}, 'name': 'kimchyoungman'},
                                 box=types.SimpleNamespace(root=root, ctx={}), promo_fixture_runtime=RT(offs))


class Promo(unittest.TestCase):
    def setUp(self):
        Market.posts = []
        self.st = Path(tempfile.mkdtemp())

    def test_stock_list_and_rate_limit(self):
        code, out = promo.post(svc(), {'kind': 'stock'}, state=self.st, now=NOW)
        self.assertEqual(code, 200)
        text = Market.posts[0][2]['text']
        self.assertEqual((Market.posts[0][0], Market.posts[0][1]), ('/api/forum', 'shop'))
        self.assertIn('크리넥스', text); self.assertIn('10,000크레딧', text); self.assertIn('7,164크레딧', text)
        self.assertIn('B등급', text); self.assertIn('기한', text); self.assertIn('buy에 kimchyoungman', text)
        code, out = promo.post(svc(), {'kind': 'stock'}, state=self.st, now=NOW + 60)
        self.assertEqual((code, out['error']), (429, 'rate_limited_local')); self.assertEqual(len(Market.posts), 1)

    def test_reply_addresses_customer_with_listed_offer_only(self):
        code, out = promo.post(svc(), {'kind': 'reply', 'target': '권순연-2249', 'sku': 'Gfb75cab6'}, state=self.st, now=NOW)
        self.assertEqual(code, 200)
        t = Market.posts[0][2]['text']
        self.assertTrue(t.startswith('권순연-2249님, 찾으시던')); self.assertIn('7,164크레딧', t)
        code, out = promo.post(svc(), {'kind': 'reply', 'target': 'x', 'sku': 'G99999999'}, state=Path(tempfile.mkdtemp()), now=NOW)
        self.assertEqual((code, out['error']), (409, 'sku_not_offered'))

    def test_rejects_caller_text_and_bad_names(self):
        for body in ({'kind': 'stock', 'text': 'hi'}, {'kind': 'reply', 'target': '<script>', 'sku': 'Gfb75cab6'},
                     {'kind': 'reply', 'target': 'a', 'sku': 'Gfb75cab6', 'text': 'x'}, {'kind': 'other'}, []):
            self.assertEqual(promo.post(svc(), body, state=self.st, now=NOW)[0], 400)
        self.assertEqual(Market.posts, [])

    def test_closed_or_empty_phase_posts_nothing(self):
        self.assertEqual(promo.post(svc([]), {'kind': 'stock'}, state=self.st, now=NOW)[1]['error'], 'nothing_offered')
        s = svc(); s.box.root = promo.ROOT
        self.assertEqual(promo.post(s, {'kind': 'stock'}, state=self.st, now=NOW)[1]['error'], 'sale_phase_closed')
        self.assertEqual(Market.posts, [])


if __name__ == '__main__':
    unittest.main()
