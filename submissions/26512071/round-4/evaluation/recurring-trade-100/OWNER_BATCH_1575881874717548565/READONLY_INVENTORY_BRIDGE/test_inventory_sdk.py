"""Genuine SDK market_kit.Market with an offline httpx.MockTransport (FakeHTTP). No network, no live inventory."""
import hashlib, json, sys, unittest
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1])]
import decision_transport_launch as dt
sys.path[:0] = [str(dt.KIT)]
import agent_kit as kit
import httpx

TOK = 'shop-ctx-token-' + 'x' * 20          # synthetic; compared privately, never printed
INV = {'round': 3, 'token': 'eyJleak', 'units': [
    {'unit': 'u1', 'sku': 'S1', 'grade': 'A', 'expires_at': 99, 'jwt': 'eyJx', 'owner_key': 'k',
     'cert': {'cert': {'unit': 'u1', 'sku': 'S1', 'grade': 'A', 'secret': 's', 'nested': {'token': 't'}}, 'sig': 'SIG'}},
    {'unit': 'u2', 'sku': 'eyJbad', 'grade': 'B', 'expires_at': None}]}


class Fake:
    def __init__(self, status=200, body=INV, boom=None):
        self.reqs, self.status, self.body, self.boom = [], status, body, boom

    def __call__(self, req):
        self.reqs.append(req)
        if self.boom:
            raise httpx.ConnectError(self.boom)
        return httpx.Response(self.status, json=self.body)


class T(unittest.TestCase):
    def setUp(self):
        self.spies = []
        self.saved = {n: getattr(kit.mk, n, None) for n in ('jwt_sign',)}
        for n in self.saved:
            setattr(kit.mk, n, lambda *a, **k: self.spies.append(n))
        self.orig = kit.mk.httpx.HTTPTransport

    def tearDown(self):
        kit.mk.httpx.HTTPTransport = self.orig
        for n, f in self.saved.items():
            setattr(kit.mk, n, f)

    def run_svc(self, fake, ctx=None):
        kit.mk.httpx.HTTPTransport = lambda **kw: httpx.MockTransport(fake)
        ctx = ctx if ctx is not None else {'market': 'https://market.example', 'tokens': {'shop': TOK, 'buyer': 'b'}}
        return dt.DecisionService(kit, None, ctx).inventory()

    def test_positive_exact_sdk_contract(self):
        self.assertIs(type(dt.DecisionService(kit, None, {}).kit.mk.Market), type)
        self.assertEqual(Path(kit.mk.__file__).resolve(), (dt.KIT / 'market_kit.py').resolve())
        f = Fake()
        code, out = self.run_svc(f)
        self.assertEqual((code, len(f.reqs)), (200, 1))
        r = f.reqs[0]
        self.assertEqual((r.method, str(r.url), r.content), ('GET', 'https://market.example/api/inventory', b''))
        self.assertTrue(hashlib.sha256(r.headers['authorization'].encode()).digest()
                        == hashlib.sha256(('Bearer ' + TOK).encode()).digest())     # shop role, private compare
        self.assertEqual(self.spies, [])
        text = json.dumps(out)
        for bad in ('eyJ', TOK, 'secret', 'nested', 'owner_key', 'jwt', '"token"'):
            self.assertNotIn(bad, text)
        u1, u2 = out['units']
        self.assertEqual(u1, {'unit': 'u1', 'sku': 'S1', 'grade': 'A', 'expires_at': 99, 'cert_present': True,
                              'cert': {'cert': {'unit': 'u1', 'sku': 'S1', 'grade': 'A'}, 'sig': 'SIG'}})
        self.assertEqual(u2, {'unit': 'u2', 'sku': None, 'grade': 'B', 'expires_at': None, 'cert_present': False})

    def test_fail_closed(self):
        self.assertEqual(self.run_svc(Fake(status=401)), (502, {'ok': False, 'error': 'market_status', 'status': 401}))
        code, out = self.run_svc(Fake(boom='Bearer ' + TOK))
        self.assertEqual(code, 502)
        self.assertNotIn(TOK, json.dumps(out))
        for ctx in ({}, {'market': 'https://m', 'tokens': {}}, {'market': 'https://m', 'tokens': {'buyer': 'b'}}):
            f = Fake()
            self.assertEqual(self.run_svc(f, ctx)[0], 503)
            self.assertEqual(f.reqs, [])

    def test_not_official_sdk(self):
        class K: mk = type('mk', (), {'__file__': __file__})
        self.assertEqual(dt.DecisionService(K, None, {'market': 'x', 'tokens': {'shop': 't'}}).inventory()[0], 503)


if __name__ == '__main__':
    unittest.main()
