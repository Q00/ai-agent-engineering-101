"""Integrated isolated start positive (Claude Code, 2026-12-01). Disposable fixture Root only; ephemeral wallet and
authority key; fake market/Model HTTP; never the live Root, keys, tunnel, join or Model.

One flow:
  real frozen native producer -> original price_reader -> actual SDK Model.complete over fake HTTP (SELECT_P seal)
  -> sale_activation.prepare (Parent HMAC plan) -> sale_activation.apply (reader data at Root, HMC at
     Root/D/hold_maintenance.py = actual launcher import location; fresh-process launcher import resolves it)
  -> real HOLD install -> real Scope install_hook + market/utf8 runtime wrappers -> original SDK cmd_run
  -> public card lists the selected C unit at the adopted price -> A2A sale -> original forge_runner -> HTTP signer
  -> ephemeral SDK JWT (unit/item/price/claim/shop_url/task + real cert) -> duplicate refused (no 2nd signature)
  -> sale_activation.rollback CLI (sticky REVOCATION) -> runtime ACK with obligations preserved -> 503, journals intact.

NOT covered here (stated, not implied): sale_bootstrap.start_parent's outer wrapper itself (production-hardwired:
real Root/ports/route approval/decision_transport.run with the live join), and any live public/registration card.
The in-process HOLD module object is SALE/candidate_hold_maintenance.py, whose HERE resolves to the real D exactly
like the installed D/hold_maintenance.py does; the fixture-D bytes are asserted identical and import-resolved.
"""
import copy, json, shutil, subprocess, sys, threading, time, types, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
import test_parent_scope_boot as SB          # must precede root-runtime imports (selects candidate modules)
B = SB.B
T, S, ss, chm, kit, miniapp = B.T, B.S, B.ss, B.chm, B.kit, B.miniapp
import sale_activation as sa                 # noqa: E402
import test_native_candidate_evidence as tnce  # noqa: E402
import native_candidate_evidence as ev       # noqa: E402
import native_offer_approval as n            # noqa: E402


class ActivationStartPositive(SB.ScopeBoot):
    test_real_cmd_run_late_context_surface_and_rollback = None

    def adopt(self, t, url):
        """sale_activation prepare/apply on the disposable Root; returns the applied (Parent-HMAC) activation."""
        self.assertNotEqual(t.root.resolve(), ss.sn.ROOT.resolve())
        for nm in ('price_reader.py', ss.sn.REGISTRY, sa.HMC_INSTALLED,
                   *[f for f in ev.reader.CLOSURE.values() if f != ev.ps.BOUNDS]):
            if not (t.root / nm).is_file():
                (t.root / nm).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ss.sn.ROOT / nm, t.root / nm)
        self.assertEqual(sa._sha(t.root / sa.HMC_INSTALLED), sa._sha(ss.sn.ROOT / sa.HMC_INSTALLED))  # original preimage
        base = t.root.parent / 'activation_private'
        h = tnce.EvidenceTests('test_hold')
        now = t.clock
        h.root, h.base, h.now, h.wallet = t.root, base, now, t.wallet
        h.cfg = n.Config(base / 'pointer.json', base / 'captures', base / 'key', root=t.root)
        h.inv = ev.load(tnce.RAW)['raw']; h.inv['round'] = 4
        h.ctx = {'root': str(t.root.resolve()), 'wallet': t.wallet.address, 'shop_url': url, 'name': T.SHOP,
                 'market': t.market.url}
        rows = [{'seq': i, 'hash': str(i), 'prev': str(i - 1) if i > 1 else None, 'kind': 'settle', 'round': 4, 'ts': now - 10,
                 'data': {'sku': n.SKU, 'amount': 15000, 'grade': 'C', 'warranty_hours': 0, 'shop': 'fixture-peer',
                          'buyer': 'fixture-buyer'}} for i in range(1, 4)]
        h.ledger = {'state': 'ok', 'complete': True, 'error': None, 'gaps': [], 'link_breaks': [], 'conflicts': [],
                    'cursor': 3, 'rows': rows, 'head_hash': '3', 'pages': 1}
        h.stage, h.result = ev.prepare(h.cfg, h.ctx, copy.deepcopy(h.inv), h.ledger, now)
        self.assertEqual(h.result['native_price'], 15000)
        h.calls, h.choice, h.overrides, h.error, h.advance, h.action, h.outer, h.due_change = 0, 'SELECT_P', {}, None, 0, 'reply', {}, 0
        h.require_native_economics = True
        context = {'addresses': {'shop': t.wallet.address}, 'shop_url': url, 'name': T.SHOP, 'market': t.market.url,
                   'tokens': {'shop': 'fixture-token'}}
        model = kit.Model.__new__(kit.Model); model.base = 'https://fixture-desk.invalid/llm/v1'; model.model = 'market'
        model.key = ''; model.ctx = context
        h.svc = types.SimpleNamespace(root=t.root, ctx=context, kit=kit, model=model, clock=lambda: h.now)
        code, value = h.run_model()
        self.assertEqual((code, value.get('outcome')), (200, 'selected_native_p'), value)
        self.assertEqual(h.calls, 1)
        sealed = h.cfg.out_dir / 'sealed' / (value['nonce'] + '.json')
        plan_path, plan = sa.prepare(h.cfg, sealed, h.ctx, h.inv, now, T.I.KEY, 1, base / 'plans')
        actp = sa.apply(plan_path, T.I.KEY, now)
        act = json.loads(actp.read_bytes())
        self.assertEqual(act['price'], 15000)
        self.assertEqual(sa._sha(t.root / sa.HMC_INSTALLED), sa._sha(sa.HMC_CANDIDATE))
        self.assertFalse((t.root / 'hold_maintenance.py').exists())
        # Fresh process, actual launcher import shape (D first on sys.path, Root appended): module + phase API resolve at D.
        d = (t.root / sa.HMC_INSTALLED).parent
        code = ('import sys,json;sys.path.insert(0,%r);sys.path.append(%r);import hold_maintenance as h;'
                'print(json.dumps({"file":h.__file__,"here":str(h.HERE),"api":[callable(getattr(h,n,None)) for n in '
                '("bootstrap_intact","register_phase","original_sdk_do","resolve_sdk_signer")]}))') % (str(d), str(t.root))
        q = subprocess.run([sys.executable, '-I', '-c', code], capture_output=True, text=True, timeout=60)
        self.assertEqual(q.returncode, 0, q.stderr[-400:])
        probe = json.loads(q.stdout.strip().splitlines()[-1])
        self.assertEqual(Path(probe['file']).resolve(), (t.root / sa.HMC_INSTALLED).resolve())
        self.assertEqual(Path(probe['here']).resolve(), d.resolve()); self.assertEqual(probe['api'], [True] * 4)
        price, src = ss.provide_price(t.root, ss.SKU, ss.UNIT, ss.GRADE, now, 'fixture')   # original reader on adopted Root
        self.assertEqual((price, src['proposal_sha256']), (15000, act['price_source']['proposal_sha256']))
        self.adopted = {'plan': plan, 'activation_path': actp}
        return act

    def test_activation_applied_start_sale_duplicate_rollback_ack(self):
        t = T.ParentHoldHTTP('test_actual_installer_http_native_signer_and_rollback'); t.setUp(); t.fixture_db()
        t.app_url = 'http://127.0.0.1:%d/' % S.free_port(); url = t.app_url.rstrip('/')
        act = self.adopt(t, url)                                  # before HOLD install: no Signer patching after install
        approval = t.root.parent / 'sdk_boot_hold.json'; a = chm.make_approval(t.root); a['parent_accepted'] = True
        approval.write_text(json.dumps(a), encoding='utf-8')
        self.assertTrue(chm.install(kit, t.root, approval)['installed']); rec = chm._INSTALL
        self.assertEqual(act['bind'], ss.binding(t.root, t.wallet.address, url, t.market.url, 1))
        ss._wj(t.sd / 'SALE_SERVICE_ACTIVATION.json', act)
        (t.root / 'agent.json').write_text(json.dumps({'persona': 'offline fixture', 'goal': 'no model calls',
            'llm': {'base': 'market'}, 'run_minutes': 1, 'max_steps': 1}), encoding='utf-8')
        args = types.SimpleNamespace(dir=str(t.root), market=t.market.url, owner=None, name=T.SHOP, buyer_only=False,
            with_buyer=False, port=int(url.rsplit(':', 1)[1]), public_url=url, tunnel=False,
            app=S.free_port(), app_tunnel=False, app_host='127.0.0.1')
        stopped, idle = threading.Event(), threading.Event(); errors = []; factory = miniapp.app

        def visible_page(*a_, **kw):
            web = factory(*a_, **kw); web.state.page_seen.set(); return web

        def join(m, role, name, key, public, *a_, **kw):
            self.assertEqual(m.base, t.market.url); m.token[role] = t.token; return {'name': name, 'round': 4}

        class EndBoot(Exception):
            pass

        class Clock:
            def __getattr__(self, key): return getattr(time, key)

            def sleep(self, seconds):
                if seconds == 60:
                    idle.set(); stopped.wait(60); raise EndBoot()
                time.sleep(seconds)

        def run():
            try:
                kit.cmd_run(args)
            except EndBoot:
                pass
            except BaseException as e:
                import traceback
                fr = traceback.extract_tb(e.__traceback__)[-1]
                errors.append(type(e).__name__ + '@' + Path(fr.filename).name + ':' + str(fr.lineno)); idle.set()

        composition = thread = None
        try:
            with patch.object(kit.mk, 'load_key', return_value=t.wallet), patch.object(kit.mk.Market, 'join', join), \
                    patch.object(kit.Model, 'complete', side_effect=AssertionError('live Model forbidden')), \
                    patch.object(kit.Mind, 'loop', lambda m: None), patch.object(kit, 'time', Clock()), \
                    patch.object(miniapp, 'app', visible_page):
                with self.composition(t, args) as composition:
                    thread = threading.Thread(target=run); thread.start()
                    self.assertTrue(idle.wait(30), errors); self.assertEqual(errors, [])
                    card = json.load(urllib.request.urlopen(url + '/.well-known/agent-card.json', timeout=3))
                    prods = card.get('products', [])
                    self.assertEqual(len(prods), 1, card)
                    self.assertIn(str(act['price']), json.dumps(prods)); self.assertIn(S.SKU, json.dumps(prods))
                    self.assertTrue(chm.install_ready(t.root))
                    t.box, t.rt = composition.runtime.box, composition.runtime
                    self.assertEqual(t.rt.activation['activation_id'], act['activation_id'])
                    self.before_sale(t, composition, act, url)   # Scope: trusted_test capability mints nothing
                    funcs = {k: t.box.__dict__[k] for k in ('run', 'call', 'forge', 'handler')}
                    out = {}

                    def exercise():
                        status, answer = t.sale({'sku': S.SKU}); self.assertEqual(status, 200)
                        result = answer['result']; token = S.find(result, 'checkout_jwt'); task = result.get('id')
                        q = S.mk.jwt_payload(token, t.wallet.address)
                        self.assertIsInstance(q, dict, 'checkout absent')
                        self.assertEqual(tuple(q[k] for k in ('unit', 'item', 'price', 'claim', 'shop_url', 'task')),
                                         (S.UNIT, S.SKU, act['price'], 'C', url, task))
                        self.assertTrue(S.sn.verify_cert({'cert': q['cert'], 'unit': S.UNIT, 'sku': S.SKU}, S.SKU, T.SHOP))
                        self.assertLess(q['iat'], act['not_after'])
                        out['signs_after_first'] = len(t.signs)
                        s2, a2 = t.sale({'sku': S.SKU})                  # second buyer task: same single unit
                        out['dup'] = (s2, S.find(a2, 'checkout_jwt'))
                        out['signs_after_dup'] = len(t.signs)
                    t.run_tool(exercise, t.clock)
                    self.assertEqual(out['signs_after_first'], 1)
                    self.assertIsNone(out['dup'][1], 'duplicate sale of the single unit must not mint a JWT')
                    self.assertEqual(out['signs_after_dup'], 1)
                    records = [json.loads(l) for l in (t.sd / 'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()]
                    self.assertEqual(len(records), 1)
                    claim = (t.sd / ('CLAIM_%s.json' % S.UNIT)).read_bytes(); journal = (t.sd / 'SIGN_JOURNAL.jsonl').read_bytes()
                    rc = sa.rollback(act['activation_id'], t.sd, 10.0)          # actual CLI path, other thread = runtime
                    self.assertEqual(rc, 0)
                    ack = json.loads((t.sd / 'REVOCATION_ACK.json').read_text(encoding='utf-8'))
                    self.assertIs(ack['closed'], True); self.assertEqual(ack['obligations_preserved'], 1)
                    self.assertEqual(ack['activation_id'], act['activation_id'])
                    self.assertEqual(t.sale({'sku': S.SKU})[0], 503)
                    card2 = json.load(urllib.request.urlopen(url + '/.well-known/agent-card.json', timeout=3))
                    self.assertEqual(card2.get('products', []), [])
                    self.assertEqual((t.sd / ('CLAIM_%s.json' % S.UNIT)).read_bytes(), claim)
                    self.assertEqual((t.sd / 'SIGN_JOURNAL.jsonl').read_bytes(), journal)
                    self.assertEqual(len(t.signs), 1)
                    self.assertTrue(chm.install_ready(t.root))
                    self.assertTrue(all(t.box.__dict__[k] is fn for k, fn in funcs.items()))
                    stopped.set(); thread.join(10); self.assertFalse(thread.is_alive()); self.assertEqual(errors, [])
        finally:
            stopped.set()
            if thread is not None:
                thread.join(10)
            if composition is not None and getattr(composition, 'runtime', None) is not None:
                sig = composition.runtime.box.ctx['signer']; sig.http.shutdown(); sig.http.server_close()
            chm._rollback(rec); chm._INSTALL = None


if __name__ == '__main__':
    unittest.main()
