"""r12 (owner chat "+100 (총 200)"): staged owner_batch.install_cap on a COPY of the live ledger.
The 100 text is byte-identical to the live triggers, the swap only widens the cap, rows are untouched, and the
effective cap falls back to 100 whenever the cap row or trigger text disagrees."""
import sqlite3, sys, tempfile, time, types, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
D = HERE.parent / 'OWNER_BATCH_1575881874717548565'
LIVE_DB = HERE.parents[2] / '.kit' / 'recurring_trade_100_v1.sqlite3'
sys.path[:0] = [str(D)]


def load_staged(name):
    m = types.ModuleType(name)
    m.__file__ = str(D / (name + '.py'))                # resolve HERE/ROOT exactly like the live file
    sys.modules[name] = m
    exec(compile((HERE / 'staged' / (name + '.py')).read_text(encoding='utf-8'), m.__file__, 'exec'), m.__dict__)
    return m


ob = load_staged('owner_batch')


def copy_db():
    p = Path(tempfile.mkdtemp()) / 'ledger.sqlite3'
    s = sqlite3.connect(LIVE_DB.as_uri() + '?mode=ro', uri=True); d = sqlite3.connect(str(p))
    s.backup(d); s.close(); d.close()
    return p


REC = {'accepted': True, 'approved_by': 'test'}


class Cap200(unittest.TestCase):
    def setUp(self):
        self.db = copy_db()
        self.con = ob.connect(self.db)

    def tearDown(self):
        self.con.close()

    def test_default_text_equals_live(self):
        names = ob._tables(self.con)
        self.assertTrue(ob._cap_text_ok(self.con, names, ob.CAP_WEI))
        self.assertFalse(ob._cap_text_ok(self.con, names, ob.LIFETIME_WEI))
        self.assertEqual(ob.lifetime_cap_wei(self.con), 100 * 10 ** 18)

    def test_install_widens_only(self):
        before = ob.ledger_status(self.con)
        proof = ob.install_cap(self.con, REC, time.time())
        after = ob.ledger_status(self.con)
        self.assertEqual(sorted(proof['replaced_triggers']), sorted(n for n in ob._tables(self.con)
                                                                    if n == 'batch_guard' or n.startswith('batch_liability_')))
        self.assertEqual(after['committed_wei'], before['committed_wei'])
        self.assertEqual(after['unresolved'], before['unresolved'])
        self.assertEqual(after['remaining_wei'] - before['remaining_wei'], 100 * 10 ** 18)
        g = self.con.execute("select sql from sqlite_master where name = 'batch_guard'").fetchone()[0]
        self.assertIn('lifetime 200 tOKRW', g); self.assertIn('> 200000000 or', g); self.assertNotIn('> 100000000 or', g)
        self.assertEqual(self.con.execute('pragma integrity_check').fetchone()[0], 'ok')
        with self.assertRaises(ob.Halt):
            ob.install_cap(self.con, REC, time.time())
        with self.assertRaises(sqlite3.DatabaseError):
            self.con.execute("update batch_cap_install set to_wei = '1'")

    def test_refuses_unaccepted(self):
        with self.assertRaises(ob.Halt):
            ob.install_cap(self.con, {'accepted': False}, time.time())
        self.assertEqual(ob.lifetime_cap_wei(self.con), ob.CAP_WEI)

    def test_fallback_when_trigger_text_drifts(self):
        ob.install_cap(self.con, REC, time.time())
        sql = self.con.execute("select sql from sqlite_master where name = 'batch_liability_intents'").fetchone()[0]
        self.con.execute('drop trigger batch_liability_intents'); self.con.execute(sql.replace('exceeded (incl. batch)', 'x'))
        self.assertEqual(ob.lifetime_cap_wei(self.con), ob.CAP_WEI)

    def test_continuous_approval_source(self):
        src = (HERE / 'staged' / 'continuous_owner_buy.py').read_text(encoding='utf-8')
        self.assertIn("'lifetime_cap_wei': str(ob.LIFETIME_WEI)", src)
        self.assertIn("if a.get('budget_increase') != BUDGET_INCREASE:", src)
        self.assertNotIn("'budget_increase': False", src)


if __name__ == '__main__':
    unittest.main(verbosity=2)
