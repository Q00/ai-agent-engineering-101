"""ROLLING_SALE_20261202 end-to-end on a disposable fixture Root with the STAGED sale_native / sale_service /
candidate_hold_maintenance. Two offers in ONE Parent-HMAC v2 activation: the owner-mandate Kleenex (clearance, Market AI
selection 11000) and a HELD unit (real market-signed food cert u-494435d25282 / Gfb75cab6) registered from a fixture
batch_hold_receipts row whose Market AI resale decision is 9900. Real HOLD install, real Scope hook, original cmd_run,
ORIGINAL generic_sku_checkout (v6 via reader STAGING -> registry) -> HTTP signer -> ephemeral JWTs.
Negatives: zero signatures."""
import copy, json, shutil, sqlite3, sys, tempfile, threading, time, types, unittest, urllib.request
from pathlib import Path
from unittest.mock import patch
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rolling_staged_import                        # noqa: E402,F401  (must precede the fixture imports)
OWNED = rolling_staged_import.SALE / 'SALE_ACTIVATION_OPUS_20261201'
sys.path[:0] = [str(OWNED), str(HERE.parent / 'CLEARANCE_KLEENEX_20261201')]
import test_parent_scope_boot as SB                 # noqa: E402
B = SB.B
T, S, ss, chm, kit, miniapp = B.T, B.S, B.ss, B.chm, B.kit, B.miniapp
import clearance as cl                              # noqa: E402
import rolling as rl                                # noqa: E402
import rolling_select as rs                         # noqa: E402

CLR_PRICE, HELD_PRICE = 11000, 9900
HSKU, HUNIT = 'Gfb75cab6', 'u-494435d25282'


def held_unit():
    d = json.loads((S.sn.ROOT / 'demand_supply_records/demand_supply_intent_Gfb75cab6.json').read_text(encoding='utf-8'))
    u = d['result']['units'][0]
    return {k: u[k] for k in ('unit', 'sku', 'grade', 'kind', 'expires_at', 'supplied_at', 'cert')}


class FakeSelect:
    def complete(self, messages, max_tokens=4000, timeout=180):
        f = json.loads(messages[1]['content'].split(cl.FACTS_MARK, 1)[1])
        return json.dumps({'thought': 'x', 'action': 'reply', 'args': {'to': f['nonce'], 'state': 'completed', 'data': {
            'nonce': f['nonce'], 'input_digest': f['input_digest'], 'decision': 'SELECT_PRICE', 'price_credits': CLR_PRICE,
            'unit': cl.UNIT, 'sku': cl.SKU, 'grade': 'C'}}})


def fixture_ledger(db, resale=HELD_PRICE, credits=5860, unit=HUNIT):
    """Minimal ledger tables (fixture only) + ONE confirmed held receipt for the food unit."""
    c = sqlite3.connect(db)
    try:
        c.executescript("""
            drop table if exists batch_units; drop table if exists batch_decisions;
            drop table if exists batch_tx_intents; drop table if exists batch_outcomes;
            delete from batch_hold_receipts;
            create table if not exists batch_units(id integer primary key, credits text, status text, signed_hash text);
            create table if not exists batch_decisions(id integer primary key, decision blob, raw_sha256 text, sku text);
            create table if not exists batch_tx_intents(unit_id integer primary key, value text, total_wei text, status text, signed_hash text);
            create table if not exists batch_outcomes(intent_id integer primary key, status text);""")
        c.execute("insert into batch_units values (7, ?, 'signed', '0xabc')", (str(credits),))
        c.execute("insert into batch_decisions values (3, ?, ?, ?)",
                  (json.dumps({'sku': HSKU, 'resale_credits': resale}), 'd' * 64, HSKU))
        c.execute("insert into batch_tx_intents values (7, ?, ?, 'signed', '0xfixture')", (str(credits * 10**15), str(credits * 10**15 + 1021410000000000000)))  # r11: signed_hash column
        c.execute("insert into batch_outcomes values (7, 'confirmed')")
        facts = {'qid': 'q-fixture', 'unit': unit, 'sku': HSKU, 'grade': 'A', 'cost': credits}
        c.execute("insert into batch_hold_receipts(id, unit_id, decision_id, unit_index, sku, quote_id, tx_hash, state, ready, "
                  "acquisition_mode, facts, facts_sha256, cert, cert_sha256, approval, approval_sha256, catalog_snapshot_sha256, "
                  "recorded) values (11, 7, 3, 1, ?, 'q-fixture', '0xabc', 'held_pending_registration', 0, "
                  "'hold_pending_registration', ?, 'f', ?, 'c', '{}', 'a', 's', 1)",
                  (HSKU, json.dumps(facts), json.dumps({'unit': unit})))
        c.commit()
    finally:
        c.close()


STOCK_PRICE = 9000


class StockModel:
    def __init__(self):
        self.seen = []

    def complete(self, messages, max_tokens=4000, timeout=180):
        f = json.loads(messages[1]['content'].split(rs.FACTS_MARK, 1)[1]); self.seen.append(f)
        assert messages[0]['content'] == kit.WORLD + '\n\n' + kit.FORMAT
        return json.dumps({'action': 'reply', 'args': {'data': {'nonce': f['nonce'], 'input_digest': f['input_digest'],
                           'decision': 'SELECT_PRICE', 'price_credits': STOCK_PRICE, 'sku': f['sku']}}})


def StockSvc(t, url):
    return types.SimpleNamespace(kit=kit, model=StockModel(), ctx={'market': t.market.url, 'tokens': {'shop': t.token},
                                 'addresses': {'shop': t.wallet.address}, 'shop_url': url})


class RollingStart(SB.ScopeBoot):
    test_real_cmd_run_late_context_surface_and_rollback = None

    def prepare(self, t, url, offers_filter=None, stock=False):
        self.assertNotEqual(t.root.resolve(), ss.sn.ROOT.resolve())
        for nm in (cl.REGISTRY, cl.READER_ACTIVATION):
            if not (t.root / nm).is_file():
                (t.root / nm).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ss.sn.ROOT / nm, t.root / nm)
        j = json.loads((t.root / 'demand_checkout_records/Gfb75cab6.json').read_text(encoding='utf-8'))
        j['reservations'] = {}                                     # fixture copy only: fresh journal for the held unit
        (t.root / 'demand_checkout_records/Gfb75cab6.json').write_text(json.dumps(j), encoding='utf-8')
        t.market.units = [u for u in t.market.units if u.get('sku') != HSKU] + [held_unit()]
        H = t.market.http.RequestHandlerClass
        if not getattr(H, 'rolling_catalog', False):          # fixture catalog lists the held SKU too (real market does)
            orig, m = H.do_GET, t.market

            def do_GET(h):
                if h.path.startswith('/api/catalog') and str(h.headers.get('authorization', '')).startswith('Bearer '):
                    data = json.dumps({'items': [{'sku': cl.SKU, 'list_price': 26500}, {'sku': HSKU, 'list_price': 9900}]}).encode()
                    h.send_response(200); h.send_header('content-length', str(len(data))); h.end_headers(); h.wfile.write(data)
                    return
                return orig(h)
            H.do_GET, H.rolling_catalog = do_GET, True
        base = Path(tempfile.mkdtemp(dir='C:/Users/qkrgk/AppData/Local/hermes/cache/scratch'))
        now = t.clock
        mandate = {'schema': 'owner-clearance-mandate-v1', 'sku': cl.SKU, 'unit': cl.UNIT, 'grade': 'C', 'quantity': 1,
                   'min_price_credits': 10000, 'approved_at': now - 60, 'expires_at': now + 86400, 'user_words': 'fixture'}
        mp = base / 'mandate.json'; mp.write_text(json.dumps(mandate), encoding='utf-8')
        svc = types.SimpleNamespace(kit=kit, model=FakeSelect(), ctx={'market': t.market.url, 'tokens': {'shop': t.token},
                                    'addresses': {'shop': t.wallet.address}, 'shop_url': url})
        code, out = cl.select(svc, state=base / 'state', now=now, fetch=False, mandate_path=mp)
        self.assertEqual((code, out['price']), (200, CLR_PRICE), out)
        sel, sel_sha = cl.load_selection(out['nonce'], state=base / 'state', now=now)
        m, msha = cl.load_mandate(mp, now=now)
        clr = rl.clearance_offer(sel, sel_sha, m, msha, mp, ss.CLEARANCE_KINDS['fixture'], ss.PRODUCT_NAME)
        fixture_ledger(t.root / chm.DB_REL)
        inv = {'units': [dict(u, cost=7742 if u['kind'] == 'goods' else 5860) for u in t.market.units]}
        if stock:                                                   # existing NON-held unit priced by Market AI
            c = sqlite3.connect(t.root / chm.DB_REL); c.execute('delete from batch_hold_receipts'); c.commit(); c.close()
            code, r = rs.select_stock(StockSvc(t, url), HSKU, state=t.root / '.kit/rolling_private', now=now, root=t.root)
            self.assertEqual((code, r['price']), (200, STOCK_PRICE), r)
            sel = rs.load_selection(r['nonce'], state=t.root / '.kit/rolling_private', now=now)
            held, skipped = rl.stock_offers(t.root, inv, {HSKU: sel}, now, t.sd, ss.STOCK_KINDS['fixture'],
                                            {HSKU: '돼지갈비 500g'}, set())
            self.assertEqual([(o['kind'], o['price'], o['price_source']['floor_credits']) for o in held],
                             [('stock', STOCK_PRICE, 5860 + rs.GAS_FALLBACK)], skipped)
        else:
            held, skipped = rl.held_offers(t.root, inv, {HSKU: '돼지갈비 500g'}, now, t.sd, ss.HELD_KINDS['fixture'])
            self.assertEqual([(o['sku'], o['price'], o['price_source']['floor_credits']) for o in held], [(HSKU, HELD_PRICE, 5860 + 1022)], skipped)
        offers = [clr] + held
        if offers_filter:
            offers = offers_filter(offers)
        reg, create = rl.documents(t.root, offers, {u['sku']: u['kind'] for u in t.market.units})
        (t.root / rl.REGISTRY).write_text(json.dumps(reg), encoding='utf-8')
        for doc in create.values():
            rl.write_journal(t.root, doc)
        (t.root / cl.READER_ACTIVATION).write_text(json.dumps(cl.staging_activation(t.root)), encoding='utf-8')
        ctx = {'wallet': t.wallet.address, 'shop_url': url, 'market': t.market.url}
        act = rl.build_v2(ss, t.root, offers, ctx, 1, T.I.KEY, now)
        self.assertEqual(ss.validate_activation(act, 'fixture', now), [])
        self.ctx, self.mandate_path, self.base = ctx, mp, base
        return act

    def run_flow(self, exercise, offers_filter=None, stock=False):
        t = T.ParentHoldHTTP('test_actual_installer_http_native_signer_and_rollback'); t.setUp(); t.fixture_db()
        t.app_url = 'http://127.0.0.1:%d/' % S.free_port(); url = t.app_url.rstrip('/')
        act = self.prepare(t, url, offers_filter, stock)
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
                    t.box, t.rt, t.url = comp.runtime.box, comp.runtime, url
                    out['card'] = self.card(url)
                    t.run_tool(lambda: exercise(t, out), t.clock)
                    stopped.set(); th.join(10)
        finally:
            stopped.set()
            if th is not None:
                th.join(10)
            if comp is not None and getattr(comp, 'runtime', None) is not None:
                sig = comp.runtime.box.ctx['signer']; sig.http.shutdown(); sig.http.server_close()
            chm._rollback(rec); chm._INSTALL = None
        return t, act, out

    @staticmethod
    def card(url):
        c = json.load(urllib.request.urlopen(url + '/.well-known/agent-card.json', timeout=3))
        return {'products': [(p['sku'], p['unit'], p['price']) for p in c.get('products', [])],
                'available': c.get('available'), 'maintenance': c.get('maintenance'), 'description': c.get('description'),
                'skill_enum': [((s.get('inputSchema') or {}).get('properties') or {}).get('sku', {}).get('enum')
                               for s in c.get('skills') or [] if s.get('id') == ss.SERVICE_TOOL]}

    def jwt(self, t, resp):
        tok = S.find(resp, 'checkout_jwt')
        return S.mk.jwt_payload(tok, t.wallet.address) if tok else None

    # ---------------------------------------------------------------- positives
    def test_two_offers_card_and_both_sales(self):
        def ex(t, out):
            out['h1'] = t.post({'sku': HSKU}); out['s1'] = len(t.signs)
            out['h2'] = t.post({'sku': HSKU}); out['s2'] = len(t.signs)
            out['k1'] = t.post({'sku': cl.SKU}); out['s3'] = len(t.signs)
            out['card_after'] = self.card(t.url)
        t, act, out = self.run_flow(ex)
        self.assertEqual(out['card']['products'], [(cl.SKU, cl.UNIT, CLR_PRICE), (HSKU, HUNIT, HELD_PRICE)])
        self.assertEqual((out['card']['available'], out['card']['maintenance']), (True, False))
        self.assertIn('돼지갈비 500g', out['card']['description']); self.assertIn('%s크레딧' % format(HELD_PRICE, ','), out['card']['description'])  # r8 card pitch format
        self.assertEqual(out['card']['skill_enum'], [[cl.SKU, HSKU]])
        q = self.jwt(t, out['h1'][1])
        self.assertIsNotNone(q, json.dumps(out['h1'], ensure_ascii=False)[:1500] + ' refusals=' + str(t.rt.refusals))
        self.assertEqual((q['unit'], q['item'], q['price'], q['claim']), (HUNIT, HSKU, HELD_PRICE, 'A'), out['h1'])
        self.assertTrue(S.sn.verify_cert({'cert': q['cert'], 'unit': HUNIT, 'sku': HSKU}, HSKU, T.SHOP))
        self.assertEqual((out['s1'], out['s2']), (1, 1)); self.assertIsNone(self.jwt(t, out['h2'][1]))
        k = self.jwt(t, out['k1'][1])
        self.assertEqual((k['unit'], k['item'], k['price'], k['claim']), (cl.UNIT, cl.SKU, CLR_PRICE, 'C'), out['k1'])
        self.assertEqual(out['s3'], 2)
        self.assertEqual(out['card_after']['products'], [])          # both units now obligated: never re-advertised
        rec = [json.loads(l) for l in (t.sd / 'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(r['sku'], r['price'], r['cost']['kind']) for r in rec],
                         [(HSKU, HELD_PRICE, 'held_market_resale'), (cl.SKU, CLR_PRICE, 'owner_clearance_below_cost')])
        self.assertEqual(rec[0]['cost']['acquisition_plus_gas_bound'], 6882)

    def test_successor_activation_adopted_without_restart(self):
        def ex(t, out):
            held_only = [o for o in t.rt.activation['offers'] if o['kind'] == 'held']
            new = rl.build_v2(ss, t.root, held_only, self.ctx, 1, T.I.KEY, t.clock + 5)
            ss._wj(t.sd / 'SALE_SERVICE_ACTIVATION.json', new)
            out['card2'] = self.card(t.url); out['aid'] = (t.rt.activation['activation_id'], new['activation_id'])
            out['k'] = t.post({'sku': cl.SKU}); out['sk'] = len(t.signs)
            out['h'] = t.post({'sku': HSKU}); out['sh'] = len(t.signs)
            older = rl.build_v2(ss, t.root, held_only, self.ctx, 1, T.I.KEY, t.clock - 5)   # older: never adopted
            ss._wj(t.sd / 'SALE_SERVICE_ACTIVATION.json', older)
            out['after_older'] = t.post({'sku': HSKU})[0]
        t, act, out = self.run_flow(ex)
        self.assertEqual(out['card2']['products'], [(HSKU, HUNIT, HELD_PRICE)])
        self.assertEqual(out['aid'][0], out['aid'][1])
        self.assertIsNone(self.jwt(t, out['k'][1])); self.assertEqual(out['sk'], 0)
        self.assertEqual(self.jwt(t, out['h'][1])['price'], HELD_PRICE); self.assertEqual(out['sh'], 1)
        self.assertEqual(out['after_older'], 503)                    # replaced by an older doc => sticky close

    def test_empty_offers_keep_phase_open_then_new_unit_listed(self):
        def ex(t, out):
            held = [o for o in t.rt.activation['offers'] if o['kind'] == 'held']
            ss._wj(t.sd / 'SALE_SERVICE_ACTIVATION.json', rl.build_v2(ss, t.root, [], self.ctx, 1, T.I.KEY, t.clock + 5))
            out['empty'] = self.card(t.url); out['open'] = t.rt.is_open()
            out['k'] = t.post({'sku': cl.SKU}); out['sk'] = len(t.signs)
            ss._wj(t.sd / 'SALE_SERVICE_ACTIVATION.json', rl.build_v2(ss, t.root, held, self.ctx, 1, T.I.KEY, t.clock + 10))
            out['relisted'] = self.card(t.url)
            out['h'] = t.post({'sku': HSKU}); out['sh'] = len(t.signs)
        t, act, out = self.run_flow(ex)
        self.assertEqual((out['empty']['products'], out['open']), ([], True))
        self.assertNotEqual(out['empty']['maintenance'], False)          # nothing listed: card does not claim a sale
        self.assertIsNone(self.jwt(t, out['k'][1])); self.assertEqual(out['sk'], 0)
        self.assertEqual(out['relisted']['products'], [(HSKU, HUNIT, HELD_PRICE)])
        self.assertEqual(self.jwt(t, out['h'][1])['price'], HELD_PRICE); self.assertEqual(out['sh'], 1)

    def test_existing_stock_unit_priced_by_market_ai_and_sold(self):
        def ex(t, out):
            out['s1'] = t.post({'sku': HSKU}); out['n1'] = len(t.signs)
        t, act, out = self.run_flow(ex, stock=True)
        self.assertIn((HSKU, HUNIT, STOCK_PRICE), out['card']['products'])
        q = self.jwt(t, out['s1'][1])
        self.assertIsNotNone(q, out['s1'])
        self.assertEqual((q['unit'], q['item'], q['price']), (HUNIT, HSKU, STOCK_PRICE)); self.assertEqual(out['n1'], 1)
        rec = [json.loads(l) for l in (t.sd / 'SERVER_CAP_RECORD.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(r['price'], r['cost']['kind']) for r in rec], [(STOCK_PRICE, 'stock_market_select')])

    def test_negative_stock_selection_tampered_zero_sign(self):
        def ex(t, out):
            src = [o for o in t.rt.activation['offers'] if o['kind'] == 'stock'][0]['price_source']
            p = t.root / '.kit/rolling_private/sealed' / (src['selection_nonce'] + '.json')
            x = json.loads(p.read_text(encoding='utf-8')); x['note'] = 'tamper'
            p.chmod(0o600); p.write_text(json.dumps(x), encoding='utf-8')
            out['s'] = t.post({'sku': HSKU}); out['n'] = len(t.signs)
        t, act, out = self.run_flow(ex, stock=True)
        self.assertEqual(out['n'], 0); self.assertIn('stock_selection_binding', json.dumps(out['s'][1]))

    def test_conversation_buy_named_held_offer(self):
        class Conv:
            def __init__(self):
                self.seen = []

            def complete(self, messages, max_tokens=4000, timeout=180):
                self.seen.append(json.loads(messages[1]['content'].split('FACTS_JSON:', 1)[1]))
                return json.dumps({'action': 'reply', 'args': {'text': '돼지갈비로 드릴게요.',
                                                               'data': {'intent': 'BUY_THIS_UNIT', 'sku': HSKU}}}, ensure_ascii=False)
        m = Conv()

        def ex(t, out):
            t.rt.model = m
            out['b'] = t.post('돼지갈비 살게요'); out['s'] = len(t.signs)
        t, act, out = self.run_flow(ex)
        q = self.jwt(t, out['b'][1])
        self.assertEqual((q['item'], q['price']), (HSKU, HELD_PRICE)); self.assertEqual(out['s'], 1)
        self.assertEqual(sorted(o['sku'] for o in m.seen[0]['offers']), sorted([cl.SKU, HSKU]))
        self.assertIn('돼지갈비로 드릴게요', json.dumps(out['b'][1], ensure_ascii=False))

    # ---------------------------------------------------------------- negatives (zero signatures)
    def test_negative_held_receipt_removed_zero_sign(self):
        def ex(t, out):
            c = sqlite3.connect(t.root / chm.DB_REL); c.execute('delete from batch_hold_receipts'); c.commit(); c.close()
            out['h'] = t.post({'sku': HSKU}); out['k'] = t.post({'sku': cl.SKU}); out['s'] = len(t.signs)
        t, act, out = self.run_flow(ex)
        self.assertEqual(out['s'], 0)
        self.assertIsNone(self.jwt(t, out['h'][1]) if isinstance(out['h'][1], dict) else None)

    def test_negative_registry_price_changed_zero_sign(self):
        def ex(t, out):
            reg = json.loads((t.root / rl.REGISTRY).read_text(encoding='utf-8'))
            reg['checkout_registry'][HSKU]['price_credits'] = HELD_PRICE + 1
            (t.root / rl.REGISTRY).write_text(json.dumps(reg), encoding='utf-8')
            out['h'] = t.post({'sku': HSKU}); out['s'] = len(t.signs)
        t, act, out = self.run_flow(ex)
        self.assertEqual(out['s'], 0); self.assertIsNone(self.jwt(t, out['h'][1]))
        self.assertIn('held_reader_or_registry_disagrees', json.dumps(out['h'][1]))

    def test_negative_decision_price_changed_zero_sign(self):
        def ex(t, out):
            c = sqlite3.connect(t.root / chm.DB_REL)
            c.execute("update batch_decisions set decision = ?", (json.dumps({'sku': HSKU, 'resale_credits': 8000}),)); c.commit(); c.close()
            out['h'] = t.post({'sku': HSKU}); out['s'] = len(t.signs)
        t, act, out = self.run_flow(ex)
        self.assertEqual(out['s'], 0); self.assertIn('held_receipt_binding', json.dumps(out['h'][1]))


class Validation(unittest.TestCase):
    NOW = 2000000000

    def held(self, **kw):
        o = {'kind': 'held', 'sku': HSKU, 'unit': HUNIT, 'grade': 'A', 'price': 9900, 'name': 'x',
             'price_source': {'kind': 'FIXTURE_held_market_resale', 'receipt_id': 1, 'unit_id': 1, 'decision_raw_sha256': 'd' * 64,
                              'resale_credits': 9900, 'acquisition_credits': 5860, 'goods_credits': 5860, 'gas_credits': 1022,
                              'floor_credits': 6882,
                              'registry_price': 9900, 'consumer': 'c'}}
        o.update(kw)
        return o

    def act(self, offers, **kw):
        a = {'schema': ss.SCHEMA_V2, 'activation_id': 'r' * 20, 'shop_url': 'https://x', 'created_at': self.NOW,
             'not_after': self.NOW + 3600, 'offers': offers, 'bind': {}}
        a.update(kw)
        return a

    def test_valid_and_invalid(self):
        self.assertEqual(ss.validate_activation(self.act([self.held()]), 'fixture', self.NOW), [])
        self.assertIn('held_kind_mode_mismatch' if False else 'offer0_held_price_source_binding',
                      ss.validate_activation(self.act([self.held()]), 'production', self.NOW))
        low = self.held(price=7000, price_source=dict(self.held()['price_source'], resale_credits=7000, registry_price=7000))
        self.assertIn('offer0_held_price_not_above_acquisition', ss.validate_activation(self.act([low]), 'fixture', self.NOW))
        bad_floor = self.held(price_source=dict(self.held()['price_source'], floor_credits=1))
        self.assertIn('offer0_held_price_source_binding', ss.validate_activation(self.act([bad_floor]), 'fixture', self.NOW))
        self.assertIn('offer1_duplicate_unit_or_sku_price_mismatch', ss.validate_activation(self.act([self.held(), self.held()]), 'fixture', self.NOW))
        self.assertIn('ttl', ss.validate_activation(self.act([self.held()], not_after=self.NOW + 21601), 'fixture', self.NOW))
        self.assertEqual(ss.validate_activation(self.act([]), 'fixture', self.NOW), [])          # empty: phase open, nothing listed
        self.assertIn('offers', ss.validate_activation(self.act([self.held()] * 21), 'fixture', self.NOW))
        self.assertIn('offer0_kind', ss.validate_activation(self.act([self.held(kind='free')]), 'fixture', self.NOW))
        self.assertIn('offer0_shape', ss.validate_activation(self.act([dict(self.held(), extra=1)]), 'fixture', self.NOW))

    def test_issuer_first_unit_and_cert_grade(self):
        d = Path(tempfile.mkdtemp()); (d / Path(rl.REGISTRY).parent).mkdir(parents=True)
        (d / rl.REGISTRY).write_text(json.dumps({'checkout_registry': {'G00000001': {'kind': 'goods'}}}), encoding='utf-8')

        def u(unit, shop='kimchyoungman', grade='C', exp=None):
            return {'sku': 'G00000001', 'unit': unit, 'grade': grade, 'kind': 'goods', 'expires_at': exp,
                    'cert': {'cert': {'unit': unit, 'sku': 'G00000001', 'shop': shop}, 'sig': 's'}}
        inv = {'units': [u('u-a', shop='other'), u('u-b'), u('u-c')]}
        self.assertEqual(ss.sn.issuer_first_unit(d, inv, 'G00000001', 'kimchyoungman', self.NOW), 'u-b')
        inv = {'units': [u('u-x', grade=None), u('u-c'), u('u-b')]}
        self.assertEqual(ss.sn.issuer_first_unit(d, inv, 'G00000001', 'kimchyoungman', self.NOW), 'u-c')
        self.assertIsNone(ss.sn.issuer_first_unit(d, {'units': [u('u-f', exp=5)]}, 'G00000001', 'kimchyoungman', self.NOW))
        g = lambda cert, inv_: ss.sn.cert_grade_consistent({'grade': inv_, 'cert': {'cert': {'kind': 'goods', 'grade': cert}}})
        self.assertTrue(g('A', 'C')); self.assertTrue(g('C', 'C')); self.assertFalse(g('C', 'A')); self.assertFalse(g(None, 'C'))

    def test_multi_unit_same_sku_validation(self):
        a, b = self.held(), self.held(unit='u-second')
        self.assertEqual(ss.validate_activation(self.act([a, b]), 'fixture', self.NOW), [])
        c = self.held(unit='u-third', price=9800, price_source=dict(self.held()['price_source'], resale_credits=9800, registry_price=9800))
        self.assertIn('offer1_duplicate_unit_or_sku_price_mismatch', ss.validate_activation(self.act([a, c]), 'fixture', self.NOW))

    def test_hold_rule(self):
        class RT:
            def __init__(s, root, offers): s.root, s.activation = root, {'schema': ss.SCHEMA_V2, 'offers': offers}
        d = Path(tempfile.mkdtemp()); (d / '.kit').mkdir()
        live = ss.sn.ROOT / chm.DB_REL
        c = sqlite3.connect(live.as_uri() + '?mode=ro', uri=True)
        ddl = c.execute("select sql from sqlite_master where name='batch_hold_receipts'").fetchone()[0]; c.close()
        c = sqlite3.connect(d / chm.DB_REL); c.execute(ddl); c.commit(); c.close()
        fixture_ledger(d / chm.DB_REL)
        self.assertFalse(chm.phase_unit_problem(RT(d, [{'kind': 'held', 'unit': HUNIT}, {'kind': 'clearance', 'unit': cl.UNIT}])))
        self.assertTrue(chm.phase_unit_problem(RT(d, [{'kind': 'clearance', 'unit': HUNIT}])))   # held unit sold as non-held
        self.assertTrue(chm.phase_unit_problem(RT(d, [{'kind': 'held', 'unit': cl.UNIT}])))      # unregistered held claim
        self.assertTrue(chm.phase_unit_problem(RT(Path(tempfile.mkdtemp()), [{'kind': 'held', 'unit': HUNIT}])))  # unreadable


if __name__ == '__main__':
    unittest.main()
