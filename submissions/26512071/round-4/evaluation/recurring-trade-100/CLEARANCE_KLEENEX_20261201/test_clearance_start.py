"""Owner-clearance end-to-end on a disposable fixture Root, using the STAGED sale_native/sale_service:
mandate (fixture) -> clearance.select with a fake Model (SELECT_PRICE 11000) over the fixture market inventory ->
Parent documents (registry price + reader STAGING) -> Parent-HMAC clearance activation -> real HOLD install -> real Scope
hook + runtime wrappers -> original cmd_run -> card shows 11000 -> A2A sale -> ORIGINAL generic_sku_checkout (v6 via
original reader STAGING -> registry) -> HTTP signer -> ephemeral JWT price 11000 -> duplicate 0 sign -> rollback ACK.
Negatives (zero signatures): reader active, registry != activation, mandate altered, mandate expired, below floor."""
import copy, json, shutil, sys, tempfile, threading, time, types, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import staged_import                                # noqa: E402,F401  (must precede the fixture imports)
OWNED = staged_import.SALE / 'SALE_ACTIVATION_OPUS_20261201'
sys.path[:0] = [str(OWNED)]
import test_parent_scope_boot as SB                 # noqa: E402
B = SB.B
T, S, ss, chm, kit, miniapp = B.T, B.S, B.ss, B.chm, B.kit, B.miniapp
import clearance as cl                              # noqa: E402

PRICE = 11000


class FakeModel:
    def __init__(self, decision='SELECT_PRICE', price=PRICE):
        self.decision, self.price, self.calls = decision, price, 0

    def complete(self, messages, max_tokens=4000, timeout=180):
        self.calls += 1
        f = json.loads(messages[1]['content'].split(cl.FACTS_MARK, 1)[1])
        assert messages[0]['content'] == kit.WORLD + '\n\n' + kit.FORMAT
        return json.dumps({'thought': 'x', 'action': 'reply', 'args': {'to': f['nonce'], 'state': 'completed', 'data': {
            'nonce': f['nonce'], 'input_digest': f['input_digest'], 'decision': self.decision,
            'price_credits': self.price if self.decision == 'SELECT_PRICE' else None, 'unit': cl.UNIT, 'sku': cl.SKU, 'grade': 'C'}}})


class ClearanceStart(SB.ScopeBoot):
    test_real_cmd_run_late_context_surface_and_rollback = None

    def prepare(self, t, url, mutate=None):
        self.assertNotEqual(t.root.resolve(), ss.sn.ROOT.resolve())
        for nm in (cl.REGISTRY, cl.READER_ACTIVATION):
            if not (t.root / nm).is_file():
                (t.root / nm).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ss.sn.ROOT / nm, t.root / nm)
        base = Path(tempfile.mkdtemp(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch'))
        now = t.clock
        mandate = {'schema': 'owner-clearance-mandate-v1', 'sku': cl.SKU, 'unit': cl.UNIT, 'grade': 'C', 'quantity': 1,
                   'min_price_credits': 10000, 'approved_at': now - 60, 'expires_at': now + 86400, 'user_words': 'fixture'}
        mp = base / 'mandate.json'; mp.write_text(json.dumps(mandate), encoding='utf-8')
        svc = types.SimpleNamespace(kit=kit, model=FakeModel(),
                                    ctx={'market': t.market.url, 'tokens': {'shop': t.token}, 'addresses': {'shop': t.wallet.address}, 'shop_url': url})
        code, out = cl.select(svc, state=base / 'state', now=now, fetch=False, mandate_path=mp)
        self.assertEqual((code, out['outcome'], out['price']), (200, 'selected', PRICE), out)
        sel, sel_sha = cl.load_selection(out['nonce'], state=base / 'state', now=now)
        (t.root / cl.REGISTRY).write_text(json.dumps(cl.registry_with_price(t.root, PRICE)), encoding='utf-8')
        (t.root / cl.READER_ACTIVATION).write_text(json.dumps(cl.staging_activation(t.root)), encoding='utf-8')
        pf = ss.sn.price_facts(t.root, cl.SKU, cl.UNIT, 'C', now)
        self.assertEqual((pf['reader_mode'], pf['registry_price']), ('staging', PRICE))
        m, msha = cl.load_mandate(mp, now=now)
        act = cl.build_activation(ss, t.root, sel, sel_sha, m, msha, mp, 'fixture', T.I.KEY, 1, now)
        self.assertEqual(ss.validate_activation(act, 'fixture', now), [])
        self.mandate_path, self.base = mp, base
        return act

    def run_flow(self, mutate_before_sale=None, expect_sale=True, exercise=None):
        t = T.ParentHoldHTTP('test_actual_installer_http_native_signer_and_rollback'); t.setUp(); t.fixture_db()
        t.app_url = 'http://127.0.0.1:%d/' % S.free_port(); url = t.app_url.rstrip('/')
        act = self.prepare(t, url)
        approval = t.root.parent / 'sdk_boot_hold.json'; a = chm.make_approval(t.root); a['parent_accepted'] = True
        approval.write_text(json.dumps(a), encoding='utf-8')
        self.assertTrue(chm.install(kit, t.root, approval)['installed']); rec = chm._INSTALL
        ss._wj(t.sd / 'SALE_SERVICE_ACTIVATION.json', act)
        (t.root / 'agent.json').write_text(json.dumps({'persona': 'f', 'goal': 'no model', 'llm': {'base': 'market'},
                                                       'run_minutes': 1, 'max_steps': 1}), encoding='utf-8')
        args = types.SimpleNamespace(dir=str(t.root), market=t.market.url, owner=None, name=T.SHOP, buyer_only=False,
                                     with_buyer=False, port=int(url.rsplit(':', 1)[1]), public_url=url, tunnel=False,
                                     app=S.free_port(), app_tunnel=False, app_host='127.0.0.1')
        stopped, idle, errors, factory = threading.Event(), threading.Event(), [], miniapp.app

        def visible(*a_, **kw):
            w = factory(*a_, **kw); w.state.page_seen.set(); return w

        def join(m, role, name, key, public, *a_, **kw):
            m.token[role] = t.token; return {'name': name, 'round': 4}

        class End(Exception):
            pass

        class Clock:
            def __getattr__(self, k): return getattr(time, k)

            def sleep(self, s):
                if s == 60:
                    idle.set(); stopped.wait(60); raise End()
                time.sleep(s)

        def run():
            try:
                kit.cmd_run(args)
            except End:
                pass
            except BaseException as e:
                errors.append(type(e).__name__ + ':' + str(e)[:80]); idle.set()
        comp = th = None
        out = {}
        try:
            with patch.object(kit.mk, 'load_key', return_value=t.wallet), patch.object(kit.mk.Market, 'join', join), \
                    patch.object(kit.Model, 'complete', side_effect=AssertionError('live Model forbidden')), \
                    patch.object(kit.Mind, 'loop', lambda m: None), patch.object(kit, 'time', Clock()), \
                    patch.object(miniapp, 'app', visible):
                with self.composition(t, args) as comp:
                    th = threading.Thread(target=run); th.start()
                    self.assertTrue(idle.wait(30), errors); self.assertEqual(errors, [])
                    card = json.load(urllib.request.urlopen(url + '/.well-known/agent-card.json', timeout=3))
                    out['card'] = card.get('products', [])
                    out['card_full'] = {k: card.get(k) for k in ('description', 'available', 'maintenance')}
                    t.box, t.rt = comp.runtime.box, comp.runtime
                    if exercise is not None:
                        t.run_tool(lambda: exercise(t, out), t.clock)
                        stopped.set(); th.join(10)
                        return t, act, out
                    if expect_sale and mutate_before_sale is None:
                        out['text_reply'] = json.dumps(t.post('크리넥스 사고 싶어요'), ensure_ascii=False)
                    if mutate_before_sale:
                        mutate_before_sale(t)

                    def ex():
                        st1, a1 = t.sale({'sku': S.SKU}); out['first'] = (st1, a1)
                        out['signs1'] = len(t.signs)
                        if expect_sale:
                            st2, a2 = t.sale({'sku': S.SKU}); out['dup'] = S.find(a2, 'checkout_jwt'); out['signs2'] = len(t.signs)
                    t.run_tool(ex, t.clock)
                    if expect_sale:
                        rc = ss.main(['rollback', '--activation-id', act['activation_id'], '--state-dir', str(t.sd), '--wait', '10'])
                        out['rollback_rc'] = rc
                        out['after'] = t.sale({'sku': S.SKU})[0]
                    stopped.set(); th.join(10)
        finally:
            stopped.set()
            if th is not None:
                th.join(10)
            if comp is not None and getattr(comp, 'runtime', None) is not None:
                sig = comp.runtime.box.ctx['signer']; sig.http.shutdown(); sig.http.server_close()
            chm._rollback(rec); chm._INSTALL = None
        return t, act, out

    def test_clearance_positive_sale_at_selected_price(self):
        t, act, out = self.run_flow()
        self.assertEqual([(p['sku'], p['price']) for p in out['card']], [(S.SKU, PRICE)])
        cf = out['card_full']
        self.assertEqual((cf['available'], cf['maintenance']), (True, False), cf)
        self.assertIn('%d credits' % PRICE, cf['description']); self.assertNotIn('작업 중', cf['description'])
        self.assertIn('살게요', out['text_reply']); self.assertIn('%d credits' % PRICE, out['text_reply'])
        st1, a1 = out['first']; self.assertEqual(st1, 200, a1)
        token = S.find(a1['result'], 'checkout_jwt'); q = S.mk.jwt_payload(token, t.wallet.address)
        self.assertIsInstance(q, dict, a1)
        self.assertEqual((q['unit'], q['item'], q['price'], q['claim']), (S.UNIT, S.SKU, PRICE, 'C'))
        self.assertTrue(S.sn.verify_cert({'cert': q['cert'], 'unit': S.UNIT, 'sku': S.SKU}, S.SKU, T.SHOP))
        self.assertEqual(out['signs1'], 1); self.assertIsNone(out['dup']); self.assertEqual(out['signs2'], 1)
        rec = [json.loads(l) for l in (t.sd / 'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(r['price'], r['cost']['kind']) for r in rec], [(PRICE, 'owner_clearance_below_cost')])
        self.assertEqual(out['rollback_rc'], 0); self.assertEqual(out['after'], 503)

    class ConvModel:
        def __init__(self, plan):
            self.plan, self.calls, self.seen = list(plan), 0, []

        def complete(self, messages, max_tokens=4000, timeout=180):
            self.calls += 1; self.seen.append(messages)
            assert messages[0]['content'] == kit.WORLD + '\n\n' + kit.FORMAT
            step = self.plan.pop(0)
            if isinstance(step, Exception):
                raise step
            if step == 'garbage':
                return 'not json'
            intent, text = step
            return json.dumps({'thought': 't', 'action': 'reply', 'args': {'text': text, 'data': {'intent': intent}}}, ensure_ascii=False)

    def test_conversation_question_then_buy(self):
        m = self.ConvModel([('OTHER', '네, 크리넥스 C등급 1개 11000 credits에 있어요.'),
                            ('BUY_THIS_UNIT', '좋아요, 바로 결제서를 드릴게요.')])

        def ex(t, out):
            t.rt.model = m
            out['q'] = t.post('크리넥스 있어요? 얼마예요?'); out['signs_q'] = len(t.signs)
            out['b'] = t.post('그럼 살게요'); out['signs_b'] = len(t.signs)
        t, act, out = self.run_flow(exercise=ex)
        out['q'], out['b'] = out['q'][1], out['b'][1]
        q = json.dumps(out['q'], ensure_ascii=False)
        self.assertIn('11000 credits에 있어요', q); self.assertEqual(out['signs_q'], 0)
        self.assertIsNone(S.find(out['q'], 'checkout_jwt'))
        token = S.find(out['b'], 'checkout_jwt'); self.assertIsNotNone(token, out['b'])
        p = S.mk.jwt_payload(token, t.wallet.address)
        self.assertEqual((p['price'], p['unit'], p['claim']), (PRICE, S.UNIT, 'C')); self.assertEqual(out['signs_b'], 1)
        b = json.dumps(out['b'], ensure_ascii=False); self.assertIn('결제서를 드립니다', b); self.assertIn('좋아요', b)
        facts = json.loads(m.seen[1][1]['content'].split('FACTS_JSON:', 1)[1])
        self.assertEqual(facts['offers'][0]['price_credits'], PRICE); self.assertEqual(facts['customer_text'], '그럼 살게요')   # ROLLING: offers list
        log = [json.loads(l) for l in (t.sd / 'CONVERSE_LOG.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([r['intent'] for r in log], ['OTHER', 'BUY_THIS_UNIT'])

    def test_conversation_model_failure_falls_back_zero_sign(self):
        m = self.ConvModel([RuntimeError('timeout'), 'garbage', ('MAYBE', 'x')])

        def ex(t, out):
            t.rt.model = m
            out['r'] = [t.post('살게요')[1] for _ in range(3)]; out['signs'] = len(t.signs)
        t, act, out = self.run_flow(exercise=ex)
        self.assertEqual(out['signs'], 0)
        for r in out['r']:
            s = json.dumps(r, ensure_ascii=False); self.assertIn('살게요', s); self.assertIsNone(S.find(r, 'checkout_jwt'))
        self.assertFalse((t.sd / ('CLAIM_%s.json' % S.UNIT)).exists())

    def _negative(self, mutate):
        t, act, out = self.run_flow(mutate_before_sale=mutate, expect_sale=False)
        st1, a1 = out['first']
        self.assertIsNone(S.find(a1, 'checkout_jwt') if isinstance(a1, dict) else None)
        self.assertEqual(out['signs1'], 0)
        return a1

    def test_negative_reader_active_zero_sign(self):
        def m(t):
            a = json.loads((t.root / cl.READER_ACTIVATION).read_text()); a.update(accepted=True, generation_only=False)
            (t.root / cl.READER_ACTIVATION).write_text(json.dumps(a))
        self._negative(m)

    def test_negative_registry_price_changed_zero_sign(self):
        def m(t):
            (t.root / cl.REGISTRY).write_text(json.dumps(cl.registry_with_price(t.root, PRICE - 1)))
        self._negative(m)

    def test_negative_mandate_altered_zero_sign(self):
        def m(t):
            x = json.loads(self.mandate_path.read_text()); x['min_price_credits'] = 1; self.mandate_path.write_text(json.dumps(x))
        self._negative(m)

    def test_negative_mandate_expired_zero_sign(self):
        def m(t):
            type(t).clock = t.clock + 86400 + 1
        try:
            self._negative(m)
        finally:
            pass

    def test_activation_below_floor_or_wrong_kind_invalid(self):
        now = 2000000000
        a = {'schema': ss.SCHEMA, 'sku': cl.SKU, 'unit': cl.UNIT, 'grade': 'C', 'activation_id': 'x' * 20, 'price': 9999,
             'shop_url': 'https://x', 'created_at': now, 'not_after': now + 600,
             'price_source': {'kind': 'FIXTURE_owner_clearance', 'mandate_path': 'm', 'mandate_sha256': '0' * 64, 'floor': 10000,
                              'mandate_expires_at': now + 900, 'selection_sha256': '0' * 64, 'registry_price': 9999}}
        self.assertIn('clearance_price_source_binding', ss.validate_activation(a, 'fixture', now))
        b = dict(a, price=11000, price_source=dict(a['price_source'], registry_price=11000))
        self.assertEqual(ss.validate_activation(b, 'fixture', now), [])
        self.assertIn('clearance_kind_mode_mismatch', ss.validate_activation(b, 'production', now))
        c = dict(b, not_after=now + 21601, price_source=dict(b['price_source'], mandate_expires_at=now + 86400))
        self.assertIn('ttl', ss.validate_activation(c, 'fixture', now))
        d = dict(b, not_after=now + 1000)
        self.assertIn('ttl_beyond_mandate', ss.validate_activation(d, 'fixture', now))

    def test_selection_hold_and_out_of_range_rejected(self):
        t = T.ParentHoldHTTP('test_actual_installer_http_native_signer_and_rollback'); t.setUp()
        base = Path(tempfile.mkdtemp(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch')); now = t.clock
        mp = base / 'm.json'; mp.write_text(json.dumps({'schema': 'owner-clearance-mandate-v1', 'sku': cl.SKU, 'unit': cl.UNIT,
            'grade': 'C', 'quantity': 1, 'min_price_credits': 10000, 'expires_at': now + 86400}), encoding='utf-8')
        mk = lambda model: types.SimpleNamespace(kit=kit, model=model, ctx={'market': t.market.url, 'tokens': {'shop': t.token},
                                                                          'addresses': {'shop': t.wallet.address}, 'shop_url': 'https://x'})
        self.assertEqual(cl.select(mk(FakeModel('HOLD')), state=base / 's', now=now, fetch=False, mandate_path=mp)[1]['outcome'], 'hold')
        c, o = cl.select(mk(FakeModel(price=9999)), state=base / 's', now=now, fetch=False, mandate_path=mp)
        self.assertEqual((c, o['reason']), (422, 'price_outside_mandate'))
        c, o = cl.select(mk(FakeModel(price=26501)), state=base / 's', now=now, fetch=False, mandate_path=mp)
        self.assertEqual((c, o['reason']), (422, 'price_outside_mandate'))
        with self.assertRaises(ValueError):
            cl.load_selection(o['nonce'], state=base / 's', now=now)


if __name__ == '__main__':
    unittest.main()
