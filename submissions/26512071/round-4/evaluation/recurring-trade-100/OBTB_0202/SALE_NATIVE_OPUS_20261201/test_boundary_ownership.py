"""BOUNDARY_FIX RED/GREEN: owner-bound signer scope + exact shop_url, over the REAL SDK HTTP Signer
(ThreadingHTTPServer worker threads call do; grant runs in the caller thread exactly like Toolbox.run).
Module under test = $SALE_NATIVE_MODULE (default: sibling sale_native.py; RED run points at boundary_before/).
Ephemeral in-memory wallet; no market, no keys on disk. HISTORICAL FIXTURE: price 9692 is the expired proposal9692
value used only as a labelled fixture term; signer clock is a fixed fixture clock, never the live clock."""
import importlib.util, json, os, sys, threading, unittest, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT.parents[2] / 'scripts' / 'round4')]
spec = importlib.util.spec_from_file_location('sn_under_test', os.environ.get('SALE_NATIVE_MODULE') or HERE / 'sale_native.py')
sn = importlib.util.module_from_spec(spec); spec.loader.exec_module(sn)
import agent_kit, maroo  # noqa: E402  (path set by sale_native)
SKU, UNIT, SHOP, URL = 'Ge7c7a1f6', 'u-dd53f4c44960', 'kimchyoungman', 'https://fixture.invalid'
FIXTURE_CLOCK = 1_700_000_000.0


def real_unit():
    d = json.loads((ROOT / 'demand_supply_records/demand_supply_intent_Ge7c7a1f6.json').read_text(encoding='utf-8'))
    return d['result']['units'][0]


def g_for(task):
    u = real_unit()
    return {'sku': SKU, 'unit': UNIT, 'grade': u['grade'], 'price': 9692, 'task': task, 'cert': u['cert'],
            'deadline': FIXTURE_CLOCK + 900}


def permit(g, url=URL):
    try:
        return sn.Permit(g, SHOP, url)
    except TypeError:                      # pre-fix Permit had no shop_url
        return sn.Permit(g, SHOP)


def payload(g, **kw):
    q = {'id': SHOP, 'shop': SHOP, 'shop_url': URL, 'item': g['sku'], 'price': g['price'], 'task': g['task'],
         'currency': 'credits', 'iat': int(FIXTURE_CLOCK), 'unit': g['unit'], 'cert': g['cert'], 'claim': g['grade'],
         'warranty_hours': 0, 'private': True}
    q.update(kw)
    return q


class Boundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.wallet = maroo.Wallet.generate()
        cls.signer = sn.guarded_signer_class(agent_kit.Signer, clock=lambda: FIXTURE_CLOCK)({'shop': cls.wallet}, HERE)

    @classmethod
    def tearDownClass(cls):
        cls.signer.http.shutdown(); cls.signer.http.server_close()

    def post(self, cap, q):                # the real cross-thread IPC path: forge_runner -> HTTP -> worker thread
        body = json.dumps({'cap': cap, 'op': 'sign_jwt', 'role': 'shop', 'payload': q}).encode()
        r = urllib.request.Request(self.signer.url, data=body, headers={'content-type': 'application/json'})
        with urllib.request.urlopen(r, timeout=20) as f:
            return json.loads(f.read())

    def grant(self):
        return self.signer.grant(sn.TOOL, {'wallet': ['sign_jwt'], 'identity': ['shop']}, 10)

    def test_red1_foreign_concurrent_grant_cannot_steal_permit(self):
        g = g_for('owner-task-0001'); n0 = len(self.signer.obligations)
        opened, foreign_done, res = threading.Event(), threading.Event(), {}

        def owner():
            self.signer.open_scope(permit(g)); opened.set(); foreign_done.wait(20)
            try:
                cap = self.grant(); res['owner'] = self.post(cap, payload(g)); self.signer.revoke(cap)
            finally:
                self.signer.close_scope()

        def foreign():
            opened.wait(20)
            cap = self.grant()                 # unrelated concurrent Toolbox.run of the same tool, other thread
            res['foreign'] = self.post(cap, payload(g)); self.signer.revoke(cap); foreign_done.set()
        ts = [threading.Thread(target=owner), threading.Thread(target=foreign)]
        [t.start() for t in ts]; [t.join(30) for t in ts]
        print('RED1', json.dumps({k: sorted(v) for k, v in res.items()}), file=sys.stderr)
        self.assertIn('error', res['foreign'], 'foreign grant signed with the owner permit')
        self.assertIn('sale_guard:', res['foreign']['error'])
        self.assertIn('result', res.get('owner', {}), 'owner lost its permit to the foreign grant')
        self.assertEqual(len(self.signer.obligations), n0 + 1)

    def test_red2_wrong_shop_url_refused(self):
        g = g_for('owner-task-0002'); n0 = len(self.signer.obligations)
        self.signer.open_scope(permit(g))
        try:
            cap = self.grant()
        finally:
            self.signer.close_scope()
        try:
            out = self.post(cap, payload(g, shop_url='https://attacker.invalid'))
        finally:
            self.signer.revoke(cap)
        print('RED2', json.dumps(sorted(out)), out.get('error'), file=sys.stderr)
        self.assertIn('error', out, 'wrong shop_url was signed')
        self.assertEqual(len(self.signer.obligations), n0)

    def test_red3_two_concurrent_owners_distinct_permits(self):
        ga, gb = g_for('owner-task-000A'), g_for('owner-task-000B'); n0 = len(self.signer.obligations)
        bar, res = threading.Barrier(2, timeout=20), {}

        def owner(tag, g, other):
            try:
                self.signer.open_scope(permit(g))
            except Exception as e:
                res[tag] = {'open_error': repr(e)}; bar.abort(); return
            try:
                bar.wait(); cap = self.grant(); bar.wait()
                res[tag] = {'cross': self.post(cap, payload(other)), 'own': self.post(cap, payload(g))}
                self.signer.revoke(cap)
            except threading.BrokenBarrierError:
                res.setdefault(tag, {'open_error': 'peer_failed'})
            finally:
                self.signer.close_scope()
        ts = [threading.Thread(target=owner, args=('A', ga, gb)), threading.Thread(target=owner, args=('B', gb, ga))]
        [t.start() for t in ts]; [t.join(30) for t in ts]
        print('RED3', json.dumps({k: {i: sorted(j) if isinstance(j, dict) else j for i, j in v.items()} for k, v in res.items()}), file=sys.stderr)
        for tag in 'AB':
            self.assertNotIn('open_error', res[tag])
            self.assertIn('error', res[tag]['cross'])
            self.assertIn('result', res[tag]['own'])
        self.assertEqual(sorted(o['task'] for o in self.signer.obligations[n0:]), ['owner-task-000A', 'owner-task-000B'])

    def test_4_http_exact_term_negatives(self):
        g = g_for('owner-task-0004'); n0 = len(self.signer.obligations)
        other = dict(real_unit()['cert']); other['sig'] = other['sig'][:-4] + 'AAA='
        cases = {'arbitraryJWT': {'arbitrary': 'not-checkout'}, 'held_sameSKU': payload(g, unit='u-held-unreleased'),
                 'wrong_shopURL': payload(g, shop_url=URL + '/x'), 'wrong_price': payload(g, price=9691),
                 'bool_price': payload(g, price=True), 'float_price': payload(g, price=9692.0),
                 'wrong_task': payload(g, task='owner-task-9999'), 'wrong_grade': payload(g, claim='A'),
                 'wrong_cert': payload(g, cert=other), 'extra_buyer_field': payload(g, buyer='x'),
                 'wrong_shop': payload(g, shop='evil', id='evil')}
        out = {}
        for label, q in cases.items():
            self.signer.open_scope(permit(g))
            try:
                cap = self.grant()
            finally:
                self.signer.close_scope()
            try:
                out[label] = self.post(cap, q).get('error', 'SIGNED')
            finally:
                self.signer.revoke(cap)
        gt = dict(g_for('owner-task-0005'), deadline=FIXTURE_CLOCK - 1)       # TTL: permit deadline already passed
        self.signer.open_scope(permit(gt)); cap = self.grant(); self.signer.close_scope()
        out['TTLexpired'] = self.post(cap, payload(gt)).get('error', 'SIGNED'); self.signer.revoke(cap)
        cap = self.grant()                                                     # no scope at all
        out['no_scope'] = self.post(cap, payload(g)).get('error', 'SIGNED'); self.signer.revoke(cap)
        print('HTTP_NEGATIVES', json.dumps(out), file=sys.stderr)
        for label, e in out.items():
            self.assertTrue(e.startswith('PermissionError: sale_guard:'), (label, e))
        self.assertEqual(len(self.signer.obligations), n0)

    def test_5_scope_single_use_and_permit_requires_shop_url(self):
        g = g_for('owner-task-0006')
        self.signer.open_scope(permit(g))
        try:
            c1, c2 = self.grant(), self.grant()
            with self.assertRaises(sn.Refuse):
                self.signer.open_scope(permit(g))                              # one scope per owner thread
        finally:
            self.signer.close_scope()
        self.assertIn('result', self.post(c1, payload(g)))
        self.assertIn('sale_guard:no_owned_scope', self.post(c2, payload(g))['error'])
        [self.signer.revoke(c) for c in (c1, c2)]
        for bad in (None, '', 'ftp://x', 'https://'):
            with self.assertRaises(sn.Refuse):
                sn.Permit(g, SHOP, bad)


if __name__ == '__main__':
    unittest.main(verbosity=2)
