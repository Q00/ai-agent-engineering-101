"""ROLLING_SALE r5 (owner chat 2026-12-02 "Yes, reprice"): STAGED sale_service / rolling / rolling_select.
A held unit re-priced by a sealed held-mode Market AI selection: activation validation, fresh held_terms gate,
offer builder fallbacks, held floor. Fixture Root only; live files never written."""
import hashlib, json, sqlite3, sys, tempfile, time, unittest
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_rolling_start as TR                     # noqa: E402  (installs the staged modules first)
ss, rl, rs, chm = TR.ss, TR.rl, TR.rs, TR.chm
HSKU, HUNIT = TR.HSKU, TR.HUNIT
FLOOR = 5860 + 1022


def fixture_root():
    d = Path(tempfile.mkdtemp(prefix='r5_')); (d / '.kit').mkdir()
    live = ss.sn.ROOT / chm.DB_REL
    c = sqlite3.connect(live.as_uri() + '?mode=ro', uri=True)
    ddl = c.execute("select sql from sqlite_master where name='batch_hold_receipts'").fetchone()[0]; c.close()
    c = sqlite3.connect(d / chm.DB_REL); c.execute(ddl); c.commit(); c.close()
    TR.fixture_ledger(d / chm.DB_REL)
    return d


def seal(d, price=8000, mode='held', floor=FLOOR, unit=HUNIT, issued=None, lst=9900, outcome='selected'):
    nonce = 'st-' + hashlib.sha256(str(time.time_ns()).encode()).hexdigest()[:32]
    rec = {'nonce': nonce, 'outcome': outcome, 'selected_price': price, 'issued_at': time.time() if issued is None else issued,
           'facts': {'sku': HSKU, 'unit_mode': mode, 'list_price': lst, 'units': [{'unit': unit, 'floor_credits': floor}]}}
    p = d / ss.STOCK_SELECTION_DIR / (nonce + '.json'); p.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(rec).encode(); p.write_bytes(raw)
    return rec, hashlib.sha256(raw).hexdigest()


def offer(rec, ssha, price=None, **src):
    price = rec['selected_price'] if price is None else price
    s = {'kind': 'FIXTURE_held_market_resale', 'receipt_id': 11, 'unit_id': 7, 'decision_raw_sha256': 'd' * 64,
         'resale_credits': 9900, 'acquisition_credits': 5860, 'goods_credits': 5860, 'gas_credits': 1022,
         'floor_credits': FLOOR, 'registry_price': price, 'consumer': 'c',
         'selection_nonce': rec['nonce'], 'selection_sha256': ssha}
    s.update(src)
    return {'kind': 'held', 'sku': HSKU, 'unit': HUNIT, 'grade': 'A', 'price': price, 'name': 'x', 'price_source': s,
            'not_after': time.time() + 3600}


class Validation(unittest.TestCase):
    NOW = 2000000000

    def act(self, offers):
        return {'schema': ss.SCHEMA_V2, 'activation_id': 'r' * 20, 'shop_url': 'https://x', 'created_at': self.NOW,
                'not_after': self.NOW + 3600, 'offers': offers, 'bind': {}}

    def strip(self, o):
        return {k: v for k, v in o.items() if k != 'not_after'}

    def test_reselected_held_offer_valid(self):
        o = self.strip(offer({'nonce': 'st-' + 'a' * 32, 'selected_price': 8000}, 'b' * 64))
        self.assertEqual(ss.validate_activation(self.act([o]), 'fixture', self.NOW), [])

    def test_bad_selection_fields_refused(self):
        base = {'nonce': 'st-' + 'a' * 32, 'selected_price': 8000}
        for o in (offer(dict(base, nonce='xx-1'), 'b' * 64), offer(base, 'short'),
                  offer(base, 'b' * 64, registry_price=8100)):
            self.assertIn('offer0_held_price_source_binding', ss.validate_activation(self.act([self.strip(o)]), 'fixture', self.NOW))
        low = offer(dict(base, selected_price=6900), 'b' * 64)
        self.assertIn('offer0_held_price_not_above_acquisition', ss.validate_activation(self.act([self.strip(low)]), 'fixture', self.NOW))

    def test_unselected_held_still_needs_decision_price(self):
        o = self.strip(offer({'nonce': 'st-' + 'a' * 32, 'selected_price': 8000}, 'b' * 64))
        for k in ('selection_nonce', 'selection_sha256'):
            o['price_source'].pop(k)
        self.assertIn('offer0_held_price_source_binding', ss.validate_activation(self.act([o]), 'fixture', self.NOW))


class HeldTerms(unittest.TestCase):
    def setUp(self):
        self.d = fixture_root()

    def test_selected_price_accepted(self):
        rec, h = seal(self.d)
        t = ss.held_terms(offer(rec, h), self.d, 'fixture', time.time())
        self.assertEqual((t['price'], t['floor']), (8000, FLOOR))

    def test_unselected_original_price_still_accepted(self):
        rec, h = seal(self.d)
        o = offer(rec, h, price=9900)
        for k in ('selection_nonce', 'selection_sha256'):
            o['price_source'].pop(k)
        self.assertEqual(ss.held_terms(o, self.d, 'fixture', time.time())['price'], 9900)
        o['price'] = 8000
        with self.assertRaisesRegex(ss.sn.Refuse, 'held_receipt_binding'):
            ss.held_terms(o, self.d, 'fixture', time.time())

    def test_negatives(self):
        now = time.time()
        rec, h = seal(self.d)
        cases = [(offer(rec, h, price=8100), 'held_selection_binding'),                 # price != selection
                 (offer(rec, 'c' * 64), 'held_selection_binding')]                       # sha tampered
        r2, h2 = seal(self.d, mode='stock'); cases.append((offer(r2, h2), 'held_selection_binding'))
        r3, h3 = seal(self.d, unit='u-other'); cases.append((offer(r3, h3), 'held_selection_binding'))
        r4, h4 = seal(self.d, floor=100); cases.append((offer(r4, h4), 'held_selection_binding'))
        r5, h5 = seal(self.d, outcome='hold'); cases.append((offer(r5, h5), 'held_selection_binding'))
        r6, h6 = seal(self.d, price=9950); cases.append((offer(r6, h6), 'held_selection_binding'))   # above list
        r7, h7 = seal(self.d, issued=now - ss.STOCK_MAX_AGE - 5); cases.append((offer(r7, h7), 'held_selection_stale'))
        cases.append((offer(dict(rec, nonce='st-' + 'f' * 32), h), 'held_selection_unavailable'))
        cases.append((offer(rec, h, resale_credits=9000), 'held_receipt_binding'))              # decision binding kept
        for o, why in cases:
            with self.assertRaisesRegex(ss.sn.Refuse, why):
                ss.held_terms(o, self.d, 'fixture', now)


class Builder(unittest.TestCase):
    def setUp(self):
        self.d = fixture_root()
        u = TR.held_unit(); u.update(cost=5860, grade='A', expires_at=time.time() + 30 * 86400)
        self.inv = {'units': [u]}

    def build(self, sels):
        return rl.held_offers(self.d, self.inv, {}, time.time(), self.d, 'FIXTURE_held_market_resale', selections=sels)

    def test_selection_used(self):
        rec, h = seal(self.d)
        offs, sk = self.build({HSKU: (rec, h)})
        self.assertEqual((offs[0]['price'], offs[0]['price_source']['selection_nonce'], offs[0]['price_source']['resale_credits']),
                         (8000, rec['nonce'], 9900))
        self.assertEqual(ss.held_terms(dict(offs[0], not_after=time.time() + 60), self.d, 'fixture', time.time())['price'], 8000)

    def test_fallbacks_to_purchase_decision(self):
        for kw in ({'floor': 1}, {'price': 6900}, {'mode': 'stock'}, {'price': 9950}):
            rec, h = seal(self.d, **kw)
            offs, _ = self.build({HSKU: (rec, h)})
            self.assertEqual(offs[0]['price'], 9900, kw)
            self.assertNotIn('selection_nonce', offs[0]['price_source'])
        offs, _ = self.build(None)
        self.assertEqual(offs[0]['price'], 9900)

    def test_held_floor(self):
        u = dict(self.inv['units'][0])
        f, basis = rs.held_floor(self.d, u)
        self.assertEqual((f, basis['gas_credits']), (FLOOR, 1022))
        with self.assertRaises(ValueError):
            rs.held_floor(self.d, dict(u, unit='u-nope'))


class FactsDigest(unittest.TestCase):
    """r6: facts with a 4-digit min price and a 5-digit list price must still pass load_selection's digest check."""
    def test_digest_round_trip(self):
        import types
        inv = {'units': [{'unit': 'u-k', 'sku': 'G02f9f99c', 'grade': 'C', 'kind': 'food', 'cost': 4133,
                          'expires_at': time.time() + 9 * 86400, 'supplied_at': time.time() - 60, 'name': 'k'}]}
        class R:
            def __init__(s, j): s.j = j
            def raise_for_status(s): pass
            def json(s): return s.j
        class M:
            def __init__(s, *a): s.token = None
            def call(s, m, path, role): return R(inv if 'inventory' in path else [{'sku': 'G02f9f99c', 'list_price': 14500}])
        svc = types.SimpleNamespace(kit=types.SimpleNamespace(mk=types.SimpleNamespace(Market=M)), ctx={'market': 'x', 'tokens': {}})
        d = Path(tempfile.mkdtemp()); (d / '.kit').mkdir()
        c = sqlite3.connect(d / chm.DB_REL); c.execute('create table batch_hold_receipts(facts blob)'); c.commit(); c.close()
        f = rs.facts(svc, 'G02f9f99c', root=d)
        self.assertLess(len(str(f['min_price_credits'])), len(str(f['list_price'])))
        f['nonce'] = 'st-x'; f['input_digest'] = rs.sha(rs.canon(f))
        g = json.loads(json.dumps(f))
        self.assertEqual(rs.sha(rs.canon({k: v for k, v in g.items() if k != 'input_digest'})), g['input_digest'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
