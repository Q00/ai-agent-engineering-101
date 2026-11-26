"""Display/marketing consumers: official publish_shop_card@27 and forum_engagement@5 (native self-frozen wrappers).

Reuses the 50 publish tests of evaluation/demand-pilot-50-claude/test_publisher.py against v27 inside an explicit
STAGING price_reader closure (legacy values must stay), then adds active/fail-closed reader cases and forum facts.
FakeRoot copies only, fake GET routes only; every POST/other verb and every wallet attribute is refused.
Run directly to write RESULT-DISPLAY-TESTS.json."""
import copy
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import httpx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / 'evaluation' / 'demand-pilot-50-claude'))
import test_publisher as TP  # noqa: E402

CLOSURE = {'price_reader.py': '80e10f388b6aabf673e162541ba27d478f50195a8965267bc5592343178ee30f',
           'price_snapshot.py': '26d9d9e7625b23919e207828be4d43198a373edd4cbef5233bb385904d04fda2',
           'price_snapshot_child.py': '36867ab5ecbad72741b87ea9c45b9347a5bb28481e2968400f0d71eed986f448',
           'frozen/adaptive_price_refresh@4.logic.py': '0ee41d16dd9832e3ed2186f00a5067a5f557a735a8d633362366bdc3cdfa071b',
           'adaptive_price_bounds.json': 'b19835bfff836763d0d11038966bb2949409be8cb1205aec56b5f5489246e59f'}
PUB27 = 'e92f915a9f404f86576fd6f51580e1e789614399c2388282b03fe80c610d2596'
# Version rebinding only: v28 = v27 + nested frozen-card-publisher SHA check before any HTTP.
PUB28 = 'fa49ea11436361137f5cb6a335e48d62524c7558971c9f299e2cb241627bd194'
FORUM5 = '149bdcd77eea3d49de5bdfade929583cfa18a3b793c76a66b7d748af690dfa81'
GENERIC8 = '3f20f986172550245477499b1b270117efb6103c1b2cacfa86781d6d301d8579'
TP.PINS = dict(TP.PINS, **CLOSURE)
TP.PINS.update({TP.PUB: PUB28,'tools/generic_sku_checkout/logic.py': GENERIC8,
                'evaluation/market-pricing-claude/frozen-publisher26.py': '89e56d060eb45d5219b93a879b9e6d01bad9e70b02948dda9616d6049abcdd71'})
TP.ISSUER = GENERIC8                              # registry must name the current generic@8 issuer
ACT = 'evaluation/market-pricing-claude/SNAPSHOT_ACTIVATION.json'
G02, TISSUE = TP.G02, 'Ge7c7a1f6'
U_G02, U_TIS = 'u-e5500db82f4b', 'u-dd53f4c44960'
KEYS = {'adapter_sha256': 'price_snapshot.py', 'child_sha256': 'price_snapshot_child.py',
        'producer_source_sha256': 'frozen/adaptive_price_refresh@4.logic.py',
        'original_bounds_sha256': 'adaptive_price_bounds.json'}


def canon(x): return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def write_activation(root, accepted):
    a = {k: TP.sha((root / f).read_bytes()) for k, f in KEYS.items()}
    a.update(schema='adaptive-price-snapshot-activation-v1', owner_message_id='1575301022505508996')
    if accepted:
        a.update(accepted=True, reader_sha256=TP.sha((root / 'price_reader.py').read_bytes()))
    else:
        a.update(accepted=False, generation_only=True)
    (root / ACT).parent.mkdir(parents=True, exist_ok=True)
    (root / ACT).write_text(json.dumps(a), encoding='utf-8')
    return a


def write_proposal(root, a, now, g02=7375, tissue=9692, grade='C'):
    raw = {'state': 'ok', 'prices': {G02: {'price': g02, 'unit': U_G02, 'grade': grade, 'basis': 'fallback'},
                                     TISSUE: {'price': tissue, 'unit': U_TIS, 'grade': grade, 'basis': 'fallback'}}}
    h = {k: a[k] for k in KEYS}
    h['raw_native_output_sha256'] = hashlib.sha256(canon(raw)).hexdigest()
    p = {'schema': 'adaptive-price-proposal-v1', 'status': 'accepted', 'generated_at': int(now), 'hashes': h,
         'raw_native_output': raw, 'ledger_status': {'state': 'ok', 'complete': True, 'error': None},
         'inventory_status': {'ok': True, 'fetched_at': int(now)},
         'prices': {s: {'price': v['price'], 'unit': v['unit'], 'grade': v['grade'], 'warranty_hours': 0}
                    for s, v in raw['prices'].items()}}
    (root / 'adaptive_price_proposal.json').write_text(json.dumps(p), encoding='utf-8')
    return p


class Display27(TP.Publisher):
    """All 50 inherited publish tests run in explicit staging (accepted=false, generation_only=true)."""
    def setUp(self):
        super().setUp()
        self.act = write_activation(self.root, accepted=False)

    def go_active(self, **kw):
        self.act = write_activation(self.root, accepted=True)
        self.now = time.time()
        write_proposal(self.root, self.act, self.now, **kw)
        self.units = [TP.unit(G02, U_G02, 'food', TP.FUTURE, 'C'), TP.unit(TP.OTHER, 'u-other', 'food', TP.FUTURE),
                      TP.unit(TISSUE, U_TIS, 'goods', None, 'C')]
        self.registry = {TISSUE: {'tool': 'generic_sku_checkout', 'logic_sha256': GENERIC8, 'price_credits': 20000,
                                  'journal_id': TP.JID, 'kind': 'goods'}}
        self.journals = {TISSUE: TP.journal(TISSUE)}
        self.catalog['items'].append({'sku': TISSUE, 'name': '화장지', 'list_price': 25000, 'kind': 'goods'})

    other0 = None

    def other(self, ps):
        o = self.by(ps, TP.OTHER); self.assertEqual(len(o), 1)
        row = {k: v for k, v in o[0].items() if not isinstance(v, float)}   # drop clock-derived float fields
        if Display27.other0 is None: Display27.other0 = row          # first observed legacy row (any mode)
        return row

    # test_neg_frozen_source_mismatch: v27 override (expected one inventory GET) removed; v28 checks the nested
    # frozen-card-publisher SHA before any HTTP, so the inherited zero-network assertion applies unchanged.
    def test_neg_frozen_source_mismatch_tampered_and_missing(self):
        p = self.root / 'evaluation/price-and-demand-claude/frozen-card-publisher.py'
        for mutate in (lambda: p.write_bytes(b'tampered'), p.unlink):
            with self.subTest(mutate=mutate):
                mutate()
                out, net, replaces, changed = self.publish()
                self.assertEqual((out, replaces, changed, net.calls), ({'ok': False, 'error': 'source_mismatch'}, [], [], []))

    def prices(self, ps): return {(p['sku'], p.get('unit')): p['price'] for p in ps}

    def reader_view(self):
        ns = {'__name__': 'price_reader', '__file__': str(self.root / 'price_reader.py')}
        exec(compile((self.root / 'price_reader.py').read_bytes(), 'price_reader.py', 'exec'), ns)
        return ns['state'](str(self.root), None, {U_G02: 'C', U_TIS: 'C', 'u-other': 'A'})

    # ---------- staging keeps validated legacy ----------
    def test_staging_keeps_legacy_g02_and_registry_price(self):
        self.go_active()
        write_activation(self.root, accepted=False)
        ps = self.ok()
        self.assertEqual(self.by(ps, G02)[0]['price'], 7500)
        self.assertEqual(self.by(ps, TISSUE)[0]['price'], 20000)
        self.assertEqual(self.other(ps), self.other0)

    # ---------- active ----------
    def test_active_uses_same_validated_proposal(self):
        self.go_active()
        mode, rp = self.reader_view()
        self.assertEqual((mode, rp), ('active', {G02: 7375, TISSUE: 9692}))
        ps = self.ok()
        g, t = self.by(ps, G02)[0], self.by(ps, TISSUE)[0]
        self.assertEqual((g['price'], t['price']), (rp[G02], rp[TISSUE]))
        self.assertEqual(g['tokrw'], 7375 * TP.CW / 10**18)
        self.assertEqual(t['tokrw'], 9692 * TP.CW / 10**18)
        self.assertEqual((t['unit'], t['grade'], t['kind'], t['expires_at']), (U_TIS, 'C', 'goods', None))
        self.assertEqual(self.other(ps), self.other0)       # unregistered normal legacy item retained
        self.assertNotIn(14500, [p.get('price') for p in ps]); self.assertNotIn(25000, [p.get('price') for p in ps])

    def assert_unpriced(self):
        ps = self.ok()
        self.assertEqual(self.by(ps, G02), []); self.assertEqual(self.by(ps, TISSUE), [])
        self.assertEqual(self.other(ps), self.other0)
        for p in ps: self.assertNotIn(p.get('price'), (7500, 20000, 14500, 25000))

    def test_active_missing_proposal_unprices(self):
        self.go_active(); (self.root / 'adaptive_price_proposal.json').unlink(); self.assert_unpriced()

    def test_active_corrupt_proposal_unprices(self):
        self.go_active(); (self.root / 'adaptive_price_proposal.json').write_bytes(b'{"schema": NaN'); self.assert_unpriced()

    def test_active_stale_proposal_unprices(self):
        self.go_active(); write_proposal(self.root, self.act, time.time() - 3601 - 120); self.assert_unpriced()

    def test_active_grade_changed_unprices(self):
        self.go_active()
        self.units = [TP.unit(G02, U_G02, 'food', TP.FUTURE, 'B'), TP.unit(TP.OTHER, 'u-other', 'food', TP.FUTURE),
                      TP.unit(TISSUE, U_TIS, 'goods', None, 'B')]
        self.assert_unpriced()

    def test_closed_activation_unprices(self):
        self.go_active(); (self.root / ACT).write_text('{"accepted": true}', encoding='utf-8'); self.assert_unpriced()

    def test_active_reader_pin_mismatch_unprices(self):
        self.go_active()
        a = json.loads((self.root / ACT).read_text(encoding='utf-8')); a['reader_sha256'] = '0' * 64
        (self.root / ACT).write_text(json.dumps(a), encoding='utf-8'); self.assert_unpriced()

    def test_bounds_changed_closes(self):
        self.go_active()
        b = self.root / 'adaptive_price_bounds.json'; b.write_bytes(b.read_bytes() + b' ')
        self.assert_unpriced()

    def test_reader_source_drift_no_write(self):
        self.go_active()
        r = self.root / 'price_reader.py'; r.write_bytes(r.read_bytes() + b'\n')
        out, net, replaces, changed = self.publish()
        self.assertEqual(out, {'ok': False, 'error': 'source_mismatch'}); self.assertEqual((replaces, changed), ([], []))

    def test_frozen26_drift_no_write(self):
        self.go_active()
        f = self.root / 'evaluation/market-pricing-claude/frozen-publisher26.py'; f.write_bytes(f.read_bytes() + b'\n')
        out, net, replaces, changed = self.publish()
        self.assertEqual(out, {'ok': False, 'error': 'source_mismatch'}); self.assertEqual((replaces, changed), ([], []))

    def test_active_malformed_registry_no_change(self):
        self.go_active(); self.registry = {'bad key': {}}
        out, net, replaces, changed = self.publish()
        self.assertFalse(out.get('ok')); self.assertEqual((replaces, changed), ([], []))

    def test_active_reserved_unit_excluded(self):
        self.go_active()
        self.journals = {TISSUE: TP.journal(TISSUE, {'t1': TP.reservation(TISSUE, U_TIS, 't1', 'SIGNED', 20000)})}
        ps = self.ok()
        self.assertEqual(self.by(ps, TISSUE), []); self.assertEqual(self.by(ps, G02)[0]['price'], 7375)

    def test_active_no_inventory_excludes(self):
        self.go_active(); self.units = []
        ps = self.ok(); self.assertEqual(ps, [])

    def test_active_generic_only_stock(self):
        self.go_active(); self.units = [TP.unit(TISSUE, U_TIS, 'goods', None, 'C')]
        ps = self.ok(); self.assertEqual(self.prices(ps), {(TISSUE, U_TIS): 9692})


FROZEN_V1 = 'evaluation/forum-engagement-claude/frozen-v1-source.py'
FORUM_PINS = dict(CLOSURE, **{'tools/forum_engagement/logic.py': FORUM5,
                              'evaluation/market-pricing-claude/frozen-forum3.py': '35b3a54fb3fbdf2b110949d98f36721a47e6fe28dc5021e23bb1df15e824bfa1',
                              FROZEN_V1: '937cff5a077520642f9a5ad76da33256ac9de59fb8513fabd6fd8888cf1cb2af'})
FNOW = 1795700000                                 # frozen v1 pins this unit's expiry 1795761495; keep before it


class FR(TP.R):
    def raise_for_status(self): pass


class Forum5(unittest.TestCase):
    def setUp(self):
        (HERE / 'fixture-runs').mkdir(exist_ok=True)
        self.root = Path(tempfile.mkdtemp(prefix='forum5-', dir=HERE / 'fixture-runs'))
        self.addCleanup(shutil.rmtree, self.root, True)
        for rel, pin in FORUM_PINS.items():
            self.assertEqual(TP.sha((ROOT / rel).read_bytes()), pin, rel)
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(ROOT / rel, self.root / rel)
        (self.root / 'kimchi_price_policy.json').write_text(json.dumps(
            {'schema': 'kimchi-price-policy-v1', 'sku': G02, 'price': 7500, 'currency': 'credits', 'owner_request': 'fixture'}), encoding='utf-8')
        (self.root / 'forum_engagement_audit.json').write_text(json.dumps({'logic_sha256': '35b3a54fb3fbdf2b110949d98f36721a47e6fe28dc5021e23bb1df15e824bfa1'}), encoding='utf-8')
        self.grade = 'C'
        self.act = write_activation(self.root, accepted=False)

    def go_active(self, **kw):
        self.act = write_activation(self.root, accepted=True); write_proposal(self.root, self.act, FNOW, **kw)

    def run_tool(self, args):
        inv = {'units': [TP.unit(G02, U_G02, 'food', 1795761495, self.grade)]}
        cat = [{'sku': G02, 'name': '총각김치', 'list_price': 14500, 'kind': 'food'}]
        calls, denied = [], []

        def get(url, params=None, headers=None, timeout=None, **k):
            path = url.split('market.fixture.invalid', 1)[-1]; calls.append(path)
            body = {'/api/inventory': inv, '/api/catalog': cat, '/api/forum': []}.get(path)
            if body is None: denied.append(url); raise AssertionError(url)
            return FR(200, copy.deepcopy(body))

        def deny(n):
            def f(*a, **k): denied.append(n); raise AssertionError(n)
            return f
        kit = TP.Kit()
        ps = [mock.patch.object(httpx, 'get', get), mock.patch.object(time, 'time', lambda: float(FNOW))]
        ps += [mock.patch.object(httpx, n, deny(n)) for n in ('post', 'put', 'patch', 'delete', 'request', 'stream', 'Client')]
        cwd = os.getcwd(); os.chdir(self.root)
        try:
            for p in ps: p.start()
            ns = {'__name__': 'tool_forum_engagement'}
            exec(compile((self.root / 'tools/forum_engagement/logic.py').read_bytes(), 'forum_engagement', 'exec'), ns)
            out = ns['run'](args, kit)
        finally:
            for p in ps: p.stop()
            os.chdir(cwd)
        self.assertEqual((kit.wallet_calls, denied), ([], []))
        return out, calls

    def facts(self):
        out, calls = self.run_tool({'mode': 'scan'})
        self.assertEqual(out.get('status'), 'ok', out)
        return out['facts']

    def assert_unpriced(self):
        out, _ = self.run_tool({'mode': 'scan'})               # scan stays ok but price facts are unavailable
        self.assertEqual((out.get('status'), list(out['facts'])), ('ok', ['unavailable']))
        for p in ('7500', '14500', '7375'): self.assertNotIn(p, json.dumps(out))

    def test_staging_legacy_price(self):
        self.assertEqual(self.facts()['price'], 7500)

    def test_active_price(self):
        self.go_active(); f = self.facts()
        self.assertEqual((f['price'], f['grade'], f['unit']), (7375, 'C', U_G02))

    def test_active_missing_proposal_holds(self):
        self.go_active(); (self.root / 'adaptive_price_proposal.json').unlink()
        self.assert_unpriced()

    def test_grade_changed_holds(self):
        self.go_active(); self.grade = 'B'
        self.assert_unpriced()

    def test_closed_activation_holds(self):
        (self.root / ACT).unlink()
        self.assert_unpriced()

    def test_post_unaudited_holds_without_post(self):
        self.go_active()
        out, calls = self.run_tool({'mode': 'post', 'kind': 'ad', 'text': 'fixture'})
        self.assertEqual(out.get('status'), 'hold')

    def test_frozen_drift_holds(self):
        f = self.root / 'evaluation/market-pricing-claude/frozen-forum3.py'; f.write_bytes(f.read_bytes() + b'\n')
        out, calls = self.run_tool({'mode': 'scan'})
        self.assertEqual(out, {'status': 'hold', 'reason': 'source hash mismatch'}); self.assertEqual(calls, [])

    def test_testing_guard(self):
        kit = TP.Kit(); kit.testing = True
        ns = {}; exec(compile((ROOT / 'tools/forum_engagement/logic.py').read_bytes(), 'f', 'exec'), ns)
        self.assertEqual(ns['run']({}, kit), {'status': 'test_guard'})


if __name__ == '__main__':
    suite = unittest.TestSuite()
    for c in (Display27, Forum5): suite.addTests(unittest.defaultTestLoader.loadTestsFromTestCase(c))
    res = unittest.TextTestRunner(verbosity=1).run(suite)
    fails = {t.id(): tb.strip().splitlines()[-1] for t, tb in res.failures + res.errors}
    (HERE / 'RESULT-DISPLAY-TESTS.json').write_text(json.dumps({
        'at': int(time.time()), 'test_sha256': TP.sha(Path(__file__).read_bytes()), 'ran': res.testsRun,
        'failed': fails, 'publisher_pins': TP.PINS, 'forum_pins': FORUM_PINS}, ensure_ascii=False, indent=1), encoding='utf-8')
    sys.exit(0 if res.wasSuccessful() else 1)
