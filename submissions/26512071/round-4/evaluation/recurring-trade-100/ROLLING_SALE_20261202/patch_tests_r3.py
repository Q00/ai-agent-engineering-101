from pathlib import Path

HERE = Path(__file__).resolve().parent


def edit(name, pairs):
    p = HERE / name
    s = p.read_text(encoding='utf-8')
    for a, b in pairs:
        assert s.count(a) == 1, (name, a[:80], s.count(a))
        s = s.replace(a, b)
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)
    print('edited', name, len(pairs))


edit('rolling_select.py', [(
'''                           "where i.sku = ? and i.status = 'signed' and o.status = 'confirmed'", (u['sku'],)).fetchall()
    finally:''',
'''                           "where i.sku = ? and i.status = 'signed' and o.status = 'confirmed'", (u['sku'],)).fetchall() \\
            if con.execute("select 1 from sqlite_master where type='table' and name='intents'").fetchone() else []
    finally:''')])

edit('test_rolling_start.py', [
("self.assertIn('offer1_duplicate_sku_or_unit',", "self.assertIn('offer1_duplicate_unit_or_sku_price_mismatch',"),
("import rolling as rl                                # noqa: E402",
 "import rolling as rl                                # noqa: E402\nimport rolling_select as rs                         # noqa: E402"),
("    def prepare(self, t, url, offers_filter=None):", "    def prepare(self, t, url, offers_filter=None, stock=False):"),
('''        fixture_ledger(t.root / chm.DB_REL)
        inv = {'units': [dict(u, cost=7742 if u['kind'] == 'goods' else 5860) for u in t.market.units]}
        held, skipped = rl.held_offers(t.root, inv, {HSKU: '돼지갈비 500g'}, now, t.sd, ss.HELD_KINDS['fixture'])
        self.assertEqual([(o['sku'], o['price'], o['price_source']['floor_credits']) for o in held], [(HSKU, HELD_PRICE, 5860 + 1022)], skipped)
        offers = [clr] + held''',
'''        fixture_ledger(t.root / chm.DB_REL)
        inv = {'units': [dict(u, cost=7742 if u['kind'] == 'goods' else 5860) for u in t.market.units]}
        if stock:                                                   # existing NON-held unit priced by Market AI
            c = sqlite3.connect(t.root / chm.DB_REL); c.execute('delete from batch_hold_receipts'); c.commit(); c.close()
            code, r = rs.select_stock(StockSvc(t, url), HSKU, state=t.root / '.kit/rolling_private', now=now, root=t.root)
            self.assertEqual((code, r['price']), (200, STOCK_PRICE), r)
            sel = rs.load_selection(r['nonce'], state=t.root / '.kit/rolling_private', now=now)
            held, skipped = rl.stock_offers(t.root, inv, {HSKU: sel}, now, t.sd, ss.STOCK_KINDS['fixture'],
                                            {HSKU: '돼지갈비 500g'}, set())
            self.assertEqual([(o['kind'], o['price'], o['price_source']['floor_credits']) for o in held],
                             [('stock', STOCK_PRICE, 5860 + 1022)], skipped)
        else:
            held, skipped = rl.held_offers(t.root, inv, {HSKU: '돼지갈비 500g'}, now, t.sd, ss.HELD_KINDS['fixture'])
            self.assertEqual([(o['sku'], o['price'], o['price_source']['floor_credits']) for o in held], [(HSKU, HELD_PRICE, 5860 + 1022)], skipped)
        offers = [clr] + held'''),
("    def run_flow(self, exercise, offers_filter=None):", "    def run_flow(self, exercise, offers_filter=None, stock=False):"),
("        act = self.prepare(t, url, offers_filter)", "        act = self.prepare(t, url, offers_filter, stock)"),
('''class RollingStart(SB.ScopeBoot):''', '''STOCK_PRICE = 9000


class StockModel:
    def __init__(self):
        self.seen = []

    def complete(self, messages, max_tokens=4000, timeout=180):
        f = json.loads(messages[1]['content'].split(rs.FACTS_MARK, 1)[1]); self.seen.append(f)
        assert messages[0]['content'] == kit.WORLD + '\\n\\n' + kit.FORMAT
        return json.dumps({'action': 'reply', 'args': {'data': {'nonce': f['nonce'], 'input_digest': f['input_digest'],
                           'decision': 'SELECT_PRICE', 'price_credits': STOCK_PRICE, 'sku': f['sku']}}})


def StockSvc(t, url):
    return types.SimpleNamespace(kit=kit, model=StockModel(), ctx={'market': t.market.url, 'tokens': {'shop': t.token},
                                 'addresses': {'shop': t.wallet.address}, 'shop_url': url})


class RollingStart(SB.ScopeBoot):'''),
('''    def test_conversation_buy_named_held_offer(self):''', '''    def test_existing_stock_unit_priced_by_market_ai_and_sold(self):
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

    def test_conversation_buy_named_held_offer(self):'''),
('''    def test_hold_rule(self):''', '''    def test_issuer_first_unit_and_cert_grade(self):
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

    def test_hold_rule(self):'''),
])
