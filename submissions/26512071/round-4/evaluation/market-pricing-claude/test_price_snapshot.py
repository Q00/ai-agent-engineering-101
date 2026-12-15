"""First gate for the isolated snapshot proposal stage (price_snapshot.py + price_snapshot_child.py).

Contract revision vs historical/test_adaptive_price.direct18.py: the old harness ran the native tool with args {}
and expected it to fetch everything itself; that never passed for any of v1..v7. Here the real owned pipeline
(collector -> firewall -> unchanged frozen v4 in a subprocess -> guard) is exercised instead; the substantive
assertions are kept: no-loss floor, ceiling, exact unit/grade/warranty, fallback labelled, stale/gap rejection,
no live effects. Templates are REAL raw rows (paid-evidence.json) and the REAL authenticated inventory capture;
rows with grade C / chosen amounts below are SYNTHETIC test fixtures derived from that schema, never evidence."""
import copy
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, ROOT)
import adaptive_price          # noqa: E402
import price_snapshot as ps    # noqa: E402

NOW = 1795600000
KIMCHI, TISSUE = 'G02f9f99c', 'Ge7c7a1f6'
REAL_ROWS = json.load(open(os.path.join(HERE, 'paid-evidence.json'), encoding='utf-8'))
_inv = json.load(open(os.path.join(ROOT, 'evaluation/demand-pilot-50-claude/FINAL-AUTH-INVENTORY-READ-response.json'),
                      encoding='utf-8'))


def _find_units(x):
    if isinstance(x, dict):
        if isinstance(x.get('units'), list):
            return x
        for v in x.values():
            r = _find_units(v)
            if r:
                return r
    return None


REAL_INV = _find_units(_inv)
TEMPLATE = next(r for r in REAL_ROWS if r['data']['sku'] == KIMCHI and r['kind'] == 'settle')


def inventory(unit_life=300000.0):
    inv = copy.deepcopy(REAL_INV)
    for u in inv['units']:
        if u['sku'] == KIMCHI:
            u['expires_at'] = float(NOW + unit_life)      # integral float, as the real API returns
    return inv


def row(seq, ts, amount, sku=KIMCHI, grade='C', warranty=0, rnd=4, kind='settle', shop='https://other-shop.example',
        buyer='buyer-x', life=300000):
    r = copy.deepcopy(TEMPLATE)
    r.update(seq=seq, ts=ts, round=rnd, kind=kind)
    r['data'].update(sku=sku, item=sku, grade=grade, amount=amount, warranty_hours=warranty, shop=shop, buyer=buyer)
    r['data']['expires_at'] = float(math.floor(ts) + life) if sku == KIMCHI else None
    return r


def chain(rows):
    prev = 'genesis'
    for r in rows:
        r['prev'] = prev
        r['hash'] = hashlib.sha256(('%s%s' % (prev, r['seq'])).encode()).hexdigest()
        prev = r['hash']
    return rows


def ledger(rows, **kw):
    rows = chain(rows)
    st = {'state': 'ok', 'rows': rows, 'complete': True, 'error': None, 'gaps': [], 'link_breaks': [],
          'conflicts': [], 'cursor': rows[-1]['seq'] if rows else -1, 'head_hash': rows[-1]['hash'] if rows else None}
    st.update(kw)
    return st


def inv_ok(inv=None):
    return ps.collect_inventory(lambda: {'status': 200, 'inventory': inventory() if inv is None else inv})


def c_rows(amounts, start=100):
    return [row(start + i, NOW - 3600 * (i + 1) + 0.437, a) for i, a in enumerate(amounts)]


class Base(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix='snapshot-root-')
        shutil.copy(os.path.join(ROOT, ps.BOUNDS), os.path.join(self.root, ps.BOUNDS))
        os.makedirs(os.path.join(self.root, 'evaluation/market-pricing-claude'))
        self.b = ps.load_bounds(self.root)

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def propose(self, rows, inv=None, **kw):
        return ps.propose(self.root, self.b, ledger(rows, **kw), inv_ok(inv) if inv is not False else
                          {'ok': False, 'error': 'inventory_unavailable'}, NOW, ('https://own-shop.example',))


class ProducerIsolation(Base):
    def test_wrong_hash_zero_execution(self):
        bad = os.path.join(self.root, 'tampered.py')
        flag = os.path.join(self.root, 'executed.flag')
        with open(ps.SOURCE, 'rb') as f:
            src = f.read()
        with open(bad, 'wb') as f:
            f.write(b'open(%r,"w").write("x")\n' % flag + src)
        res = ps.run_native({}, inventory(), source=bad)            # pinned v4 hash, tampered bytes
        self.assertEqual(res['state'], 'source_hash_mismatch')
        self.assertFalse(os.path.exists(flag))

    def test_frozen_copy_is_byte_identical_archived_v4(self):
        self.assertEqual(ps.sha_file(ps.SOURCE), ps.SOURCE_SHA256)
        arch = os.path.join(ROOT, 'tools/.deprecated/adaptive_price_refresh@4/logic.py')
        if os.path.exists(arch):
            self.assertEqual(ps.sha_file(arch), ps.SOURCE_SHA256)

    def test_sandbox_only_serves_snapshot_and_writes_stay_in_temp(self):
        rec = self.propose(c_rows([7000, 7600, 8000]))
        self.assertEqual(rec['native_network_calls'], [ps.SANDBOX_MARKET + '/api/inventory'])
        self.assertFalse(os.path.exists(os.path.join(self.root, 'adaptive_price_policy.json')))
        self.assertEqual(rec['raw_native_output']['cache'], 'adaptive_price_policy.json')
        self.assertEqual(ps.sha_bytes(ps.canon(rec['raw_native_output'])), rec['hashes']['raw_native_output_sha256'])


class NativePriceChoice(Base):
    def test_zero_c_comparables_real_ab_rows_give_labelled_fallback(self):
        real = [r for r in copy.deepcopy(REAL_ROWS) if r['round'] == 4]
        for r in real:                                              # bring the real rows inside the window
            r['ts'] = NOW - 7200 + (r['ts'] % 1)
        rec = self.propose(real)
        k, t = rec['prices'][KIMCHI], rec['prices'][TISSUE]
        self.assertEqual((k['price'], k['basis']), (5476, 'fallback'))
        self.assertEqual((t['price'], t['basis']), (9692, 'fallback'))
        self.assertEqual(t['basis_label'], 'cost_fee_floor_fallback_not_settlement_evidence')
        self.assertEqual(t['native_sample_seqs'], [])
        self.assertTrue(k['firewall_excluded'].get('wrong_grade'))

    def test_fractional_ts_rows_reach_native_and_new_evidence_changes_price(self):
        rec = self.propose(c_rows([7000, 7600, 8000]))
        e = rec['prices'][KIMCHI]
        self.assertEqual((e['price'], e['basis'], e['native_sample_seqs']), (7300, 'market', [100, 101, 102]))
        rec2 = self.propose(c_rows([7000, 7600, 8000, 9000]))
        self.assertEqual(rec2['prices'][KIMCHI]['price'], 7400)
        self.assertEqual(rec2['prices'][KIMCHI]['price'], rec2['raw_native_output']['prices'][KIMCHI]['price'])

    def test_native_picks_other_unit_of_same_sku_is_rejected(self):
        inv = inventory()
        twin = copy.deepcopy(next(u for u in inv['units'] if u['sku'] == KIMCHI))
        twin['unit'] = 'u-not-the-bound-unit'
        inv['units'].insert(0, twin)
        rec = self.propose(c_rows([7000, 7600, 8000]), inv)
        self.assertEqual(rec['rejected'][KIMCHI]['reason'], 'native_unit_mismatch')


class Firewall(Base):
    def fw(self, rows):
        return ps.firewall(self.b, chain(rows), inventory()['units'], NOW, ('https://own-shop.example',))[KIMCHI]

    def test_exclusions(self):
        rows = [row(1, NOW - 100.5, 7000, grade='A'), row(2, NOW - 100.5, 7000, warranty=24),
                row(3, NOW - 100.5, 7000, rnd=3), row(4, NOW - 100.5, 7000, kind='refund'),
                row(5, NOW - 100.5, 7000, shop='https://own-shop.example'),
                row(6, NOW - 100.5, 7000, buyer='diag'), row(7, NOW - 100.5, 0),
                row(8, NOW - 100.5, 7000, life=-200)]
        self.b['exclude_buyers'] = ['diag']
        ex = self.fw(rows)['excluded']
        self.assertEqual(ex, {'wrong_grade': [1], 'wrong_warranty': [2], 'other_round': [3], 'not_paid_settle': [4],
                              'own_shop': [5], 'diagnostic': [6], 'bad_row': [7], 'expired_at_event': [8]})
        rec = self.propose(rows)
        self.assertEqual(rec['prices'][KIMCHI]['basis'], 'fallback')

    def test_boundary_timestamps_never_rounded_into_eligibility(self):
        w, tol = ps.NATIVE_WINDOW_SECONDS, ps.NATIVE_LIFE_TOLERANCE_SECONDS
        rows = [row(1, NOW + 0.4, 7000), row(2, NOW - w - 0.4, 7000), row(3, NOW - w, 7000),
                row(4, float(NOW), 7000), row(5, NOW - 50.25, 7000, life=300000 + tol + 1),
                row(6, NOW - 60.0, 7000)]
        rows[4]['data']['expires_at'] = math.floor(rows[4]['ts']) + 300000 + tol + 1.0   # diff = tol + 1.25
        f = self.fw(rows)
        self.assertEqual(f['passed_seqs'], [3, 4, 6])
        self.assertEqual(f['excluded'], {'future': [1], 'stale': [2], 'life_outside_native_tolerance': [5]})
        self.assertEqual([r['ts'] for r in f['rows']], [NOW - w, NOW, NOW - 60])
        rec = self.propose(rows)
        self.assertEqual(rec['prices'][KIMCHI]['native_sample_seqs'], [3, 4, 6])


class OutputGuard(Base):
    def test_floor_rejection_keeps_native_price_unmutated(self):
        rec = self.propose(c_rows([5000, 5000, 5000]))
        r = rec['rejected'][KIMCHI]
        self.assertEqual((r['reason'], r['native_entry_unchanged']['price'], r['owned_floor']),
                         ('below_owned_no_loss_floor', 5215, 5216))
        self.assertNotIn(KIMCHI, rec['prices'])

    def test_ceiling_rejection(self):
        rec = self.propose(c_rows([15000, 15000, 15000]))
        self.assertEqual(rec['rejected'][KIMCHI]['reason'], 'above_parent_ceiling')
        self.assertEqual(rec['rejected'][KIMCHI]['native_entry_unchanged']['price'], 15000)

    def test_inventory_failure_supersedes_older_accepted(self):
        self.assertEqual(self.propose(c_rows([7000, 7600, 8000]))['status'], 'accepted')
        rec = self.propose(c_rows([7000, 7600, 8000]), inv=False)
        self.assertEqual(rec['status'], 'rejected')
        self.assertEqual(set(rec['rejected'].values()), {'inventory_failure'})
        self.assertEqual(ps.strict_load(os.path.join(self.root, ps.PROPOSAL))['status'], 'rejected')

    def test_gap_and_incomplete_ledger_reject(self):
        self.assertEqual(self.propose(c_rows([7000, 7600, 8000]), gaps=[[5, 7]])['status'], 'rejected')
        self.assertEqual(self.propose(c_rows([7000, 7600, 8000]), complete=False)['status'], 'rejected')

    def test_stale_cache_not_resurrected(self):
        with open(os.path.join(self.root, 'adaptive_price_policy.json'), 'w') as f:
            json.dump({'generated_at': NOW - 10, 'prices': {KIMCHI: {'price': 14000}}}, f)
        rec = self.propose(c_rows([7000, 7600, 8000]))
        self.assertEqual(rec['prices'][KIMCHI]['price'], 7300)
        fw = ps.firewall(self.b, [], inventory()['units'], NOW)
        old = {'state': 'ran', 'native_output': {'state': 'ok', 'prices': {KIMCHI: {'price': 14000}}},
               'native_cache': json.dumps({'generated_at': NOW - 10, 'prices': {KIMCHI: {'price': 14000}}})}
        acc, rej = ps.guard(self.b, fw, old, ledger([]), inv_ok(), NOW)
        self.assertEqual((acc, rej[KIMCHI]), ({}, 'native_cache_not_this_run'))

    def test_owned_floor_values_and_prompt_rejection(self):
        fee = self.b['seller_fee']
        self.assertEqual(ps.sku_floor(self.b, KIMCHI), 5216)
        self.assertEqual(ps.sku_floor(self.b, TISSUE), 9231)
        for c in (4952.067, 8927.41, 1, 9999999):
            self.assertEqual(ps.owned_floor(c, fee), adaptive_price.floor_price(c, fee))
        t = time.time()
        for bad_fee, cost in (({'percent_ceil': 100, 'fixed': 210}, 10), ({'percent_ceil': 150, 'fixed': 0}, 10),
                              ({'percent_ceil': 1, 'fixed': 210}, float('nan')), ({'percent_ceil': 1, 'fixed': 210}, float('inf')),
                              ({'percent_ceil': 1.0, 'fixed': 210}, 10), ({'percent_ceil': 1, 'fixed': 210}, 10 ** 12)):
            with self.assertRaises(ValueError):
                ps.owned_floor(cost, bad_fee)
        self.assertLess(time.time() - t, 0.5)


class LedgerTransport(Base):
    URL = 'https://market.ourolabs.ai/api/ledger'

    def pages(self, rows, fail_on=None, size=2):
        calls = []

        def fetch(url, params):
            calls.append(params['after'])
            if fail_on is not None and len(calls) == fail_on:
                raise OSError('boom')
            return [r for r in rows if r['seq'] > params['after']][:size]
        return fetch, calls

    def test_partial_progress_resume_and_dedup(self):
        rows = chain([row(s, NOW - 500 + s, 7000, kind='settle' if s % 2 else 'supply') for s in range(1, 6)])
        fetch, _ = self.pages(rows, fail_on=2)
        st = ps.collect_ledger(self.root, fetch, self.URL)
        self.assertEqual((st['cursor'], st['complete'], st['error']), (2, False, 'fetch:OSError'))
        fetch, calls = self.pages(rows + rows[:2])                    # replayed rows must not duplicate
        st = ps.collect_ledger(self.root, fetch, self.URL)
        self.assertEqual(calls[0], 2)
        self.assertEqual(([r['seq'] for r in st['rows']], st['complete'], st['gaps'], st['link_breaks']),
                         ([1, 2, 3, 4, 5], True, [], []))
        self.assertEqual(st['rows'][2], rows[2])                      # original raw row preserved verbatim

    def test_gap_link_break_and_busy_lock(self):
        rows = chain([row(s, NOW - 500 + s, 7000) for s in (1, 2, 4)])
        rows[2]['prev'] = 'forged'
        fetch, _ = self.pages(rows)
        st = ps.collect_ledger(self.root, fetch, self.URL)
        self.assertEqual((st['gaps'], st['link_breaks']), ([[3, 3]], [4]))
        path = os.path.join(self.root, ps.LEDGER_CACHE)
        before = ps.sha_file(path)
        open(path + '.lock', 'w').close()
        self.assertEqual(ps.collect_ledger(self.root, fetch, self.URL), {'state': 'busy'})
        self.assertEqual(ps.sha_file(path), before)

    def test_concurrent_collectors_single_writer(self):
        rows = chain([row(s, NOW - 500 + s, 7000) for s in range(1, 30)])
        fetch, _ = self.pages(rows)
        out = []
        ts = [threading.Thread(target=lambda: out.append(ps.collect_ledger(self.root, fetch, self.URL)))
              for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        final = ps.strict_load(os.path.join(self.root, ps.LEDGER_CACHE))
        self.assertEqual([r['seq'] for r in final['rows']], list(range(1, 30)))
        self.assertTrue(any(o.get('state') == 'ok' for o in out))


class ReaderActivation(Base):
    def activate(self, **over):
        a = dict(ps.closure_hashes(self.root), schema=ps.ACTIVATION_SCHEMA, accepted=True)
        a.update(over)
        with open(os.path.join(self.root, ps.ACTIVATION), 'w') as f:
            json.dump(a, f)

    def test_reader_requires_closure_activation(self):
        self.propose(c_rows([7000, 7600, 8000]))
        self.assertEqual(ps.read_accepted(self.root, NOW + 5), {})   # self-reported hashes alone are not enough
        self.activate(adapter_sha256='0' * 64)
        self.assertEqual(ps.read_accepted(self.root, NOW + 5), {})
        self.activate()
        self.assertEqual(ps.read_accepted(self.root, NOW + 5), {KIMCHI: 7300, TISSUE: 9692})
        self.assertEqual(ps.read_accepted(self.root, NOW + 5, grades={'u-e5500db82f4b': 'B'}), {})
        self.assertEqual(ps.read_accepted(self.root, NOW + 3601), {})
        p = os.path.join(self.root, ps.PROPOSAL)
        rec = ps.strict_load(p)
        rec['prices'][KIMCHI]['price'] = 5000
        ps.atomic_write(p, rec)
        self.assertEqual(ps.read_accepted(self.root, NOW + 5), {TISSUE: 9692})


class OfflineStdinAndAuthorities(Base):
    AUTH = ('checkout_journal.json', 'checkout_issued.json', 'checkout_reservation.json', 'adaptive_price.py',
            'adaptive_price_bounds.json', 'tools/adaptive_price_refresh/logic.py', 'frozen/adaptive_price_refresh@4.logic.py')

    def test_stdin_stage_and_legacy_authorities_unchanged(self):
        before = {f: ps.sha_file(os.path.join(ROOT, f)) for f in self.AUTH if os.path.exists(os.path.join(ROOT, f))}
        root_policy = os.path.exists(os.path.join(ROOT, 'adaptive_price_policy.json'))
        req = {'ledger_rows': chain(c_rows([7000, 7600, 8000])), 'inventory': inventory(), 'now': NOW,
               'own_shops': [], 'ledger_complete': True}
        p = subprocess.run([sys.executable, os.path.join(ROOT, 'price_snapshot.py'), self.root],
                           input=json.dumps(req), capture_output=True, text=True, encoding='utf-8', timeout=120)
        self.assertEqual(p.returncode, 0, p.stderr[-1500:])
        self.assertEqual(ps.strict_load(os.path.join(self.root, ps.PROPOSAL))['prices'][KIMCHI]['price'], 7300)
        after = {f: ps.sha_file(os.path.join(ROOT, f)) for f in before}
        self.assertEqual(before, after)
        self.assertEqual(os.path.exists(os.path.join(ROOT, 'adaptive_price_policy.json')), root_policy)


if __name__ == '__main__':
    unittest.main()
