"""Sandbox composition: UNCHANGED agent_kit.Toolbox/Signer + forge_runner guard + immutable native generic_sku_checkout
v9 -> v6 -> frozen-checkout-v9, ephemeral shop key, temp root with byte-copies of the real native/reader/registry/
journal files. Only the terminal authenticated market HTTP is mocked (127.0.0.1, ephemeral bearer). The served unit
carries the REAL market-signed cert of u-dd53f4c44960 (from the immutable supply record). Never touches real
authority, journals, inventory or keys. Clock: positives run the tool subprocess at proposal.generated_at+600
(test-only time offset injected into the runner process); the TTL negative runs at the real clock."""
import copy
import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sale_native as sn  # noqa: E402
import agent_kit  # noqa: E402  (unchanged SDK, path set by sale_native)
import maroo  # noqa: E402
import market_kit as mk  # noqa: E402

ROOT = sn.ROOT
SKU, UNIT, SHOP = 'Ge7c7a1f6', 'u-dd53f4c44960', 'kimchyoungman'
COPY = ['tools/generic_sku_checkout/logic.py', 'tools/generic_sku_checkout/permission.yml',
        'tools/generic_sku_checkout/test.py', 'tools/generic_sku_checkout/forge.json',
        'tools/.deprecated/generic_sku_checkout@6/logic.py', 'evaluation/price-and-demand-claude/frozen-checkout-v9.py',
        'price_reader.py', 'adaptive_price_bounds.json', 'adaptive_price_proposal.json', sn.REGISTRY,
        'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json', 'price_snapshot.py', 'price_snapshot_child.py',
        'frozen/adaptive_price_refresh@4.logic.py', 'demand_checkout_records/Ge7c7a1f6.json',
        'demand_checkout_records/Gfb75cab6.json']


def real_unit():
    d = json.loads((ROOT / 'demand_supply_records/demand_supply_intent_Ge7c7a1f6.json').read_text(encoding='utf-8'))
    u = d['result']['units'][0]
    return {k: u[k] for k in ('unit', 'sku', 'grade', 'kind', 'expires_at', 'supplied_at', 'cert')}


class Market:
    def __init__(self, token):
        self.token, self.units, self.hits = token, [], []
        m = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):
                ok = self.headers.get('authorization') == 'Bearer ' + m.token
                m.hits.append((self.path, ok))
                body = ({'units': m.units} if self.path == '/api/inventory' else
                        {'items': [{'sku': SKU, 'list_price': 26500}]}) if ok else {'error': 'unauthorized'}
                data = json.dumps(body).encode()
                self.send_response(200 if ok else 401)
                self.send_header('content-length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *a):
                pass
        self.http = ThreadingHTTPServer(('127.0.0.1', 0), H)
        self.url = f'http://127.0.0.1:{self.http.server_port}'
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


class NativeSale(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.protected_before = sn.protected_hashes()
        cls.td = tempfile.TemporaryDirectory()
        cls.root = Path(cls.td.name) / 'root'
        for p in COPY:
            (cls.root / p).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / p, cls.root / p)
        assert all(sn.sha(ROOT / p) == sn.sha(cls.root / p) for p in COPY)
        cls.wallet = maroo.Wallet.generate()                       # ephemeral, in memory only
        cls.token = hashlib.sha256(str(time.time_ns()).encode()).hexdigest()
        cls.market = Market(cls.token)
        gen = json.loads((ROOT / 'adaptive_price_proposal.json').read_text(encoding='utf-8'))['generated_at']
        cls.clock = gen + 600                                      # HISTORICAL FIXTURE clock (proposal9692, expired)
        cls.signer_clock = cls.clock                               # BOUNDARY_FIX: guarded composition, test clock
        cls.signer = sn.guarded_signer_class(agent_kit.Signer, clock=lambda: cls.signer_clock)({'shop': cls.wallet}, cls.root)

    @classmethod
    def tearDownClass(cls):
        cls.market.http.shutdown()
        cls.signer.http.shutdown()
        cls.td.cleanup()
        assert sn.protected_hashes() == cls.protected_before, 'real protected files changed'

    def setUp(self):
        type(self).signer_clock = self.clock
        self.market.units = [real_unit()]
        self.signs = []

    def toolbox(self, token=None):
        ctx = {'signer': self.signer, 'market': self.market.url, 'name': SHOP, 'shop_url': 'https://fixture.invalid',
               'tokens': {'shop': token or self.token}, 'addresses': {'shop': self.wallet.address}}
        return agent_kit.Toolbox(self.root, ctx)

    def run_tool(self, fn, clock=None):
        orig_do, orig_run = agent_kit.Signer.do, agent_kit.subprocess.run
        test = self

        def do(self_, req):
            test.signs.append(req.get('op'))
            return orig_do(self_, req)

        def run(argv, **kw):
            if clock is not None and str(argv[2]).endswith('forge_runner.py'):
                boot = ('import sys,time,runpy;_r=time.time;time.time=lambda:_r()+%r;sys.argv=sys.argv[1:];'
                        'sys.path.insert(0,__import__("os").path.dirname(sys.argv[0]));'
                        'runpy.run_path(sys.argv[0],run_name="__main__")') % (clock - time.time())
                argv = [argv[0], '-I', '-c', boot] + list(argv[2:])
            return orig_run(argv, **kw)
        with patch.object(agent_kit.Signer, 'do', do), patch.object(agent_kit.subprocess, 'run', run):
            return fn()

    def sale(self, task, released=None, clock=None, args=None, token=None):
        tb = self.toolbox(token)
        a = args or {'task_id': task, 'data': {'sku': SKU}}
        return self.run_tool(lambda: sn.native_sale(tb, self.root, {'units': self.market.units}, released or {SKU: UNIT},
                                                    a, SHOP, self.wallet.address, clock or time.time()), clock)

    def test_0_real_cert_crypto_and_anchor(self):
        u = real_unit()
        self.assertTrue(sn.derive_anchor()['matches_pin'])
        self.assertTrue(sn.verify_cert(u, SKU, SHOP))
        bad = copy.deepcopy(u)
        bad['cert']['cert']['supplied_at'] += 1
        self.assertFalse(sn.verify_cert(bad, SKU, SHOP))
        raw = HERE / 'private' / 'readback_raw.json'
        if raw.exists():                                           # live readback cert == immutable supply cert
            live = next(x for x in json.loads(raw.read_text(encoding='utf-8'))['out']['units'] if x['unit'] == UNIT)
            self.assertEqual(live['cert'], u['cert'])

    def test_1_positive_then_identical_retry(self):
        r1 = self.sale('sandbox-task-0001', clock=self.clock)
        self.assertEqual((r1['unit'], r1['item'], r1['price'], r1['claim']), (UNIT, SKU, 9692, 'C'))
        self.assertEqual(r1['gate']['registry_price'], 9692)
        self.assertEqual(self.signs, ['sign_jwt'])
        r2 = self.sale('sandbox-task-0001', clock=self.clock)
        self.assertEqual(r2['jwt_sha256'], r1['jwt_sha256'])
        self.assertEqual(self.signs, ['sign_jwt'])                 # retry: no new signature
        st = json.loads((self.root / 'demand_checkout_records/Ge7c7a1f6.json').read_text(encoding='utf-8'))
        self.assertEqual([(v['state'], v['unit']) for v in st['reservations'].values()], [('SIGNED', UNIT)])
        print('\nPOSITIVE', json.dumps({k: r1[k] for k in ('unit', 'item', 'price', 'claim', 'jwt_sha256')}))

    def test_2_neg_held_same_sku_outside_release(self):
        with self.assertRaisesRegex(sn.Refuse, 'held_unit_outside_release'):
            self.sale('sandbox-task-0002', released={SKU: 'u-000000000000'}, clock=self.clock)
        other = copy.deepcopy(real_unit())
        other['unit'] = 'u-0000000000aa'
        other['cert']['cert']['unit'] = 'u-0000000000aa'           # bound to its own unit: native WOULD pick it first
        self.market.units = [other, real_unit()]                   # (ROLLING_SALE: gate mirrors the issuer's pick)
        with self.assertRaisesRegex(sn.Refuse, 'held_unit_outside_release'):
            self.sale('sandbox-task-0003', clock=self.clock)
        self.assertEqual(self.signs, [])

    def test_3_neg_arbitrary_jwt_on_allowed_tool(self):
        fake = 'eyJhbGciOiJFSVAxOTEifQ.eyJzdWIiOiJ4In0.c2lnbmF0dXJlZmFrZQ'
        with self.assertRaises(sn.Refuse):
            self.sale('x', args={'task_id': 'sandbox-task-0004', 'data': {'sku': SKU, 'checkout_jwt': fake}}, clock=self.clock)
        with self.assertRaisesRegex(sn.Refuse, 'caller_supplied_jwt'):
            self.sale('x', args={'task_id': 'sandbox-task-0005', 'data': {'sku': fake}}, clock=self.clock)
        tb = self.toolbox(token=fake)                               # arbitrary bearer JWT straight into native tool
        out = self.run_tool(lambda: tb.call(sn.TOOL, {'task_id': 'sandbox-task-0006', 'data': {'sku': SKU}}), self.clock)
        self.assertEqual(out['result'], {'state': 'rejected', 'reason': 'price_unavailable'})
        self.assertIn(('/api/inventory', False), self.market.hits)
        self.assertEqual(self.signs, [])

    def test_4_neg_expired_native_price_ttl(self):
        with self.assertRaisesRegex(sn.Refuse, 'price_ttl_expired'):
            self.sale('sandbox-task-0007')                          # real clock
        tb = self.toolbox()
        out = self.run_tool(lambda: tb.call(sn.TOOL, {'task_id': 'sandbox-task-0008', 'data': {'sku': SKU}}))
        self.assertEqual(out['result'], {'state': 'rejected', 'reason': 'price_unavailable'})
        self.assertEqual(self.signs, [])

    def test_5_other_held_units_blocked(self):
        raw = HERE / 'private' / 'readback_raw.json'
        if not raw.exists():
            self.skipTest('no live readback')
        units = json.loads(raw.read_text(encoding='utf-8'))['out']['units']
        res = {}
        for u in units:
            try:
                sn.gate(self.root, {'units': [u]}, {u['sku']: u['unit']}, {'task_id': 'sandbox-task-0009',
                        'data': {'sku': u['sku']}}, SHOP, self.clock)
                res[u['sku']] = 'pass'
            except sn.Refuse as e:
                res[u['sku']] = str(e)
        print('\nOTHER_UNITS_AT_FRESH_CLOCK', json.dumps(res))
        self.assertEqual(res[SKU], 'pass')
        self.assertNotEqual(res['Gfb75cab6'], 'pass')
        self.assertNotEqual(res['G0026722f'], 'pass')


if __name__ == '__main__':
    unittest.main(verbosity=2)
