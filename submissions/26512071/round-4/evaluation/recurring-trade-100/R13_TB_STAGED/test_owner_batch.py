"""Isolated tests (tmp sqlite, FakeKit). No real auth, quote, reservation or pay."""
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SCOPE = HERE.parent / 'SCOPE_EXPANSION_1575830041672032368'
sys.path[:0] = [str(HERE), str(ROOT), str(SCOPE)]
import owner_batch as ob  # noqa: E402
import recurring_trade_guard as rg  # noqa: E402
import scope_amendment_guard as sa  # noqa: E402

T0 = 1_800_000_000.0
INIT = ob.ORIGINAL_INIT_ID
CAT, DEM = 'c' * 64, 'd' * 64
# fixture copy of the original immutable init marker (<db>.init.json) for the fixture authority row
ANCHOR = dict(scope=rg.SCOPE, init_id=INIT, db=Path(ob.DB_REL).name)


def make_db(path, amend=True):
    con = sqlite3.connect(path, isolation_level=None)
    con.executescript(rg.SCHEMA)
    con.execute('insert into authority values (1, ?, ?, ?)', (rg.SCOPE, INIT, T0 - 10000))
    if amend:
        for s in sa.DDL:
            con.execute(s)
    con.close()
    return ob.connect(path)


def old_intent(con, table, total_wei, created, q='oq1', nonce='900', address='0x' + '1' * 40, chain_id=1):
    cols = [r[1] for r in con.execute(f'pragma table_info({table})') if r[1] != 'id']
    vals = {c: f'{c}-{q}' for c in cols}
    vals.update(cycle_id=f'cy-{q}', sku='Ge7c7a1f6', cycle_seq=1, quote_id=q, review_slot=int(created // 1800),
                prior_settlement=None, credits='1', address=address, chain_id=chain_id, nonce=nonce,
                total_wei=str(total_wei), status='presign', signed_hash=None, created=created, signed_at=None)
    for k in ('catalog_snapshot_id', 'demand_snapshot_id', 'market_decision_id'):
        vals.pop(k, None)
    cols = [c for c in cols if c in vals]
    con.execute(f"insert into {table}({','.join(cols)}) values ({','.join('?' * len(cols))})",
                [vals[c] for c in cols])


def decision(lease, nonce, **kw):
    d = dict(schema=ob.DECISION_SCHEMA, lease_id=lease, server_nonce=nonce, catalog_snapshot_sha256=CAT,
             demand_source_sha256=DEM, demand_source_id='demand-1', demand_kind='customer_request', sku='Gnew1',
             customer_explicit_qty=None, customer_conditions=dict(grade=None, max_credits=None, min_life_s=None),
             proposed_purchase_qty=2, proposed_purchase_qty_label=ob.QTY_LABEL, resale_credits=5000,
             rationale='market AI')
    d.update(kw)
    return 'MARKET AI response:\n' + json.dumps(d)


class FakeKit:
    fixture = True                       # explicit fixture kit (no signer in the loop)

    def __init__(self, now, total=1000, grade='A', fail=None):
        self.now, self.total, self.grade, self.fail, self.n, self.paid = now, total, grade, fail, 0, []

    def quote(self, sku):
        self.n += 1
        return dict(qid=f'q{self.n}', total=self.total, deadline=int(self.now()) + 60, address='0x' + 'a' * 40,
                    chain_id=1, nonce=100 + self.n, unit=dict(sku=sku, unit=f'u-{self.n}', kind='goods',
                                                              grade=self.grade, expires_at=None))

    def pay(self, qid):
        if self.fail == 'pay':
            raise TimeoutError
        self.paid.append(qid)
        return '0x' + qid.rjust(64, '0')

    def confirm(self, qid):
        if self.fail == 'confirm':
            raise ConnectionError
        i = int(qid[1:])
        return dict(qid=qid, unit=f'u-{i}', sku='Gnew1', grade=self.grade, expires_at=None,
                    cost=self.total + (1 if self.fail == 'cost' else 0))


class Base(unittest.TestCase):
    amend = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'r.sqlite3'
        self.con = make_db(self.path, self.amend)
        self.t = T0
        ob.install(self.con, INIT, {'owner': '1575881874717548565', 'accepted': True}, self.t, anchor=ANCHOR)
        ob.open_lease(self.con, 'L1', 10, self.t, 3600)

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def clock(self):
        self.t += 1
        return self.t

    def dec(self, **kw):
        n = ob.issue_nonce(self.con, 'L1', CAT, DEM, self.t)
        return ob.record_decision(self.con, decision('L1', n, **kw), self.t)

    def run_(self, did, kit=None, budget=None, ready=None):
        kit = kit or FakeKit(lambda: self.t)
        return ob.run_batch(self.con, kit, did, gas_reserve_credits=10, max_gas_wei=10**14,
                            fresh_budget=budget or (lambda: dict(fresh=True, remaining_wei=ob.CAP_WEI)),
                            readiness=ready or (lambda s, f: True), clock=self.clock), kit


class TestPositive(Base):
    def test_two_sequential_same_sku_units(self):
        r, kit = self.run_(self.dec())
        self.assertEqual([x['unit_index'] for x in r], [1, 2])
        self.assertEqual(kit.paid, ['q1', 'q2'])
        st = ob.ledger_status(self.con)
        self.assertEqual(st['committed_wei'], 2 * (1000 * 10**15 + 10**14))
        self.assertEqual(st['unresolved'], 0)

    def test_null_customer_qty_stays_null(self):
        did = self.dec()
        self.assertIsNone(self.con.execute('select customer_explicit_qty from batch_decisions where id=?',
                                           (did,)).fetchone()[0])


class TestNegative(Base):
    def test_pay_unknown_halts_and_blocks_all_routes(self):
        with self.assertRaisesRegex(ob.Halt, 'pay_outcome_UNKNOWN'):
            self.run_(self.dec(), kit=FakeKit(lambda: self.t, fail='pay'))
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'unresolved/UNKNOWN batch'):
            old_intent(self.con, 'intents', 10**15, self.t + 5000)
        with self.assertRaisesRegex(ob.Halt, 'UNKNOWN'):
            self.run_(self.dec(demand_source_id='demand-2'))

    def test_confirm_unknown(self):
        with self.assertRaisesRegex(ob.Halt, 'confirm_UNKNOWN'):
            self.run_(self.dec(), kit=FakeKit(lambda: self.t, fail='confirm'))
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)

    def test_actual_cost_mismatch(self):
        with self.assertRaisesRegex(ob.Halt, 'facts_mismatch'):
            self.run_(self.dec(), kit=FakeKit(lambda: self.t, fail='cost'))

    def test_fresh_budget_unknown(self):
        with self.assertRaisesRegex(ob.Halt, 'fresh_budget_unknown'):
            self.run_(self.dec(), budget=lambda: dict(fresh=False, remaining_wei=10**20))

    def test_insufficient_budget(self):
        with self.assertRaisesRegex(ob.Halt, 'insufficient'):
            self.run_(self.dec(), budget=lambda: dict(fresh=True, remaining_wei=10**17))

    def test_cap_enforced_in_sql_too(self):
        old_intent(self.con, 'intents', ob.CAP_WEI - 10**15, self.t - 4000)
        self.con.execute("insert into outcomes values (1, 'confirmed', 'h', ?)", (self.t,))
        with self.assertRaisesRegex(ob.Halt, 'insufficient|lifetime'):
            self.run_(self.dec())

    def test_quote_mismatch_grade(self):
        with self.assertRaisesRegex(ob.Halt, 'grade_mismatch'):
            self.run_(self.dec(customer_conditions=dict(grade='S', max_credits=None, min_life_s=None)))

    def test_customer_budget(self):
        with self.assertRaisesRegex(ob.Halt, 'over_customer_budget'):
            self.run_(self.dec(customer_conditions=dict(grade=None, max_credits=500, min_life_s=None)))

    def test_life_unverifiable(self):
        with self.assertRaisesRegex(ob.Halt, 'remaining_life_unverifiable'):
            self.run_(self.dec(customer_conditions=dict(grade=None, max_credits=None, min_life_s=3600)))

    def test_explicit_qty_overrun(self):
        with self.assertRaisesRegex(ob.Halt, 'exceeds_explicit'):
            self.dec(customer_explicit_qty=1, proposed_purchase_qty=2)

    def test_explicit_qty_sql_bound(self):
        did = self.dec(customer_explicit_qty=1, proposed_purchase_qty=1)
        self.run_(did)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'proposed finite qty'):
            ob._admit(self.con, 'L1', did, 2, 'Gnew1', dict(qid='qx', total=1, address='0x' + 'b' * 40, chain_id=1,
                                                             nonce=7), 1, self.t + 1)

    def test_duplicate_source_and_nonce_replay(self):
        n = ob.issue_nonce(self.con, 'L1', CAT, DEM, self.t)
        ob.record_decision(self.con, decision('L1', n), self.t)
        with self.assertRaisesRegex(ob.Halt, 'replay'):
            ob.record_decision(self.con, decision('L1', n, demand_source_id='other'), self.t)
        n2 = ob.issue_nonce(self.con, 'L1', CAT, DEM, self.t)
        with self.assertRaisesRegex(ob.Halt, 'duplicate_source'):
            ob.record_decision(self.con, decision('L1', n2), self.t)

    def test_nonce_expired_and_binding(self):
        n = ob.issue_nonce(self.con, 'L1', CAT, DEM, self.t, ttl=10)
        with self.assertRaisesRegex(ob.Halt, 'nonce_expired'):
            ob.record_decision(self.con, decision('L1', n), self.t + 11)
        n = ob.issue_nonce(self.con, 'L1', CAT, DEM, self.t)
        with self.assertRaisesRegex(ob.Halt, 'binding'):
            ob.record_decision(self.con, decision('L1', n, catalog_snapshot_sha256='e' * 64), self.t)
        with self.assertRaisesRegex(ob.Halt, 'nonce_unknown'):
            ob.record_decision(self.con, decision('L1', 'bn-forged'), self.t)

    def test_non_demand_refused(self):
        for k in ('purchase_refusal', 'seller_ad', 'past_settlement'):
            with self.assertRaisesRegex(ob.Halt, 'not_customer_demand'):
                self.dec(demand_kind=k)

    def test_infinite_qty_refused(self):
        for p in (0, 10**9, 2.0, None):
            with self.assertRaisesRegex(ob.Halt, 'proposed_qty_not_finite'):
                self.dec(proposed_purchase_qty=p)

    def test_readiness_missing_halts(self):
        with self.assertRaisesRegex(ob.Halt, 'readiness_missing:no_native'):
            self.run_(self.dec(), ready=lambda s, f: 'no_native_price_floor_for_Gnew1')

    def test_spacing_vs_original_route_preserved(self):
        old_intent(self.con, 'intents', 10**15, self.t - 100)
        self.con.execute("insert into outcomes values (1, 'confirmed', 'h', ?)", (self.t,))
        with self.assertRaisesRegex(ob.Halt, 'periodic spacing'):
            self.run_(self.dec())

    def test_old_routes_spaced_after_batch_and_quote_reuse(self):
        self.run_(self.dec())
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'since last batch'):
            old_intent(self.con, 'intents', 10**15, self.t + 10, q='fresh')
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'quote/nonce already used by the batch'):
            old_intent(self.con, 'amend_intents', 10**15, self.t + 4000, q='q1')

    def test_old_route_counts_batch_cap(self):
        self.run_(self.dec())
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'lifetime'):
            old_intent(self.con, 'intents', ob.CAP_WEI - 10**15, self.t + 4000, q='big')

    def test_immutable_and_no_old_object_changed(self):
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute('delete from batch_amendment')
        trig = {r[0] for r in self.con.execute("select name from sqlite_master where type='trigger'")}
        self.assertTrue({'global_guard_intents', 'global_guard_amend', 'intents_one_transition'} <= trig)

    def test_install_refuses_foreign_init(self):
        p = Path(self.tmp.name) / 'x.sqlite3'
        c = make_db(p)
        with self.assertRaisesRegex(ob.Halt, 'init_id mismatch'):
            ob.install(c, 'init-other', {}, T0)
        c.close()


class TestNoAmendTables(Base):
    amend = False

    def test_positive_without_scope_amendment(self):
        r, _ = self.run_(self.dec())
        self.assertEqual(len(r), 2)


CHILD = r'''
import sys, time, sqlite3
sys.path[:0] = sys.argv[3].split("|")
import owner_batch as ob
con = ob.connect(sys.argv[1], timeout=5)
t0 = float(sys.argv[2])
while time.time() < t0: pass
try:
    ob._admit(con, "L1", 1, 1, "Gnew1", dict(qid="c" + sys.argv[4], total=1, address="0x" + "c" * 40, chain_id=1,
              nonce=int(sys.argv[4])), 1, 1800000002.0)
    print("ADMITTED")
except sqlite3.IntegrityError as e:
    print("REFUSED", e)
'''


class TestConcurrency(Base):
    def test_two_os_processes_one_admission(self):
        import time
        self.dec()
        self.con.close()
        start = time.time() + 1.0
        ps = [subprocess.Popen([sys.executable, '-c', CHILD, str(self.path), str(start),
                                '|'.join(map(str, (HERE, ROOT, SCOPE))), str(i)], stdout=subprocess.PIPE, text=True)
              for i in (1, 2)]
        outs = [p.communicate(timeout=30)[0] for p in ps]
        self.con = ob.connect(self.path)
        self.assertEqual(sum('ADMITTED' in o for o in outs), 1, outs)
        self.assertEqual(self.con.execute('select count(*) from batch_units').fetchone()[0], 1)


import native_transport as ntx  # noqa: E402
from eth_account import Account  # noqa: E402

KEY = '0x' + '11' * 32
ACCT = Account.from_key(KEY)
PAY_TO = '0x' + '44' * 20


def native_q(qid, total=1000):
    return dict(qid=qid, total=total, pay=dict(to=PAY_TO, wei=str(total * 10**15), data='0xab'),
                native_source_sha256='f' * 64, unit=dict(sku='Gnew1', unit='u-' + qid, kind='goods', grade='A',
                                                          expires_at=None))


def legacy_tx(nonce, total=1000):
    return {'chainId': ntx.gbg.CHAIN_ID, 'nonce': nonce, 'to': PAY_TO, 'value': total * 10**15, 'data': b'\xab',
            'gas': 21000, 'gasPrice': 10**9}


class Counting:
    def __init__(self, a):
        self.a, self.address, self.calls = a, a.address, 0

    def sign_transaction(self, tx):
        self.calls += 1
        return self.a.sign_transaction(tx)


class TestLedgerClosureInstall(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = make_db(Path(self.tmp.name) / 'i.sqlite3')

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def test_rejects_accepted_false_and_missing_anchor(self):
        with self.assertRaisesRegex(ob.Halt, 'install_record_not_accepted'):
            ob.install(self.con, INIT, {'accepted': False}, T0, anchor=ANCHOR)
        with self.assertRaisesRegex(ob.Halt, 'install_record_not_accepted'):
            ob.install(self.con, INIT, {}, T0, anchor=ANCHOR)
        with self.assertRaisesRegex(ob.Halt, 'anchor'):
            ob.install(self.con, INIT, {'accepted': True}, T0)
        with self.assertRaisesRegex(ob.Halt, 'anchor'):
            ob.install(self.con, INIT, {'accepted': True}, T0, anchor=dict(ANCHOR, init_id='0' * 32))
        self.assertNotIn('batch_amendment', ob._tables(self.con))

    def test_rejects_altered_original_initialization(self):
        self.con.execute('drop trigger intents_one_transition')
        with self.assertRaisesRegex(ob.Halt, 'original initialization schema'):
            ob.install(self.con, INIT, {'accepted': True}, T0, anchor=ANCHOR)

    def test_native_schema_in_same_migration_and_rows_unchanged(self):
        old_intent(self.con, 'intents', 10**15, T0 - 4000)
        proof = ob.install(self.con, INIT, {'accepted': True}, T0, anchor=ANCHOR)
        self.assertEqual(proof['original_rows_sha256_before'], proof['original_rows_sha256_after'])
        self.assertTrue(proof['native_schema_in_same_tx'])
        self.assertTrue({'batch_pay_bindings', 'batch_tx_intents', 'batch_tx_intent_guard'} <= ob._tables(self.con))


class TestLedgerClosureQty(Base):
    def lease2(self, **kw):
        ob.open_lease(self.con, 'L2', 30, self.t, 3600)
        n = ob.issue_nonce(self.con, 'L2', CAT, DEM, self.t)
        return ob.record_decision(self.con, decision('L2', n, **kw), self.t)

    def test_no_arbitrary_20_cap(self):
        r, kit = self.run_(self.lease2(proposed_purchase_qty=25, demand_source_id='demand-25'))
        self.assertEqual(len(r), 25)
        self.assertEqual(len(kit.paid), 25)

    def test_unit_all_in_budget_bounds_the_batch(self):
        with self.assertRaisesRegex(ob.Halt, 'insufficient'):
            self.run_(self.dec(proposed_purchase_qty=5, resale_credits=50000), kit=FakeKit(lambda: self.t, total=40000))
        self.assertEqual(self.con.execute('select count(*) from batch_units').fetchone()[0], 2)

    def test_source_duplicate_ledger_checked_before_reuse(self):
        self.run_(self.dec())
        did2 = self.lease2()                          # same demand-1 in another lease
        kit = FakeKit(lambda: self.t)
        with self.assertRaisesRegex(ob.Halt, 'demand_source_already_consumed'):
            self.run_(did2, kit=kit)
        self.assertEqual(kit.n, 0)
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'already consumed'):
            ob._admit(self.con, 'L2', did2, 1, 'Gnew1', dict(qid='qd', total=1, address='0x' + 'd' * 40,
                                                             chain_id=1, nonce=55), 1, self.t + 1)


class TestLedgerClosureSigner(Base):
    def admit_native(self, qid='nq1'):
        did = self.dec()
        return ob._admit(self.con, 'L1', did, 1, 'Gnew1', native_q(qid), 10**15, self.t + 1)

    def test_caller_placeholder_never_trusted(self):
        q = dict(native_q('nq1'), address=ACCT.address, chain_id=ntx.gbg.CHAIN_ID, nonce=5)
        did = self.dec()
        uid = ob._admit(self.con, 'L1', did, 1, 'Gnew1', q, 10**15, self.t + 1)
        self.assertEqual(self.con.execute('select address, chain_id, nonce from batch_units where id=?',
                                          (uid,)).fetchone(), ('native:shop', 0, 'presign:nq1'))

    def test_actual_nonce_cross_unique_vs_original_and_bound(self):
        old_intent(self.con, 'intents', 10**15, self.t - 4000, q='o5', nonce='5', address=ACCT.address.lower(),
                       chain_id=ntx.gbg.CHAIN_ID)
        self.con.execute("insert into outcomes values (1, 'confirmed', 'h', ?)", (self.t,))
        uid = self.admit_native()
        led, acct = ntx.BatchLedger(self.path, lambda: self.t + 2), Counting(ACCT)
        with self.assertRaisesRegex(ntx.gbg.GuardRejected, 'actual nonce already used'):
            led.sign(acct, legacy_tx(5), (PAY_TO, 10**18, b'\xab'))
        self.assertEqual(acct.calls, 0)                  # mismatch => no signature, no pay
        self.assertEqual(self.con.execute('select count(*) from batch_tx_intents').fetchone()[0], 0)
        signed = led.sign(acct, legacy_tx(6), (PAY_TO, 10**18, b'\xab'))
        self.assertEqual(acct.calls, 1)
        h = '0x' + bytes(signed.hash).hex()
        self.assertEqual(self.con.execute('select address, chain_id, nonce, status, signed_hash from batch_units '
                                          'where id=?', (uid,)).fetchone(),
                         (ACCT.address, ntx.gbg.CHAIN_ID, '6', 'signed', h))
        self.con.execute("insert into batch_outcomes values (?, 'confirmed', ?, '{}', ?)", (uid, h, self.t + 3))
        with self.assertRaisesRegex(sqlite3.IntegrityError, 'quote/nonce already used by the batch'):
            old_intent(self.con, 'intents', 10**15, self.t + 9000, q='o6', nonce='6', address=ACCT.address.lower(),
                       chain_id=ntx.gbg.CHAIN_ID)
        with self.assertRaises(sqlite3.IntegrityError):         # identity frozen after binding
            self.con.execute("update batch_units set nonce = '99' where id = ?", (uid,))

    def test_bad_value_or_tx_mismatch_signs_nothing(self):
        self.admit_native()
        led, acct = ntx.BatchLedger(self.path, lambda: self.t + 2), Counting(ACCT)
        with self.assertRaises(ntx.gbg.GuardRejected):
            led.sign(acct, legacy_tx(8, total=999), (PAY_TO, 999 * 10**15, b'\xab'))
        with self.assertRaises(ntx.gbg.GuardRejected):
            led.sign(acct, legacy_tx(8), (PAY_TO, 10**18, b'\xac'))
        self.assertEqual(acct.calls, 0)


RACE = r'''
import sys, time, sqlite3
sys.path[:0] = sys.argv[3].split("|")
import test_owner_batch as tb
t0, role, db = float(sys.argv[2]), sys.argv[4], sys.argv[1]
while time.time() < t0: pass
try:
    if role == "old":
        con = tb.ob.connect(db, timeout=10)
        con.execute("begin immediate")
        tb.old_intent(con, "intents", 10**15, tb.T0 + 9000, q="race", nonce="7", address=tb.ACCT.address, chain_id=tb.ntx.gbg.CHAIN_ID)
        con.execute("commit")
        print("OLD_ADMITTED")
    else:
        tb.ntx.BatchLedger(db, lambda: tb.T0 + 2, timeout=10).sign(tb.ACCT, tb.legacy_tx(7), (tb.PAY_TO, 10**18, b"\xab"))
        print("NEW_SIGNED")
except Exception as e:
    print("REFUSED", type(e).__name__, e)
'''


class TestLedgerClosureRace(Base):
    def test_two_os_processes_old_and_new_route_same_nonce(self):
        import time
        did = self.dec()
        ob._admit(self.con, 'L1', did, 1, 'Gnew1', native_q('nq1'), 10**15, self.t + 1)
        self.con.close()
        start = time.time() + 1.5
        ps = [subprocess.Popen([sys.executable, '-c', RACE, str(self.path), str(start),
                                '|'.join(map(str, (HERE, ROOT, SCOPE))), role], stdout=subprocess.PIPE, text=True)
              for role in ('old', 'new')]
        outs = [p.communicate(timeout=60)[0] for p in ps]
        self.con = ob.connect(self.path)
        wins = sum(('ADMITTED' in o) or ('SIGNED' in o) for o in outs)
        self.assertEqual(wins, 1, outs)
        rows = sum(self.con.execute(f"select count(*) from {t} where nonce = '7'").fetchone()[0]
                   for t in ('intents', 'batch_tx_intents'))
        self.assertEqual(rows, 1, outs)


if __name__ == '__main__':
    unittest.main(verbosity=2)
