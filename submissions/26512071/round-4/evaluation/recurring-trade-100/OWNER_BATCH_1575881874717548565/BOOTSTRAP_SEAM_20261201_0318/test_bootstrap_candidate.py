"""BOOTSTRAP_SEAM fixture tests. SYNTHETIC/EPHEMERAL ONLY: temp root byte-copies, fake Market, ephemeral HMAC key, FIXTURE
price/clock, the REAL candidate_hold_maintenance.install on the real agent_kit module (rolled back), and a stub that mirrors
the SDK cmd_run construction order (Signer->Toolbox->Mind->serve(agent_app(...))) with Mind/serve doubles. No real CLI
start, no network beyond 127.0.0.1 fixtures, no live state. A PASS proves seam order/HOLD-default, NOT production readiness."""
import json, sys, types, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
SALE = HERE.parent / 'SALE_NATIVE_OPUS_20261201'
sys.path[:0] = [str(HERE), str(SALE)]
import test_hold_identity_dispatch as HID  # noqa: E402  (existing ephemeral fixture)
from probe_real_hold_admission import ss, agent_kit, KEY, REF, SHOP, URL  # noqa: E402
import candidate_hold_maintenance as chm  # noqa: E402
import bootstrap_candidate as bc  # noqa: E402

INPUTS = [SALE / n for n in ('sale_service.py', 'sale_native.py', 'candidate_hold_maintenance.py',
                             'test_sale_service.py', 'test_sale_native.py', 'probe_real_hold_admission.py',
                             'test_hold_identity_dispatch.py')] + [HERE.parent / 'hold_maintenance.py',
                                                                   HERE.parent / 'PARENT_HOLD_LAUNCH.py',
                                                                   HERE.parent / 'parentbootstrap_helper.py']
BEFORE = {}


def setUpModule():
    BEFORE.update({str(p): bc.sn.sha(p) for p in INPUTS})


def tearDownModule():
    after = {str(p): bc.sn.sha(p) for p in INPUTS}
    print('\nINPUT_HASHES_STABLE', after == BEFORE, json.dumps(after, indent=0))
    assert after == BEFORE, 'concurrent input mutation'


class MindDouble:                                   # capability-free stand-in for the official Mind constructor
    def __init__(self, d, agent, model, toolbox, ctx, roles):
        self.toolbox, self.ctx = toolbox, ctx

    def deliver(self, ev):
        return ev


class Seam(HID.HoldIdentityDispatch):
    test_identity_dispatch_and_negatives = None

    def _env(self):
        ap, rec, _ = self._install()                       # REAL candidate HMC install (HOLD first)
        self.addCleanup(lambda: (chm._rollback(rec), setattr(chm, '_INSTALL', None)))
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', self.activation())
        act = ss._jl(self.sd / 'SALE_SERVICE_ACTIVATION.json')
        self.kw = dict(mode='fixture', state_dir=self.sd, authority_key=KEY, shop_url=URL,
                       acceptance=bc.parent_acceptance(act['activation_id'], 'fixture', KEY),
                       signer_class=type(self.signer), runtime_ref=REF, clock=lambda: type(self).now)
        mind0, serve0, cmd0 = agent_kit.Mind, agent_kit.serve, agent_kit.cmd_run
        self.cmd0 = cmd0
        self.served, self.boxes, self.trace = [], [], []
        agent_kit.Mind, agent_kit.serve = MindDouble, lambda app, port: self.served.append(app)
        self.addCleanup(lambda: (setattr(agent_kit, 'Mind', mind0), setattr(agent_kit, 'serve', serve0),
                                 setattr(agent_kit, 'cmd_run', cmd0)))
        return ap, rec

    def sdk_cmd_run_stub(self, a):
        """Mirrors agent_kit.cmd_run lines 805-818 construction order; no keys/market/tunnel."""
        self.trace.append('sdk_cmd_run')
        ctx = {'market': self.market.url, 'name': SHOP, 'tokens': {'shop': self.token},
               'addresses': {'shop': self.wallet.address}, 'signer': self.signer}
        toolbox = agent_kit.Toolbox(self.root, ctx)       # HOLD-patched __init__ -> _BOX_GUARDS
        self.boxes.append(toolbox)
        mind = agent_kit.Mind(self.root, {}, None, toolbox, ctx, ['shop'])
        agent_kit.serve(agent_kit.agent_app(self.root, SHOP, mind, toolbox, [None]), 0)
        return 'cmd_run_done'

    def _guards(self, box):
        return {n: box.__dict__[n] for n in ('run', 'call', 'forge', 'handler')}

    def test_positive_order_hold_then_runtime_then_cmd_run(self):
        _, rec = self._env()
        refs = {k: v[1] for k, v in rec['refs'].items()}
        self.trace.append('hold_installed' if chm.install_ready(self.root) else 'hold_missing')
        r = bc.install(agent_kit, chm, self.root, next_cmd_run=self.sdk_cmd_run_stub, trace=self.trace, **self.kw)
        self.assertTrue(r['installed'], r)
        self.assertIs(agent_kit.cmd_run, self.cmd0)                    # seam itself never rebinds kit.cmd_run
        self.assertEqual(r['cmd_run'](types.SimpleNamespace(name=SHOP)), 'cmd_run_done')
        self.assertEqual(self.trace, ['hold_installed', 'installed', 'original_cmd_run', 'sdk_cmd_run', 'bind',
                                      'runtime', 'serve_composed'])
        box = self.boxes[0]
        self.assertEqual(r['status']['state'], 'COMPOSED')
        self.assertTrue(chm.install_ready(self.root))                   # HMC refs exact after runtime load
        self.assertEqual({k: v[1] for k, v in rec['refs'].items()}, refs)
        self.assertTrue(chm._guarded(box))                              # exact _BOX_GUARDS funcs preserved
        self.assertEqual(box.handler('a2a'), ss.SERVICE_TOOL)
        with self.assertRaises(chm.MaintenanceClosed):
            box.call('generic_sku_checkout', {})
        with self.assertRaises(Exception):
            self.signer.do({'op': 'sign_jwt', 'cap': 'nope'})           # signer NOT unwrapped
        self.assertIs(agent_kit.Mind, MindDouble)                       # restored after cmd_run
        self.assertIsNone(getattr(self.served[0], 'original_app', None))   # service_app over the SAME HOLD app
        REF['rt'].close('test')
        self.assertIsNone(box.handler('a2a'))                           # closed -> default HOLD
        print('\nSEAM_POSITIVE', json.dumps({'trace': self.trace, 'install_ready_after': True, 'fixture': True}))

    def _neg(self, why, **over):
        self._env()
        made = []
        orig_init = ss.SaleRuntime.__init__
        ss.SaleRuntime.__init__ = lambda s, *x, **k: (made.append(1), orig_init(s, *x, **k))[1]
        self.addCleanup(setattr, ss.SaleRuntime, '__init__', orig_init)
        kw = dict(self.kw, **over)
        r = bc.install(agent_kit, chm, self.root, **kw)
        self.assertFalse(r['installed']); self.assertEqual(r['state'], 'HOLD'); self.assertIn(why, r['problems'])
        self.assertEqual(made, [])                                       # no runtime/capability created
        self.assertIsNone(r['cmd_run'])
        box = agent_kit.Toolbox(self.root, {'market': self.market.url, 'signer': self.signer, 'tokens': {},
                                            'addresses': {}})
        self.assertIsNone(box.handler('a2a'))                           # default HOLD
        print('\nSEAM_NEG', why, r['problems'])

    def test_neg_missing_activation(self):
        self._env(); (self.sd / 'SALE_SERVICE_ACTIVATION.json').unlink()
        r = bc.install(agent_kit, chm, self.root, **self.kw)
        self.assertEqual((r['installed'], r['problems']), (False, ['activation_absent']))

    def test_neg_bad_price(self):
        self._env()
        a = ss._jl(self.sd / 'SALE_SERVICE_ACTIVATION.json'); a['price'] = 0
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', a)
        r = bc.install(agent_kit, chm, self.root, **self.kw)
        self.assertFalse(r['installed']); self.assertIn('price', r['problems'])

    def test_neg_bad_price_source(self):
        self._env()
        a = ss._jl(self.sd / 'SALE_SERVICE_ACTIVATION.json'); a['price_source'] = {'kind': 'FIXTURE'}
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', a)
        r = bc.install(agent_kit, chm, self.root, **self.kw)
        self.assertFalse(r['installed']); self.assertIn('price_source_binding', r['problems'])

    def test_neg_url_mismatch(self):
        self._neg('shop_url_not_activation_url', shop_url='https://other.invalid')

    def test_neg_missing_key(self):
        self._neg('authority_key_absent', authority_key=None)

    def test_neg_foreign_acceptance(self):
        self._neg('parent_acceptance_mac', acceptance=bc.parent_acceptance('x' * 32, 'fixture', b'y' * 32))

    def test_neg_production_mode_on_fixture(self):
        self._neg('production_root_mismatch', mode='production')        # temp fixture root is never the production root

    def test_neg_wrong_root(self):
        self._env()
        r = bc.install(agent_kit, chm, self.root.parent, **self.kw)
        self.assertFalse(r['installed']); self.assertIn('hold_install_not_ready', r['problems'])

    def test_neg_non_candidate_hold_double(self):
        self._env()
        fake = types.ModuleType('hold_maintenance'); fake.__file__ = str(HERE / 'hold_maintenance.py')
        fake._INSTALL = {'kit': agent_kit, 'root': str(self.root.resolve())}; fake.install_ready = lambda r: True
        r = bc.install(agent_kit, fake, self.root, **self.kw)
        self.assertFalse(r['installed']); self.assertIn('hold_module_not_candidate_hmc', r['problems'])

    def test_neg_bind_time_revalidation_stays_hold(self):
        """Valid at install, activation removed before SDK builds Mind -> bind refuses, HOLD app served unchanged."""
        self._env()
        r = bc.install(agent_kit, chm, self.root, next_cmd_run=self.sdk_cmd_run_stub, trace=self.trace, **self.kw)
        self.assertTrue(r['installed'])
        (self.sd / 'SALE_SERVICE_ACTIVATION.json').unlink()
        r['cmd_run'](types.SimpleNamespace(name=SHOP))
        self.assertEqual(r['status']['state'], 'HOLD'); self.assertIn('activation_absent', r['status']['problems'])
        self.assertEqual(self.trace[-1], 'serve_hold'); self.assertNotIn('runtime', self.trace)
        self.assertIsNotNone(getattr(self.served[0], 'original_app', None))   # the HMC HOLD app itself
        self.assertIsNone(self.boxes[0].handler('a2a')); self.assertTrue(chm.install_ready(self.root))

    def test_neg_wrong_signer_class_at_bind(self):
        self._env()
        r = bc.install(agent_kit, chm, self.root, next_cmd_run=self.sdk_cmd_run_stub, trace=self.trace,
                       **dict(self.kw, signer_class=agent_kit.Signer))
        r['cmd_run'](types.SimpleNamespace(name=SHOP))
        self.assertEqual(r['status']['problems'], ['ctx_signer_not_parent_service_class'])
        self.assertEqual(self.trace[-1], 'serve_hold'); self.assertIsNone(self.boxes[0].handler('a2a'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
