"""Black-box audit of the market-AI-forged tools/adaptive_price_refresh (exact on-disk bytes) and the owned shared
reader adaptive_price.py. The tool runs in a temp fixture root through the real SDK forge_runner.Kit
(testing=False) with fake market HTTP (actual shapes: ledger = list of hash-chained rows with nested data,
inventory = {'units': [...]}); no network, no wallet, no live root writes."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2] / 'scripts/round4')]
import forge_runner
import httpx
import adaptive_price as ap

TOOL = 'adaptive_price_refresh'
# exact native version under audit; default = installed tool (e.g. tools/.deprecated/adaptive_price_refresh@2)
TOOL_SRC = ROOT / os.environ.get('APRICE_TOOL_SRC', 'tools/' + TOOL)
G02, TIS = 'G02f9f99c', 'Ge7c7a1f6'
SHOP_URL = 'https://own-shop.trycloudflare.com'
LEDGER = 'https://market.ourolabs.ai/api/ledger'
FINANCIAL = ['checkout_state_v3.json', 'checkout_journal.json', 'checkout_issued.json', 'checkout_reservation.json',
             'checkout_preintent.json', 'demand_checkout_records/Ge7c7a1f6.json',
             'demand_supply_records/demand_supply_intent_Ge7c7a1f6.json', 'kimchi_price_policy.json',
             'evaluation/demand-pilot-50-claude/PARENT_ACTIVATION.json', 'card.json']


def digest(paths):
    return {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() if (ROOT / p).exists() else None for p in paths}


class R:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError('status', request=None, response=None)


class Market:
    """Real ledger contract: GET ledger?after=N&limit=M -> rows with seq > N ascending; prev = previous row hash."""
    def __init__(self, now):
        self.now, self.rows, self.down, self.drop, self.calls = now, [], False, set(), []
        self.units = [{'unit': 'u-e5500db82f4b', 'sku': G02, 'kind': 'food', 'grade': 'C', 'cost': 4700,
                       'expires_at': now + 30 * 3600, 'list_price': 14500},
                      {'unit': 'u-dd53f4c44960', 'sku': TIS, 'kind': 'goods', 'grade': 'C', 'cost': 7742,
                       'expires_at': None, 'list_price': 26500}]

    def add(self, kind='settle', sku=G02, grade='C', amount=7000, warranty=0, life_h=30, ago_h=2, shop='https://s1',
            buyer='b-1', rnd=4, **extra):
        seq = len(self.rows) + 1
        ts = self.now - ago_h * 3600
        data = {'sku': sku, 'item': sku, 'grade': grade, 'claim': grade, 'amount': amount, 'warranty_hours': warranty,
                'expires_at': None if life_h is None else ts + life_h * 3600, 'shop': shop, 'buyer': buyer,
                'unit': 'u-%012x' % seq, 'order': 'o-%012x' % seq}
        data.update(extra)
        prev = self.rows[-1]['hash'] if self.rows else '0' * 64
        self.rows.append({'seq': seq, 'kind': kind, 'round': rnd, 'ts': ts, 'prev': prev, 'data': data,
                          'hash': hashlib.sha256(f'{seq}{prev}'.encode()).hexdigest()})
        return seq

    def get(self, url, params=None, headers=None, timeout=None, **kw):
        self.calls.append(url)
        if self.down:
            raise httpx.ConnectError('down')
        q = dict(params or {})
        if '?' in url:
            url, qs = url.split('?', 1)
            q.update(p.split('=', 1) for p in qs.split('&') if '=' in p)
        if url == LEDGER:
            after, limit = int(q.get('after', 0)), int(q.get('limit', 500))
            return R(200, [r for r in self.rows if r['seq'] > after and r['seq'] not in self.drop][:limit])
        assert headers and headers.get('authorization') == 'Bearer tok', headers
        if url.endswith('/api/inventory'):
            return R(200, {'units': [dict(u) for u in self.units]})
        raise AssertionError(url)


class Base(unittest.TestCase):
    def setUp(self):
        self.before = digest(FINANCIAL)
        self.tmp = Path(tempfile.mkdtemp(prefix='aprice-', dir=HERE))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        shutil.copytree(TOOL_SRC, self.tmp / 'tools' / TOOL)
        for f in ('adaptive_price.py', 'adaptive_price_bounds.json'):
            shutil.copy(ROOT / f, self.tmp / f)
        self.now = time.time()
        self.m = Market(self.now)
        p = patch.object(httpx, 'get', self.m.get)
        p.start()
        self.addCleanup(p.stop)
        self.perm = forge_runner.parse_permission((TOOL_SRC / 'permission.yml')
                                                  .read_text(encoding='utf-8'))['permission']

    def tearDown(self):
        self.assertEqual(digest(FINANCIAL), self.before, 'live financial/approval state must be unchanged')

    def run_tool(self, args=None):
        k = forge_runner.Kit({'market': 'https://market.ourolabs.ai', 'name': 'kimchyoungman', 'shop_url': SHOP_URL,
                              'tokens': {'shop': 'tok'}, 'entities': ['shop']}, self.perm, False)
        ns = {'__name__': 'logic', '__file__': str(self.tmp / 'tools' / TOOL / 'logic.py')}
        exec(compile((self.tmp / 'tools' / TOOL / 'logic.py').read_bytes(), 'logic.py', 'exec'), ns)
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            return ns['run'](args or {}, k)
        finally:
            os.chdir(cwd)

    def policy(self):
        return json.loads((self.tmp / ap.POLICY).read_text(encoding='utf-8'))

    def entry(self, sku):
        return self.policy()['prices'][sku]

    def market_rows(self, n=8, base=7000, **kw):
        return [self.m.add(amount=base + 100 * i, shop='https://s%d' % (i % 3), **kw) for i in range(n)]


class TestEstimator(Base):
    def test_kimchi_market_price_from_exact_eligible_rows_and_shared_reader_accepts(self):
        good = self.market_rows()
        bad = [self.m.add(grade='B', amount=19000), self.m.add(grade='A', amount=20000),
               self.m.add(warranty=None, amount=12000), self.m.add(warranty=24, amount=12000),
               self.m.add(rnd=3, amount=12000), self.m.add(kind='supply', amount=12000),
               self.m.add(sku='G00000000', amount=12000), self.m.add(shop=SHOP_URL, amount=12000)]
        self.run_tool()
        e = self.entry(G02)
        self.assertEqual(e['basis'], 'market')
        self.assertTrue(set(e['sample_seqs']) <= set(good), e['sample_seqs'])
        self.assertFalse(set(e['sample_seqs']) & set(bad))
        self.assertTrue(ap.sku_floor(ap.bounds(self.tmp), G02) <= e['price'] <= 7700, e)
        self.assertEqual(ap.prices(self.tmp)[G02], e['price'])        # producer -> consumer contract

    def test_malformed_and_out_of_window_rows_are_excluded(self):
        good = self.market_rows()
        bad = [self.m.add(amount=True), self.m.add(amount='9000'), self.m.add(amount=-5), self.m.add(amount=9000.5),
               self.m.add(ago_h=-5, amount=12000), self.m.add(ago_h=24 * 60, amount=12000),
               self.m.add(life_h=-1, amount=12000), self.m.add(life_h=500, amount=12000),
               self.m.add(grade=None, amount=12000)]
        self.run_tool()
        e = self.entry(G02)
        self.assertFalse(set(e['sample_seqs']) & set(bad), e)
        self.assertTrue(set(e['sample_seqs']) <= set(good))

    def test_tissue_c_without_comparables_uses_transparent_cost_fallback(self):
        for amt, w in ((19900, 0), (13182, 0), (18200, 24)):
            self.m.add(sku=TIS, grade='B', amount=amt, warranty=w, life_h=None)
        self.m.add(sku=TIS, grade='A', amount=20670, warranty=24, life_h=None)
        self.run_tool()
        e = self.entry(TIS)
        fl = ap.sku_floor(ap.bounds(self.tmp), TIS)
        self.assertEqual(e['basis'], 'fallback')
        self.assertEqual(e['sample_n'], 0)
        self.assertTrue(fl <= e['price'] <= int(fl * 1.15), (fl, e))
        self.assertNotIn(e['price'], (20000, 19900, 13182, 18200, 20670))
        self.assertEqual(ap.prices(self.tmp)[TIS], e['price'])

    def test_too_few_samples_fall_back_never_below_floor(self):
        self.m.add(amount=5300)
        self.run_tool()
        e = self.entry(G02)
        self.assertEqual(e['basis'], 'fallback')
        self.assertGreaterEqual(e['price'], ap.sku_floor(ap.bounds(self.tmp), G02))

    def test_low_outliers_never_price_below_cost_floor(self):
        for i in range(8):
            self.m.add(amount=1000 + i, shop='https://s%d' % (i % 3))
        self.run_tool()
        self.assertGreaterEqual(self.entry(G02)['price'], ap.sku_floor(ap.bounds(self.tmp), G02))

    def test_high_outlier_does_not_drag_price_and_ceiling_clamps(self):
        self.market_rows()
        self.m.add(amount=10 ** 9, shop='https://s9')
        self.run_tool()
        self.assertLessEqual(self.entry(G02)['price'], 7700)

    def test_unit_sold_omits_sku(self):
        self.m.units = self.m.units[1:]
        self.market_rows()
        self.run_tool()
        self.assertNotIn(G02, self.policy()['prices'])


class TestLedgerState(Base):
    def test_cursor_new_data_triggers_second_update(self):
        self.market_rows(base=7000)
        self.run_tool()
        first, cur = self.entry(G02), self.policy()['ledger']['cursor']
        self.assertEqual(cur, len(self.m.rows))
        for i in range(12):
            self.m.add(amount=9000 + 10 * i, shop='https://t%d' % (i % 3), ago_h=0.1)
        self.m.calls.clear()
        self.run_tool()
        second = self.entry(G02)
        self.assertTrue(any(('after=%d' % cur) in c or c == LEDGER for c in self.m.calls))
        self.assertGreater(second['price'], first['price'])
        self.assertTrue(set(second['sample_seqs']) & set(range(cur + 1, len(self.m.rows) + 1)))
        self.assertEqual(len(second['sample_seqs']), len(set(second['sample_seqs'])))     # dedup

    def test_gap_is_reported_and_rows_after_gap_untrusted(self):
        self.market_rows()
        gap_seq = self.m.add(amount=7000)
        after = [self.m.add(amount=14000, shop='https://g%d' % i) for i in range(6)]
        self.m.drop.add(gap_seq)
        self.run_tool()
        pol = self.policy()
        self.assertTrue(pol['ledger']['gap'])
        self.assertFalse(set(pol['prices'][G02]['sample_seqs']) & set(after))
        self.assertLess(pol['ledger']['cursor'], gap_seq)

    def test_network_failure_reuses_cache_without_claiming_fresh(self):
        self.market_rows()
        self.run_tool()
        first = self.entry(G02)
        self.m.down = True
        out = self.run_tool()
        pol = self.policy()
        self.assertIs(pol['ledger']['fresh'], False, (out, pol['ledger']))
        self.assertEqual(pol['prices'][G02]['price'], first['price'])
        self.assertLessEqual(pol['prices'][G02]['evidence_fetched_at'], first['evidence_fetched_at'])

    def test_corrupt_cache_does_not_crash_or_poison(self):
        (self.tmp / 'adaptive_price_cache.json').write_text('{"cursor": true, "rows": "x"', encoding='utf-8')
        self.market_rows()
        self.run_tool()
        self.assertEqual(self.entry(G02)['basis'], 'market')

    def test_held_lock_returns_busy_and_keeps_last_good(self):
        self.market_rows()
        self.run_tool()
        good = (self.tmp / ap.POLICY).read_bytes()
        (self.tmp / 'adaptive_price_policy.json.lock').write_text('x')
        self.m.add(amount=9999)
        out = self.run_tool()
        self.assertIn('busy', json.dumps(out))
        self.assertEqual((self.tmp / ap.POLICY).read_bytes(), good)

    def test_repeated_concurrent_refresh_leaves_valid_policy(self):
        self.market_rows()
        outs = []
        ts = [threading.Thread(target=lambda: outs.append(self.run_tool())) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
        for _ in range(3):
            self.run_tool()
        self.assertFalse((self.tmp / 'adaptive_price_policy.json.lock').exists())
        self.assertIn(G02, ap.prices(self.tmp))


class TestSharedReader(Base):
    def setUp(self):
        super().setUp()
        self.market_rows()
        self.run_tool()

    def rewrite(self, fn):
        p = self.policy()
        fn(p)
        (self.tmp / ap.POLICY).write_text(json.dumps(p), encoding='utf-8')

    def test_below_floor_or_above_ceiling_entry_dropped(self):
        self.rewrite(lambda p: p['prices'][G02].update(price=5000))
        self.assertNotIn(G02, ap.prices(self.tmp))
        self.rewrite(lambda p: p['prices'][G02].update(price=14501))
        self.assertNotIn(G02, ap.prices(self.tmp))
        self.rewrite(lambda p: p['prices'][G02].update(price=True))
        self.assertNotIn(G02, ap.prices(self.tmp))

    def test_stale_future_foreign_bounds_or_tool_policy_rejected(self):
        b = ap.bounds(self.tmp)
        self.assertEqual(ap.prices(self.tmp, self.now + b['max_policy_age_seconds'] + 120), {})
        self.rewrite(lambda p: p.update(generated_at=self.now + 3600))
        self.assertEqual(ap.prices(self.tmp), {})
        self.rewrite(lambda p: p.update(generated_at=self.now, tool_sha256='0' * 64))
        self.assertEqual(ap.prices(self.tmp), {})

    def test_due_after_refresh_window(self):
        b = ap.bounds(self.tmp)
        self.assertFalse(ap.due(self.tmp, self.now + 1))
        self.assertTrue(ap.due(self.tmp, self.now + b['refresh_seconds'] + 1))

    def test_lazy_refresh_inactive_without_parent_activation(self):
        self.assertEqual(ap.refresh_if_due(self.tmp, lambda *a: self.fail('called')), 'inactive')

    def test_lazy_refresh_runs_once_then_throttles(self):
        a = {'schema': ap.ACTIVATION_SCHEMA, 'accepted': True, 'reader_sha256': ap.sha(self.tmp, 'adaptive_price.py'),
             'bounds_sha256': ap.sha(self.tmp, ap.BOUNDS),
             'refresh_logic_sha256': ap.sha(self.tmp, 'tools/%s/logic.py' % TOOL)}
        (self.tmp / ap.ACTIVATION).parent.mkdir(parents=True, exist_ok=True)
        (self.tmp / ap.ACTIVATION).write_text(json.dumps(a), encoding='utf-8')
        (self.tmp / ap.POLICY).unlink()
        calls = []

        def call(name, args):
            calls.append(name)
            return {'ok': True, 'result': self.run_tool(args)}
        self.assertEqual(ap.refresh_if_due(self.tmp, call), 'refreshed')
        self.assertEqual(ap.refresh_if_due(self.tmp, call), 'fresh')
        (self.tmp / ap.POLICY).unlink()
        self.assertEqual(ap.refresh_if_due(self.tmp, call), 'throttled')
        self.assertEqual(calls, [TOOL])


if __name__ == '__main__':
    unittest.main()
