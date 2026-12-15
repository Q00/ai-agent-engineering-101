"""AUTOBUY_FOODRECON_20261202 tests: food cert rule (official check_accept semantics) + evidence-bound reconcile on a
COPY of the live ledger (the live DB is opened read-only for the backup only). Chain evidence is passed in through
FOODRECON_EVIDENCE (json file, fetched read-only from the official RPC); without it the reconcile tests are skipped."""
import copy, json, os, sqlite3, tempfile, unittest
from pathlib import Path

import owner_batch as ob

LIVE_DB = Path(ob.__file__).resolve().parents[3] / '.kit' / 'recurring_trade_100_v1.sqlite3'
EV = os.environ.get('FOODRECON_EVIDENCE')


def ledger_copy():
    d = tempfile.mkdtemp(prefix='frc_')
    dst = Path(d) / 'l.sqlite3'
    src = sqlite3.connect(LIVE_DB.as_uri() + '?mode=ro', uri=True)
    out = sqlite3.connect(str(dst))
    src.backup(out); src.close(); out.close()
    return dst


def unit3_facts(con):
    return json.loads(con.execute('select facts from batch_outcomes where intent_id = 3').fetchone()[0])


class FoodCert(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = sqlite3.connect(LIVE_DB.as_uri() + '?mode=ro', uri=True)
        cls.f3 = unit3_facts(c)
        cls.f2 = json.loads(c.execute('select facts from batch_outcomes where intent_id = 2').fetchone()[0])
        c.close()
        cls.mkt = ob.hold_market_address()

    def test_real_food_cert_with_null_grade_accepted(self):
        self.assertIsNone(ob.hold_cert_problem(self.f3['inventory_unit'], 'Gfb75cab6', 'food', self.mkt))

    def test_real_goods_cert_still_accepted(self):
        self.assertIsNone(ob.hold_cert_problem(self.f2['inventory_unit'], 'G51cdde1a', 'goods', self.mkt))

    def test_goods_cert_null_grade_refused(self):
        u = copy.deepcopy(self.f2['inventory_unit']); u['cert']['cert']['grade'] = None
        self.assertEqual(ob.hold_cert_problem(u, 'G51cdde1a', 'goods', self.mkt), 'cert_grade_binding')

    def test_food_unit_grade_not_market_grade_refused(self):
        u = copy.deepcopy(self.f3['inventory_unit']); u['grade'] = 'S'
        self.assertEqual(ob.hold_cert_problem(u, 'Gfb75cab6', 'food', self.mkt), 'cert_grade_binding')

    def test_food_expiry_tamper_refused(self):
        u = copy.deepcopy(self.f3['inventory_unit']); u['expires_at'] = u['expires_at'] + 3600
        self.assertEqual(ob.hold_cert_problem(u, 'Gfb75cab6', 'food', self.mkt), 'cert_expiry_binding')

    def test_food_cert_grade_forged_refused_by_signature(self):
        u = copy.deepcopy(self.f3['inventory_unit']); u['cert']['cert']['grade'] = 'B'
        self.assertEqual(ob.hold_cert_problem(u, 'Gfb75cab6', 'food', self.mkt), 'cert_signature')


@unittest.skipUnless(EV, 'FOODRECON_EVIDENCE not given')
class Reconcile(unittest.TestCase):
    def setUp(self):
        self.ev = json.loads(Path(EV).read_text(encoding='utf-8'))
        self.db = ledger_copy()
        self.con = ob.connect(self.db)
        self.before = ob.ledger_status(self.con)
        self.rec = {'accepted': True, 'scope': 'test'}

    def tearDown(self):
        self.con.close()

    def test_before_is_one_unresolved(self):
        self.assertEqual(self.before['unresolved'], 1)

    def test_install_then_reconcile_resolves_and_stays_spent(self):
        proof = ob.install_reconciles(self.con, self.rec, 1.0)
        self.assertTrue(all(n == 'batch_guard' or n.startswith('batch_liability_') for n in proof['replaced_triggers']))
        self.assertEqual(ob.ledger_status(self.con), self.before)          # install alone changes nothing
        ob.reconcile_unit(self.con, 3, self.ev, 2.0)
        after = ob.ledger_status(self.con)
        self.assertEqual(after['unresolved'], 0)
        self.assertEqual(after['committed_wei'], self.before['committed_wei'])
        self.assertEqual(self.con.execute("select status from batch_outcomes where intent_id = 3").fetchone()[0], 'unknown')
        names = ob._tables(self.con)
        sql = ob._unresolved([('batch_units', 'batch_outcomes')], voids=True, recons=True)
        self.assertEqual(self.con.execute('select ' + sql).fetchone()[0], 0)
        self.assertIn('batch_reconciles', names)
        self.assertEqual(self.con.execute('pragma integrity_check').fetchone()[0], 'ok')

    def test_live_trigger_text_matches_after_install(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        live = dict(self.con.execute("select name, sql from sqlite_master where type = 'trigger'").fetchall())
        new = ob._trigger_stmts(ob.batch_ddl('amend_intents' in ob._tables(self.con), voids=True, recons=True))
        self.assertEqual(live['batch_guard'], 'CREATE TRIGGER' + new['batch_guard'].strip()[len('create trigger'):])

    def test_reconcile_twice_refused(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        ob.reconcile_unit(self.con, 3, self.ev, 2.0)
        with self.assertRaises(ob.Halt):
            ob.reconcile_unit(self.con, 3, self.ev, 3.0)

    def test_reconcile_confirmed_unit_refused(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        with self.assertRaisesRegex(ob.Halt, 'recon_unit_not_signed_unknown'):
            ob.reconcile_unit(self.con, 2, self.ev, 2.0)

    def test_reconcile_voided_presign_unit_refused(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        with self.assertRaisesRegex(ob.Halt, 'recon_unit_not_signed_unknown'):
            ob.reconcile_unit(self.con, 1, self.ev, 2.0)

    def test_tampered_evidence_refused(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        for k, v in (('tx_value_wei', str(10 ** 18)), ('receipt_status', 0), ('tx_nonce', 8),
                     ('inventory_unit', 'u-01bc1130a878'), ('tx_hash', '0x' + '0' * 64),
                     ('tx_from', '0x' + '1' * 40)):
            e = dict(self.ev, **{k: v})
            with self.assertRaisesRegex(ob.Halt, 'recon_evidence_mismatch'):
                ob.reconcile_unit(self.con, 3, e, 2.0)
        with self.assertRaisesRegex(ob.Halt, 'recon_evidence_shape'):
            ob.reconcile_unit(self.con, 3, dict(self.ev, extra=1), 2.0)

    def test_direct_insert_bypassing_code_refused_by_trigger(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("insert into batch_reconciles values (2, ?, '{}', 'x', 1)", (ob.RECON_REASON,))
        ob.reconcile_unit(self.con, 3, self.ev, 2.0)
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("delete from batch_reconciles")

    def test_install_twice_refused(self):
        ob.install_reconciles(self.con, self.rec, 1.0)
        with self.assertRaisesRegex(ob.Halt, 'reconciles_already_installed'):
            ob.install_reconciles(self.con, self.rec, 1.0)


if __name__ == '__main__':
    unittest.main(verbosity=2)
