"""Final-correction negative tests: forum adapter strictness, known tables, duplicate outcomes, advisory readiness,
fee-inclusive price safety, native permission parsing. Tempdirs only; root opened read-only via base fixtures."""
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE))
from test_automation_parallel import (ap, ffa, sr, NOW, CAT, unit, fixture_db, fixture_root, RAW, DECISION,  # noqa
                                      QUOTE, ROW, _h)


class AdapterStrict(unittest.TestCase):
    def test_modules_are_stage(self):
        for m in (ap, ffa):
            self.assertEqual(Path(m.__file__).resolve().parent, STAGE)

    def test_food_without_expiry_invalid_other_valid_kept(self):
        a = ffa.facts_adapter({'units': [unit('u-n', 'OTHER1', None), unit('u-ok', 'G02f9f99c', NOW + 9)]}, CAT, NOW)
        st = {f['unit']: f for f in a['units']}
        self.assertEqual(st['u-n']['status'], 'invalid')
        self.assertFalse(st['u-n']['promotional'])
        self.assertIn('expiry_required_food', st['u-n']['reasons'])
        self.assertEqual(a['promotional_units'], ['u-ok'])
        self.assertFalse(a['complete'])
        self.assertTrue(a['skus']['ZERO1']['zero_stock'])

    def test_goods_without_expiry_valid(self):
        cat = [dict(sku='GD1', name='g', list_price=5, kind='goods')]
        a = ffa.facts_adapter({'units': [dict(unit='u-g', sku='GD1', kind='goods', expires_at=None, grade='B')]},
                              cat, NOW)
        self.assertEqual(a['promotional_units'], ['u-g'])
        self.assertIsNone(a['units'][0]['checkout_eligible'])
        self.assertTrue(a['units'][0]['facts_only'])

    def test_kind_and_grade_strict(self):
        cat = CAT + [dict(sku='MIX', name='m', list_price=3, kind='goods'), dict(sku='NK', name='n', list_price=3)]
        units = [dict(unit('u-k', 'OTHER1', NOW + 9), kind='weird'), unit('u-gd', 'OTHER1', NOW + 9, grade='D'),
                 unit('u-z', 'OTHER1', NOW + 9, grade='Z'), unit('u-mx', 'MIX', NOW + 9), unit('u-nk', 'NK', NOW + 9),
                 unit('u-ok', 'OTHER1', NOW + 9, grade='C')]
        a = ffa.facts_adapter({'units': units}, cat, NOW)
        st = {f['unit']: f for f in a['units']}
        for u in ('u-k', 'u-gd', 'u-z', 'u-mx', 'u-nk'):
            self.assertEqual(st[u]['status'], 'invalid', u)
            self.assertFalse(st[u]['promotional'], u)
        self.assertIn('grade_invalid', st['u-gd']['reasons'])
        self.assertIn('kind_mismatch', st['u-mx']['reasons'])
        self.assertEqual(a['promotional_units'], ['u-ok'])
        self.assertEqual(a['status'], 'partial')

    def test_duplicate_catalog_zero_units_not_complete(self):
        cat = CAT + [dict(sku='ZERO1', name='zero2', list_price=11, kind='food')]
        a = ffa.facts_adapter({'units': [unit('u-o', 'OTHER1', NOW + 9)]}, cat, NOW)
        self.assertFalse(a['complete'])
        self.assertEqual(a['status'], 'partial')
        self.assertIn('ambiguous_catalog_sku:ZERO1', a['diagnostics'])
        self.assertTrue(a['skus']['ZERO1']['ambiguous_catalog'])
        self.assertEqual(a['promotional_units'], ['u-o'])
        self.assertFalse(a['stock_is_reservation_proof'])


class TablesAndOutcomes(unittest.TestCase):
    def test_known_amendment_tables_only(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 'k.sqlite3')
            fixture_db(db, extra=['create table scope_amendment(x)', 'create table snapshots(x)'])
            self.assertEqual(ap.db_check_only(db)['holds'], [])
            db2 = os.path.join(d, 'k2.sqlite3')
            fixture_db(db2, extra=['create table scope_amendment(x)', 'create table other_liability(x)'])
            self.assertIn('unknown_liability_tables', ap.db_check_only(db2)['holds'])

    def test_duplicate_outcome_counted_once_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            db = os.path.join(d, 'dup.sqlite3')
            con = sqlite3.connect(db)
            con.executescript(
                "create table authority(id integer primary key, scope text, init_id text, created real);"
                f"insert into authority values (1, 's', '{ap.ORIGINAL_INIT}', 1);"
                "create table intents(id integer primary key, cycle_id text, sku text, quote_id text, total_wei text,"
                " status text, created real);"
                "create table outcomes(intent_id integer, status text, tx_hash text, recorded real);"
                "insert into intents values (1, 'c', 'S', 'q', '7', 'D', 1);"
                "insert into outcomes values (1, 'confirmed', '0xa', 1);"
                "insert into outcomes values (1, 'confirmed', '0xb', 1);")
            con.commit()
            con.close()
            s = ap.db_check_only(db)
            self.assertEqual(s['spent_wei'], '7')
            self.assertIn('unknown_liability', s['holds'])

    def test_admission_labelled_fixture_only(self):
        self.assertEqual(ap.ADMISSION_STATUS, 'fixture_interface_only_not_production_authority')
        self.assertIn('FIXTURE INTERFACE ONLY', ap.admission_tx.__doc__)


class AdvisoryReadiness(unittest.TestCase):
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
        return ap.advisory_candidate_readiness(**a)

    def perm(self, text):
        (Path(self.root) / sr.GENERIC_CHECKOUT_PERMISSION).write_text(text, encoding='utf-8')

    def test_positive_is_advisory_never_authorization(self):
        r = self.ready()
        self.assertEqual(r['holds'], [])
        self.assertTrue(r['ready'])
        self.assertFalse(r['authorization_verified'])
        self.assertFalse(r['execution_allowed'])
        self.assertFalse(r['business_success'])
        self.assertIs(ap.newsku_readiness, ap.advisory_candidate_readiness)
        self.assertFalse(self.ready(decision=dict(DECISION, sku=None))['execution_allowed'])

    def test_principal_only_quote_holds(self):
        q = dict(sku='SKUNEW1', quote_id='q-acc-1', credits=40, accepted=True)
        r = self.ready(quote=q)
        self.assertFalse(r['ready'])
        self.assertIn('all_in_cost_missing', r['holds'])
        self.assertIn('all_in_cost_missing', self.ready(quote=dict(QUOTE, all_in_includes=['fees', 'gas']))['holds'])
        self.assertIn('all_in_cost_missing', self.ready(quote=dict(QUOTE, all_in_cost_credits=45.0))['holds'])

    def test_fees_loss_holds(self):
        r = self.ready(decision=dict(DECISION, resale_credits=258))     # 258*99//100-210 = 45, not > 45
        self.assertIn('resale_net_not_above_all_in_cost', r['holds'])
        self.assertFalse(r['ready'])
        self.assertTrue(self.ready(decision=dict(DECISION, resale_credits=259))['ready'])   # 46 > 45

    def test_all_in_inconsistent_and_lifetime_all_in(self):
        self.assertIn('all_in_inconsistent', self.ready(quote=dict(QUOTE, all_in_wei=39 * 10**15))['holds'])
        self.assertIn('all_in_inconsistent', self.ready(quote=dict(QUOTE, all_in_wei=46 * 10**15))['holds'])
        r = self.ready(db_status=dict(self.st, remaining_wei=str(44 * 10**15)))   # principal 40 fits, all-in 44.5 not
        self.assertIn('global_cap', r['holds'])
        st = dict(self.st)
        del st['remaining_wei']
        self.assertIn('remaining_unknown', self.ready(db_status=st)['holds'])

    def test_permission_tmp_lock_identity_pay(self):
        base = 'demand_checkout_records/SKUNEW1.json'
        self.perm(f'write: [{base}]\nidentity: shop\ncapabilities: [sign_jwt]\n')
        self.assertIn('checkout_tmp_lock_ungranted', self.ready()['holds'])
        full = f'write: [{base}, {base}.tmp, {base}.lock]\n'
        self.perm(full + 'capabilities: [sign_jwt]\n')
        self.assertIn('shop_identity_missing', self.ready()['holds'])
        self.perm(full + 'identity: shop\n')
        self.assertIn('sign_jwt_capability_missing', self.ready()['holds'])
        self.perm(full + 'identity: shop\ncapabilities: [sign_jwt, pay]\n')
        r = self.ready()
        self.assertIn('pay_capability_not_allowed', r['holds'])
        self.assertFalse(r['ready'])

    def test_tiny_parser_refuses_general_yaml(self):
        nested = 'write: [a]\nwallet:\n  identity: shop\n'
        self.assertEqual(ap.permission_problems(nested, 'SKUNEW1', use_yaml=False), ['permission_yaml_unparseable'])
        self.assertEqual(ap.permission_problems('write: [[x]]\n', 'SKUNEW1', use_yaml=False),
                         ['permission_yaml_unparseable'])
        self.assertEqual(ap.permission_problems(': : :\n\t- [', 'SKUNEW1'), ['permission_yaml_unparseable'])

    def test_yaml_nested_wallet_if_available(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest('yaml not installed; tiny parser refuses nesting (tested above)')
        b = 'demand_checkout_records/SKUNEW1.json'
        t = f'write: [{b}, {b}.tmp, {b}.lock]\nwallet: {{identity: shop, capabilities: [sign_jwt]}}\n'
        self.assertEqual(ap.permission_problems(t, 'SKUNEW1'), [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
