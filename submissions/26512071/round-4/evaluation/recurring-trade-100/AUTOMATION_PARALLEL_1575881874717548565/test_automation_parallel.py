"""Isolated tests for automation_parallel.py + forum_facts_adapter.py. Writes only to tempdirs; root/oldstage are
opened read-only (sqlite mode=ro, frozen source read as text). sys.path is rebound to THIS stage first."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import time
import types
import unittest

sys.dont_write_bytecode = True
STAGE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get('AP_ROOT') or STAGE.parents[2])   # mutant runs copy STAGE to a tempdir
sys.path[:0] = [str(STAGE), str(ROOT)]
import automation_parallel as ap  # noqa: E402
import forum_facts_adapter as ffa  # noqa: E402
import scope_routing as sr  # noqa: E402

FROZEN = ROOT / 'evaluation' / 'forum-engagement-claude' / 'frozen-v1-source.py'
NOW = 1795790000


def _h(b):
    return hashlib.sha256(b).hexdigest()


class ModuleIdentity(unittest.TestCase):
    def test_tested_modules_are_stage_files(self):
        for m in (ap, ffa, sr):
            self.assertEqual(Path(m.__file__).resolve().parent, STAGE, m.__name__)


# ------------------------------------------------------------------ fixtures
def fixture_db(path, init=ap.ORIGINAL_INIT, extra=()):
    con = sqlite3.connect(path)
    con.executescript(f"""
      create table authority(id integer primary key check(id = 1), scope text not null, init_id text not null,
                             created real not null);
      insert into authority values (1, 'recurring_trade_100_v1', '{init}', 1);
      create table intents(id integer primary key, cycle_id text, sku text, quote_id text, total_wei text,
                           status text, created real);
      create table outcomes(intent_id integer primary key, status text check(status = 'confirmed'), tx_hash text,
                            recorded real);
      create table oneoff_intents(id integer primary key, cycle_id text, sku text, quote_id text, total_wei text,
                                  status text, created real, quantity integer default 1);
      create table oneoff_outcomes(intent_id integer primary key, status text, tx_hash text, recorded real);
    """)
    for sql in extra:
        con.execute(sql)
    con.commit()
    con.close()


def fixture_root(d, sku='SKUNEW1', quote_id='q-acc-1', cost=40, perm=True, approval=True):
    d = Path(d)
    (d / 'tools/generic_sku_checkout').mkdir(parents=True)
    if perm:
        (d / sr.GENERIC_CHECKOUT_PERMISSION).write_text(
            f'write: [demand_checkout_records/OLD.json, demand_checkout_records/{sku}.json, '
            f'demand_checkout_records/{sku}.json.tmp, demand_checkout_records/{sku}.json.lock]\n'
            'identity: shop\ncapabilities: [sign_jwt]\n', encoding='utf-8')
    (d / sr.PRICE_BOUNDS).write_text(json.dumps({'below_cost_liquidation': False, 'skus': {sku: dict(
        kind='goods', offered_warranty_hours=0, ceiling_credits=400, cost_basis_quote_id=quote_id,
        cost_basis_credits=cost)}}), encoding='utf-8')
    (d / sr.PRICE_APPROVAL).parent.mkdir(parents=True)
    (d / sr.PRICE_APPROVAL).write_text(json.dumps({'initial_eligible_skus': [sku] if approval else []}),
                                       encoding='utf-8')
    return d


RAW = b'{"scope_decision": {"sku": "SKUNEW1", "obs": ["forum:12"], "resale_credits": 300}}'
DECISION = dict(sku='SKUNEW1', obs=['forum:12'], resale_credits=300, conditions={})
QUOTE = dict(sku='SKUNEW1', quote_id='q-acc-1', credits=40, accepted=True, all_in_cost_credits=45,
             all_in_wei=44_500 * 10**12, all_in_includes=['fees', 'gas', 'storage'])
ROW = dict(sku='SKUNEW1', kind='goods', list_price=55, name='x', shelf_hours=None)


class NewSkuReadiness(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.root = fixture_root(self.t.name)
        self.db = os.path.join(self.t.name, 'r.sqlite3')
        fixture_db(self.db)
        self.st = ap.db_check_only(self.db)

    def tearDown(self):
        self.t.cleanup()

    def ready(self, **kw):
        a = dict(root=self.root, decision=DECISION, provenance='official-market-ai:scope_restock_100b',
                 raw_artifact=RAW, artifact_sha256=_h(RAW), quote=QUOTE, catalog_row=ROW, db_status=self.st)
        a.update(kw)
        return ap.newsku_readiness(**a)

    def test_positive_fixture_official_artifact_ready_but_not_business_success(self):
        r = self.ready()
        self.assertEqual(r['holds'], [])
        self.assertTrue(r['ready'])
        self.assertFalse(r['business_success'])

    def test_negatives(self):
        cases = {
            'decision_not_official_market_ai': dict(provenance='engineered:policy'),
            'official_raw_artifact_sha_mismatch': dict(artifact_sha256='0' * 64),
            'cost_basis_not_same_accepted_quote': dict(quote=dict(QUOTE, quote_id='q-other')),
            'accepted_quote_required': dict(quote=dict(QUOTE, accepted=False)),
            'below_cost_resale': dict(decision=dict(DECISION, resale_credits=39)),
            'market_ai_price_missing': dict(decision=dict(DECISION, resale_credits=None)),
            'resale_above_registered_ceiling': dict(decision=dict(DECISION, resale_credits=401)),
            'catalog_row_not_decided_sku': dict(catalog_row=dict(ROW, sku='OTHER')),
            'db_status_hold': dict(db_status=dict(self.st, ok=False)),
        }
        for want, kw in cases.items():
            r = self.ready(**kw)
            self.assertFalse(r['ready'], want)
            self.assertIn(want, r['holds'], want)

    def test_native_permission_and_scope_missing_hold(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.ready(root=fixture_root(d, perm=False, approval=False))
            self.assertIn('generic_checkout_unregistered', r['holds'])
            self.assertIn('native_permission_file_missing', r['holds'])
            self.assertIn('price_integration_scope', r['holds'])

    def test_never_substitutes_sku(self):
        r = self.ready(decision=dict(DECISION, sku=None))
        self.assertEqual(r['ready'], False)
        self.assertIn('decision_sku_missing', r['holds'])


class SameDbStatus(unittest.TestCase):
    def test_unknown_and_cap_and_init(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 'a.sqlite3')
            fixture_db(db, extra=["insert into intents values (1,'c','S','q','5000',  'PENDING', 1)"])
            s = ap.db_check_only(db)
            self.assertIn('unknown_liability', s['holds'])
            self.assertTrue(s['unchanged'])
            db2 = os.path.join(d, 'b.sqlite3')
            fixture_db(db2, init='deadbeef', extra=[
                f"insert into intents values (1,'c','S','q','{ap.CAP_WEI}','DONE',1)",
                "insert into outcomes values (1,'confirmed','0xa',1)", 'create table mystery(x)'])
            s2 = ap.db_check_only(db2)
            self.assertEqual(set(s2['holds']), {'init_anchor_mismatch', 'global_cap_exhausted',
                                                'unknown_liability_tables'})

    def test_migration_check(self):
        b = dict(init=[ap.ORIGINAL_INIT], spent_wei='10', intents=1)
        self.assertEqual(ap.migration_check(b, dict(b)), [])
        self.assertIn('init_not_preserved', ap.migration_check(b, dict(b, init=['x'])))
        self.assertIn('liabilities_changed_by_migration', ap.migration_check(b, dict(b, spent_wei='0')))

    def test_original_db_check_only_readonly(self):
        p = ROOT / ap.ORIGINAL_DB
        if not p.is_file():
            self.skipTest('original DB absent')
        before = _h(p.read_bytes())
        s = ap.db_check_only(p)
        self.assertEqual(s['init'], [ap.ORIGINAL_INIT])
        self.assertTrue(s['unchanged'])
        self.assertEqual(_h(p.read_bytes()), before)
        print('ORIGINAL_DB_STATUS', json.dumps(s, sort_keys=True))


class FakeKit:
    def __init__(self, testing):
        self.testing = testing


class FakeRPC:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def pay(self, quote_id, wei):
        self.calls.append((quote_id, wei))
        if self.fail:
            raise TimeoutError('rpc')
        return '0x' + hashlib.sha256(quote_id.encode()).hexdigest()


class SharedExecutor(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.db = os.path.join(self.t.name, 'x.sqlite3')
        fixture_db(self.db)

    def tearDown(self):
        self.t.cleanup()

    def args(self, **kw):
        a = dict(route='recurring', sku='SKUNEW1', decision_id=7, quote_id='q1', total_wei=40 * ap.CREDIT_WEI,
                 meta={'unsold_units_for_sku': 0})
        a.update(kw)
        return a

    def test_sdk_forge_testing_first(self):
        for a in ({}, None):
            r = ap.fixture_executor_run(a, FakeKit(True), self.db, FakeRPC(), NOW)
            self.assertNotEqual(r['reason'], 'invalid_args')
            self.assertEqual(r['status'], 'test_ok')
            self.assertEqual(ap.validate_exec_result(r), [])          # independent shared-schema check
        r = ap.fixture_executor_run({}, FakeKit(False), self.db, FakeRPC(), NOW)
        self.assertEqual((r['status'], r['reason']), ('refused', 'invalid_args'))
        self.assertEqual(ap.validate_exec_result(r), [])

    def test_real_flow_positive_then_cadence_and_unknown(self):
        rpc = FakeRPC()
        r = ap.fixture_executor_run(self.args(route='original'), FakeKit(False), self.db, rpc, NOW)
        self.assertEqual(r['status'], 'ok', r)
        self.assertEqual(ap.validate_exec_result(r), [])
        self.assertEqual(rpc.calls, [('q1', 40 * ap.CREDIT_WEI)])
        r2 = ap.fixture_executor_run(self.args(route='original', quote_id='q2'), FakeKit(False), self.db, rpc,
                                     NOW + 10)
        self.assertEqual((r2['status'], r2['reason']), ('hold', 'recurring_cadence'))
        r3 = ap.fixture_executor_run(self.args(route='original', quote_id='q3'), FakeKit(False), self.db,
                                     FakeRPC(fail=True), NOW + ap.CADENCE_S)
        self.assertTrue(r3['reason'].startswith('outcome_unknown'))
        r4 = ap.fixture_executor_run(self.args(route='oneoff', quote_id='q4', meta={'owner_batch_id': 'b'}),
                                     FakeKit(False), self.db, FakeRPC(), NOW + 4000)
        self.assertEqual((r4['status'], r4['reason']), ('hold', 'unknown_liability'))   # unknown halts ALL routes
        self.assertEqual(ap.db_check_only(self.db, ap.ORIGINAL_INIT)['holds'], ['unknown_liability'])

    def test_oneoff_metadata_cannot_bypass_recurring(self):
        for meta in ({'owner_batch_id': 'b', 'unsold_units_for_sku': 0}, {'this_batch_only': True},
                     {'quantity': 3, 'unsold_units_for_sku': 0}):
            r = ap.fixture_executor_run(self.args(route='original', meta=meta), FakeKit(False), self.db,
                                        FakeRPC(), NOW)
            self.assertEqual(r['status'], 'hold', meta)
        r = ap.fixture_executor_run(self.args(route='original', meta={'unsold_units_for_sku': 1}), FakeKit(False),
                                    self.db, FakeRPC(), NOW)
        self.assertEqual(r['reason'], 'unsold_per_sku_bound')

    def test_global_cap_shared_across_routes(self):
        con = sqlite3.connect(self.db)
        con.execute("insert into oneoff_intents values (1,'o','S','qo',?, 'DONE', 1, 3)", (str(ap.CAP_WEI - 10),))
        con.execute("insert into oneoff_outcomes values (1,'confirmed','0xo',1)")
        con.commit()
        con.close()
        r = ap.fixture_executor_run(self.args(route='original'), FakeKit(False), self.db, FakeRPC(), NOW)
        self.assertEqual(r['reason'], 'global_cap')

    def test_schema_rejects_disguised_success(self):
        bad = ap.exec_result('ok', units=1, total_wei=1, tx_hash=None)
        self.assertIn('ok_requires_units_tx_nontest', ap.validate_exec_result(bad))
        self.assertIn('ok_requires_units_tx_nontest',
                      ap.validate_exec_result(ap.exec_result('ok', units=1, tx_hash='0x', test=True)))
        self.assertEqual(ap.validate_exec_result({'status': 'ok'}), ['keys'])


# ------------------------------------------------------------------ forum facts
def unit(u, sku, exp, grade='A', **kw):
    return dict(unit=u, sku=sku, kind='food', expires_at=exp, grade=grade, **kw)


CAT = [dict(sku='G02f9f99c', name='target', list_price=30, kind='food'),
       dict(sku='OTHER1', name='other', list_price=25, kind='food'),
       dict(sku='ZERO1', name='zero', list_price=10, kind='food')]


def run_legacy(inventory, catalog, now):
    """Execute the literal frozen source (read as text, never modified) with a fake httpx, in a temp cwd."""
    src = FROZEN.read_text(encoding='utf-8')
    assert "if len(us)!=1 or len(cs)!=1: raise ValueError('unit/catalog mismatch')" in src.splitlines()[65]
    fake = types.ModuleType('httpx')

    class Resp:
        def __init__(self, j):
            self.j = j

        def raise_for_status(self):
            pass

        def json(self):
            return self.j

    fake.get = lambda url, **kw: Resp({'/api/inventory': inventory, '/api/catalog': catalog}.get(
        url.split('fixture.invalid')[1], []))
    kit = types.SimpleNamespace(testing=False, market='http://fixture.invalid', name='shop', token=lambda r: 'x')
    old_mod, old_cwd, old_time = sys.modules.get('httpx'), os.getcwd(), time.time
    with tempfile.TemporaryDirectory() as d:
        try:
            sys.modules['httpx'] = fake
            os.chdir(d)
            time.time = lambda: now
            g = {'__name__': 'frozen_fixture'}
            exec(compile(src, str(FROZEN), 'exec'), g)
            return g['run']({'mode': 'scan'}, kit)
        finally:
            time.time = old_time
            os.chdir(old_cwd)
            if old_mod is None:
                sys.modules.pop('httpx', None)
            else:
                sys.modules['httpx'] = old_mod


class ForumFacts(unittest.TestCase):
    def test_frozen_source_hash_pinned(self):
        pin = json.loads((STAGE / 'PARALLEL_BASELINE.json').read_text(encoding='utf-8'))['root_sources']
        self.assertEqual(_h(FROZEN.read_bytes()), pin['evaluation\\forum-engagement-claude\\frozen-v1-source.py'])

    def test_legacy_missing_target_breaks_whole_facts_adapter_keeps_other(self):
        inv = {'units': [unit('u-other1', 'OTHER1', NOW + 86400)]}
        legacy = run_legacy(inv, CAT, NOW)
        self.assertEqual(legacy['facts'], {'unavailable': 'unit/catalog mismatch'})
        a = ffa.facts_adapter(inv, CAT, NOW)
        self.assertEqual(a['promotional_units'], ['u-other1'])
        self.assertEqual(a['legacy_target']['status'], 'missing')
        self.assertTrue(a['skus']['ZERO1']['zero_stock'])
        self.assertTrue(a['skus']['G02f9f99c']['zero_stock'])
        self.assertEqual(a['status'], 'complete')
        self.assertIsNone(a['skus']['OTHER1']['checkout_eligible'])

    def test_legacy_expired_target_breaks_whole_facts_adapter_marks_expired(self):
        inv = {'units': [unit('u-e5500db82f4b', 'G02f9f99c', 1795761495), unit('u-other1', 'OTHER1', NOW + 1)]}
        legacy = run_legacy(inv, CAT, NOW)                         # NOW > 1795761495: target already expired
        self.assertEqual(legacy['facts'], {'unavailable': 'invalid facts'})
        a = ffa.facts_adapter(inv, CAT, NOW)
        st = {f['unit']: f for f in a['units']}
        self.assertEqual(st['u-e5500db82f4b']['status'], 'expired')
        self.assertFalse(st['u-e5500db82f4b']['promotional'])
        self.assertEqual(a['promotional_units'], ['u-other1'])

    def test_legacy_valid_target_still_works(self):
        inv = {'units': [unit('u-e5500db82f4b', 'G02f9f99c', 1795761495)]}
        legacy = run_legacy(inv, CAT, 1795761495 - 100)
        self.assertEqual(legacy['facts']['unit'], 'u-e5500db82f4b')

    def test_ambiguous_partial_held(self):
        cat = CAT + [dict(sku='OTHER1', name='dup', list_price=26, kind='food')]
        inv = {'units': [unit('u-a', 'OTHER1', NOW + 9), unit('u-b', 'ZERO1', NOW + 9),
                         unit('u-b', 'ZERO1', NOW + 9), unit('u-c', 'G02f9f99c', NOW + 9, reserved=True),
                         unit('u-d', 'G02f9f99c', NOW + 9), unit('u-e', 'NOCAT', NOW + 9)]}
        a = ffa.facts_adapter(inv, cat, NOW)
        st = {}
        for f in a['units']:
            st.setdefault(f['unit'], set()).add(f['status'])
        self.assertEqual(st['u-a'], {'ambiguous'})
        self.assertEqual(st['u-b'], {'ambiguous'})
        self.assertEqual(st['u-c'], {'held'})
        self.assertEqual(st['u-d'], {'valid'})
        self.assertEqual(st['u-e'], {'invalid'})
        self.assertEqual((a['status'], a['complete'], a['partial']), ('partial', False, True))
        self.assertEqual(a['promotional_units'], ['u-d'])

    def test_requires_trusted_now_and_bad_capture(self):
        with self.assertRaises(ValueError):
            ffa.facts_adapter({'units': []}, [], None)
        self.assertEqual(ffa.facts_adapter(None, [], NOW)['status'], 'unavailable')


if __name__ == '__main__':
    unittest.main(verbosity=2)
