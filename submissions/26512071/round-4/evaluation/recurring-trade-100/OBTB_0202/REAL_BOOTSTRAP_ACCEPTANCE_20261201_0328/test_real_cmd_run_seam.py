"""REAL_BOOTSTRAP_ACCEPTANCE: the ORIGINAL agent_kit.cmd_run and the ORIGINAL agent_kit.Mind constructor executed through the
existing (read-only) BOOTSTRAP_SEAM bootstrap_candidate.install. SYNTHETIC/EPHEMERAL ONLY.

Real (not doubled): agent_kit.cmd_run body, Mind.__init__ (via the seam's BootstrapMind subclass), Toolbox (candidate-HMC
patched __init__), candidate HMC install (rolled back), HMC agent_app over the real SDK agent_app, ss.service_app,
agent_kit.serve -> uvicorn on 127.0.0.1, HTTP POST -> service tool -> native_sale -> forge_runner subprocess -> HTTP Signer
-> original SDK sign_jwt with an EPHEMERAL in-memory wallet.
Intercepted capability edges ONLY (restored after): mk.load_key (ephemeral wallets; no key file read/created),
mk.ignore_pem (no .gitignore write), mk.Market (loopback ContractMarket fixture; join records only), kit.Model (no LLM),
kit.Signer := parent service_signer_class (the wiring the parent must do; same REF), mk.wait_card for the non-loopback
fixture public URL only, kit.threading.Thread for mind.loop only (not started), kit.time.sleep (stops the 60 s supervision
loop with _Stop). No tunnel (a.tunnel False), no mini app, no real market/provider, no network beyond 127.0.0.1."""
import json, subprocess, sys, threading, time, types, unittest, uuid
from pathlib import Path
HERE = Path(__file__).resolve().parent
SEAM = HERE.parent / 'BOOTSTRAP_SEAM_20261201_0318'
SALE = HERE.parent / 'SALE_NATIVE_OPUS_20261201'
sys.path[:0] = [str(SEAM), str(SALE)]
import test_hold_identity_dispatch as HID  # noqa: E402
from probe_real_hold_admission import ss, agent_kit, KEY, REF, SHOP, URL, S  # noqa: E402
import candidate_hold_maintenance as chm  # noqa: E402
import market_kit as mk, maroo  # noqa: E402
import bootstrap_candidate as bc  # noqa: E402

ORIG_CMD_RUN, ORIG_MIND = agent_kit.cmd_run, agent_kit.Mind      # identities pinned at import
ORIG_MIND_INIT = ORIG_MIND.__dict__['__init__']
SKU, UNIT = S.SKU, S.UNIT
FAKE_JWT = 'eyJhbGciOiJFSVAxOTEifQ.eyJzdWIiOiJ4In0.c2lnbmF0dXJlZmFrZQ'


class _Stop(BaseException):
    pass


class RealCmdRunSeam(HID.HoldIdentityDispatch):
    test_identity_dispatch_and_negatives = None

    def _patch(self, obj, name, val):
        old = getattr(obj, name)
        setattr(obj, name, val)
        self.addCleanup(setattr, obj, name, old)

    def boot(self, signer_alias=True, public_url=URL):
        """HOLD install -> seam install (captures ORIGINAL kit.cmd_run) -> real cmd_run until the supervision loop."""
        if not (self.root / 'agent.json').exists():
            (self.root / 'agent.json').write_text(json.dumps({'goal': 'fixture'}), encoding='utf-8')
        ap, rec, _ = self._install()
        self.addCleanup(lambda: (chm._rollback(rec), setattr(chm, '_INSTALL', None)))
        ss._wj(self.sd / 'SALE_SERVICE_ACTIVATION.json', self.activation())
        self.act = ss._jl(self.sd / 'SALE_SERVICE_ACTIVATION.json')
        cls = type(self.signer)                                            # parent ss.service_signer_class(..., REF)
        kw = dict(mode='fixture', state_dir=self.sd, authority_key=KEY, shop_url=URL, signer_class=cls, runtime_ref=REF,
                  acceptance=bc.parent_acceptance(self.act['activation_id'], 'fixture', KEY), clock=lambda: type(self).now)
        self.assertIs(agent_kit.cmd_run, ORIG_CMD_RUN); self.assertIs(agent_kit.Mind, ORIG_MIND)
        self.trace, self.edges, self.signs, self.minds = [], [], [], []
        test, buyer = self, maroo.Wallet.generate()
        root = self.root.resolve()

        def load_key(path):
            assert Path(path).resolve().parent == root, path
            test.edges.append('load_key:' + Path(path).name)
            return {'shop_wallet.key': test.wallet, 'buyer_wallet.key': buyer}[Path(path).name]

        class Market:
            def __init__(self, base, owner):
                test.edges.append('Market'); self.base, self.token = test.market.url, {}
                self.c = types.SimpleNamespace(get=lambda u: types.SimpleNamespace(json=lambda: {'fixture_dir': u}))

            def join(self, role, name, key, url, tries=None):
                test.edges.append('join:%s:%s' % (role, url)); self.token[role] = test.token
                assert key is test.wallet
                return {'name': name, 'round': 1}

        orig_wait = mk.wait_card

        def wait_card(base, seconds=60):
            test.edges.append('wait_card:' + base)
            return orig_wait(base, seconds) if base.startswith('http://127.0.0.1:') else base == URL

        orig_init = cls.__init__

        def init(s, keys, d):                                              # cmd_run's Signer(keys, d) == parent class
            orig_init(s, keys, d)
            od = s.do

            def do(req):                                                   # instance attr: class/HMC refs untouched
                test.signs.append(req.get('op')); return od(req)
            s.do = do
            test.edges.append('Signer'); test.cmd_signer = s
        had = '__init__' in cls.__dict__
        cls.__init__ = init
        self.addCleanup(lambda: setattr(cls, '__init__', orig_init) if had else delattr(cls, '__init__'))

        real_thread = threading.Thread

        def Thread(*x, target=None, **k):
            if getattr(target, '__name__', '') == 'loop' and isinstance(getattr(target, '__self__', None), ORIG_MIND):
                test.edges.append('mind_loop_not_started')
                return types.SimpleNamespace(start=lambda: None)
            return real_thread(*x, target=target, **k)

        def sleep(n):
            test.edges.append('sleep:%s' % n); raise _Stop()
        self._patch(mk, 'load_key', load_key); self._patch(mk, 'ignore_pem', lambda d: test.edges.append('ignore_pem'))
        self._patch(mk, 'Market', Market); self._patch(mk, 'wait_card', wait_card); self._patch(mk, 'LOG_FILE', mk.LOG_FILE)
        self._patch(agent_kit, 'Model', lambda *x, **k: test.edges.append('Model') or object())
        self._patch(agent_kit, 'threading', types.SimpleNamespace(**dict(vars(threading), Thread=Thread)))
        self._patch(agent_kit, 'time', types.SimpleNamespace(**dict(vars(time), sleep=sleep)))
        if signer_alias:
            self._patch(agent_kit, 'Signer', cls)                          # parent wiring: kit.Signer := service class
        r = bc.install(agent_kit, chm, self.root, trace=self.trace, **kw)  # NO next_cmd_run: ORIGINAL kit.cmd_run
        self.assertTrue(r['installed'], r)
        self.port = S.free_port()
        a = types.SimpleNamespace(dir=str(self.root), buyer_only=False, with_buyer=False, market='http://fixture.invalid',
                                  owner=None, name=SHOP, port=self.port, tunnel=False, public_url=public_url, app=None)
        seen = []

        def prof(frame, ev, arg):
            if ev == 'call' and frame.f_code in (ORIG_CMD_RUN.__code__, ORIG_MIND_INIT.__code__):
                seen.append((frame.f_code.co_name, frame.f_locals.get('self')))
        sys.setprofile(prof)
        try:
            with self.assertRaises(_Stop):
                r['cmd_run'](a)
        finally:
            sys.setprofile(None)
        self.r, self.seen = r, seen
        self.app_url = 'http://127.0.0.1:%d/' % self.port
        self.rt = REF.get('rt')
        return r

    def run_sale(self, data, frm='buyer-fixture'):
        orig_run, clock = agent_kit.subprocess.run, type(self).now

        def run(argv, **kw):                                               # fixture clock for forge_runner only
            if str(argv[2]).endswith('forge_runner.py'):
                boot = ('import sys,time,runpy;_r=time.time;time.time=lambda:_r()+%r;sys.argv=sys.argv[1:];'
                        'sys.path.insert(0,__import__("os").path.dirname(sys.argv[0]));'
                        'runpy.run_path(sys.argv[0],run_name="__main__")') % (clock - time.time())
                argv = [argv[0], '-I', '-c', boot] + list(argv[2:])
            return orig_run(argv, **kw)
        agent_kit.subprocess.run = run
        try:
            return self.post(data, frm, url=self.app_url)
        finally:
            agent_kit.subprocess.run = orig_run

    def assert_bound(self):
        r = self.r
        names = [n for n, _ in self.seen]
        self.assertIn('cmd_run', names)                                    # ORIGINAL cmd_run code object executed
        mind = [s for n, s in self.seen if n == '__init__'][0]
        self.assertIsInstance(mind, ORIG_MIND)                             # ORIGINAL Mind.__init__ executed on it
        self.assertIs(type(mind).__mro__[1], ORIG_MIND)
        self.assertTrue(hasattr(mind, 'inbox') and hasattr(mind, 'app_tools'))
        self.assertIs(agent_kit.cmd_run, ORIG_CMD_RUN); self.assertIs(agent_kit.Mind, ORIG_MIND)   # restored
        self.assertEqual(r['status']['state'], 'COMPOSED', r['status'])
        self.assertIs(r['status']['runtime'], REF['rt'])                   # same runtime_ref
        self.assertIs(type(mind.ctx['signer']), type(self.signer))         # same service_signer_class
        self.assertIs(mind.ctx['signer'], self.cmd_signer)                  # constructed BY cmd_run, not injected
        self.assertIs(mind.toolbox, r['status']['box']); self.assertTrue(chm._guarded(mind.toolbox))
        self.assertTrue(chm.install_ready(self.root))
        self.assertEqual(mind.ctx['shop_url'], URL); self.assertEqual(mind.ctx['tokens'], {'shop': self.token})
        self.assertEqual(self.trace, ['installed', 'original_cmd_run', 'bind', 'runtime', 'serve_composed'])
        return mind

    def test_1_positive_real_cmd_run_http_sale(self):
        self.boot()
        mind = self.assert_bound()
        st, resp = self.run_sale({'sku': SKU})
        self.assertEqual(st, 200, resp)
        self.assert_jwt(resp)                                              # unit/item/price/claim/shop_url/task/cert/iat
        print('\nREAL_CMD_RUN_POSITIVE', json.dumps({'edges': self.edges, 'trace': self.trace, 'signs': self.signs,
                                                     'mind_type_mro1': ORIG_MIND.__qualname__, 'jwt_printed': False}))

    def test_2_neg_arbitrary_jwt(self):
        self.boot(); self.assert_bound()
        st, resp = self.run_sale({'sku': SKU, 'checkout_jwt': FAKE_JWT})
        self.assertIn(S.find(resp, 'checkout_jwt'), (None, FAKE_JWT))       # never a newly signed JWT
        self.assertEqual(self.signs, [])
        print('\nNEG_ARBITRARY_JWT', json.dumps({'status': st, 'signs': self.signs, 'refusals': self.rt.refusals}))

    def test_3_neg_same_sku_held(self):
        self.boot(); self.assert_bound()
        real = chm.legacy_unit_held
        chm.legacy_unit_held = lambda root, unit: True
        try:
            st, resp = self.run_sale({'sku': SKU})
        finally:
            chm.legacy_unit_held = real
        self.assertIsNone(S.find(resp, 'checkout_jwt'))
        self.assertEqual(self.signs, [])
        print('\nNEG_SAME_SKU_HELD', json.dumps({'status': st, 'signs': self.signs}))

    def test_4_neg_expired_ttl(self):
        self.boot(); self.assert_bound()
        type(self).now = self.act['not_after'] + 1
        try:
            st, resp = self.run_sale({'sku': SKU})
        finally:
            type(self).now = self.clock
        self.assertIsNone(S.find(resp, 'checkout_jwt'))
        self.assertEqual(self.signs, [])
        print('\nNEG_EXPIRED_TTL', json.dumps({'status': st, 'signs': self.signs}))

    def test_5_boundary_no_parent_signer_wiring_stays_hold(self):
        """CONCRETE BOUNDARY: real cmd_run builds ctx['signer'] = Signer(keys, d) from the kit global; without the parent
        aliasing kit.Signer to its service_signer_class, bind refuses (HOLD) -> served app is the HMC HOLD app."""
        r = self.boot(signer_alias=False)
        self.assertEqual(r['status']['problems'], ['ctx_signer_not_parent_service_class'])
        self.assertEqual(self.trace, ['installed', 'original_cmd_run', 'bind', 'serve_hold'])
        self.assertNotIn('Signer', self.edges)                             # SDK Signer, not the parent class
        st, resp = self.run_sale({'sku': SKU})
        self.assertIsNone(S.find(resp, 'checkout_jwt')); self.assertTrue(chm.install_ready(self.root))
        print('\nBOUNDARY_NO_SIGNER_WIRING', json.dumps({'status': st, 'problems': r['status']['problems'],
                                                         'trace': self.trace}))

    def test_6_boundary_public_url_not_activation_url_zero_sign(self):
        """cmd_run sets ctx['shop_url'] = public[0] AFTER Mind/bind; loopback public URL != activation URL."""
        self.boot(public_url=None)
        self.assertEqual(self.r['status']['state'], 'COMPOSED')            # bind saw setdefault(URL) before overwrite
        mind = [x for n, x in self.seen if n == '__init__'][0]
        self.assertEqual(mind.ctx['shop_url'], 'http://127.0.0.1:%d' % self.port)
        st, resp = self.run_sale({'sku': SKU})
        self.assertIsNone(S.find(resp, 'checkout_jwt')); self.assertEqual(self.signs, [])
        print('\nBOUNDARY_URL_DRIFT', json.dumps({'status': st, 'signs': self.signs,
                                                  'refusals': getattr(self.rt, 'refusals', None),
                                                  'rt_closed': getattr(self.rt, 'closed', None)}))


if __name__ == '__main__':
    unittest.main(verbosity=2)
