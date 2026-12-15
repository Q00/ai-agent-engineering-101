"""AUTOBUY_RESUME_20261202 acceptance (owner chat 2026-12-02 "Yes, resolve it" / "Yes, build it").
Fixture-only (tmp sqlite, actual Signer.do -> maroo.pay with ephemeral keys and fake HTTP RPC). No network, no live DB.
Covers: evidence-bound void of a never-signed presign unit (spend + unresolved release, immutability, refusals),
resumed admission/signing after the void, the 1200-credit gas reserve, the sale-open card rule and the
zero-admission classification."""
import sqlite3
import unittest

import test_owner_hold as H
from test_owner_hold import ob, nt, NOW, never
import PARENT_NEXT_WINDOW_RUN as R
import continuous_owner_buy as C

REC = {'accepted': True, 'approved_by': 'fixture'}


class Void(H.Hold):
    def stuck(self):
        """Two confirmed units (nonces 0,1 signed), then one native unit stuck presign by a pay failure."""
        self.market = H.Market(NOW, self.mkey)                      # one market: distinct quote ids across runs
        r, _ = self.run_(self.decide(), market=self.market, readiness=never)
        self.assertEqual(len(r), 2)
        self.pay_fail = True
        self.halts(self.decide(demand_source_id='d2'), 'pay_outcome_UNKNOWN', market=self.market)
        self.pay_fail = False
        uid, qid = self.con.execute("select id, quote_id from batch_units where status = 'presign'").fetchone()
        return uid, qid

    def evidence(self, qid, latest=2, pending=2):
        return dict(chain_id=450815, shop_address=self.signer.keys['shop'].address, rpc_latest_nonce=latest,
                    rpc_pending_nonce=pending, observed_at=NOW, quote_id=qid, rpc_url='https://fixture.invalid',
                    note='fixture')

    def test_void_releases_spend_and_unknown_then_buying_resumes(self):
        uid, qid = self.stuck()
        unit_total = 10**18 + 10**15
        before = ob.ledger_status(self.con)
        self.assertEqual((before['unresolved'], before['committed_wei']), (1, 3 * unit_total))
        self.halts(self.decide(demand_source_id='d3'), 'UNKNOWN/unresolved', market=self.market)          # still all-stop before void
        proof = ob.install_voids(self.con, REC, NOW)
        self.assertEqual(proof['replaced_triggers'], ['batch_guard', 'batch_liability_intents'])
        self.assertEqual(proof['rows_sha256_before'], proof['rows_sha256_after'])
        ob.void_unit(self.con, uid, self.evidence(qid), NOW)
        after = ob.ledger_status(self.con)
        self.assertEqual((after['unresolved'], after['committed_wei']), (0, 2 * unit_total))
        # the voided unit can never be signed, confirmed or changed
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("insert into batch_outcomes values (?, 'unknown', null, x'00', ?)", (uid, NOW))
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("update batch_units set status = 'signed', signed_hash = '0x1', signed_at = 1 "
                             "where id = ?", (uid,))
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("delete from batch_voids")
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("update batch_voids set reason = 'x'")
        # buying resumes: admission trigger and the batch signer ignore the voided presign unit
        r, _ = self.run_(self.decide(demand_source_id='d4'), market=self.market, readiness=never)
        self.assertEqual(len(r), 2)
        st = ob.ledger_status(self.con)
        self.assertEqual((st['unresolved'], st['committed_wei']), (0, 4 * unit_total))
        self.assertEqual(self.con.execute("select status from batch_units where id = ?", (uid,)).fetchone(),
                         ('presign',))

    def test_void_refused_when_chain_nonce_not_explained(self):
        uid, qid = self.stuck()
        ob.install_voids(self.con, REC, NOW)
        for latest, pending in ((3, 3), (2, 3), (1, 1)):
            with self.assertRaises(ob.Halt) as cm:
                ob.void_unit(self.con, uid, self.evidence(qid, latest, pending), NOW)
            self.assertIn('void_chain_nonce_not_explained', str(cm.exception))
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)

    def test_void_refused_for_signed_or_wrong_unit_and_bad_evidence(self):
        uid, qid = self.stuck()
        ob.install_voids(self.con, REC, NOW)
        q1 = self.con.execute('select quote_id from batch_units where id = 1').fetchone()[0]
        with self.assertRaises(ob.Halt) as cm:
            ob.void_unit(self.con, 1, self.evidence(q1), NOW)                 # confirmed + signed unit
        self.assertIn('void_refused', str(cm.exception))
        with self.assertRaises(ob.Halt):
            ob.void_unit(self.con, uid, self.evidence('q-other'), NOW)       # quote binding
        bad = self.evidence(qid)
        bad.pop('note')
        with self.assertRaises(ob.Halt):
            ob.void_unit(self.con, uid, bad, NOW)                            # evidence shape
        self.assertEqual(self.count('batch_voids'), 0)

    def test_void_refused_after_signing_started(self):
        uid, qid = self.stuck()
        ob.install_voids(self.con, REC, NOW)
        self.con.execute("drop trigger batch_tx_intents_no_delete")          # fixture: fake a reached-signing row
        self.con.execute("insert into batch_tx_intents(unit_id, address, chain_id, nonce, to_addr, value, gas, "
                         "fee_kind, max_fee, priority_fee, data_hex, total_wei, preimage, preimage_sha256, "
                         "native_source_sha256, status, created) values (?, '0xabc', 1, '99', '0x1', '1', '1', "
                         "'legacy', '1', '0', '0x', '1', x'00', 'p', 's', 'presign', 1)", (uid,))
        with self.assertRaises(ob.Halt) as cm:
            ob.void_unit(self.con, uid, self.evidence(qid), NOW)
        self.assertIn('void_refused', str(cm.exception))

    def test_install_voids_refuses_twice_and_on_trigger_drift(self):
        ob.install_voids(self.con, REC, NOW)
        with self.assertRaises(ob.Halt):
            ob.install_voids(self.con, REC, NOW)

    def test_install_voids_refuses_drifted_trigger_text(self):
        sql = self.con.execute("select sql from sqlite_master where name = 'batch_guard'").fetchone()[0]
        self.con.execute('drop trigger batch_guard')
        self.con.execute(sql.replace('begin', 'begin ', 1))
        with self.assertRaises(ob.Halt) as cm:
            ob.install_voids(self.con, REC, NOW)
        self.assertIn('void_trigger_text_drift', str(cm.exception))
        self.assertNotIn('batch_voids', ob._tables(self.con))

    def test_install_voids_refuses_unaccepted_record(self):
        with self.assertRaises(ob.Halt):
            ob.install_voids(self.con, {'accepted': False}, NOW)


class GasAndCard(unittest.TestCase):
    def test_gas_reserve_covers_observed_official_gas(self):
        observed_fee = 94575 * 12 // 10 * 9 * 10**12            # GAS_PREFLIGHT historical estimate x 9000 gwei
        self.assertEqual(R.GAS_RESERVE_CREDITS, C.GAS_RESERVE_CREDITS)
        self.assertGreater(R.GAS_RESERVE_CREDITS * ob.CREDIT_WEI, observed_fee)
        self.assertLess(R.GAS_RESERVE_CREDITS * ob.CREDIT_WEI, 2 * observed_fee)

    def test_card_rule(self):
        kleenex = {'sku': 'Ge7c7a1f6', 'unit': 'u-dd53f4c44960', 'price': 10000, 'grade': 'C'}
        self.assertIsNone(R.card_problem({'maintenance': True, 'products': []}))
        self.assertIsNone(R.card_problem({'maintenance': False, 'products': [kleenex]}))
        for bad in ({'maintenance': False, 'products': []}, {'maintenance': True, 'products': [kleenex]},
                    {'maintenance': False, 'products': [kleenex, dict(kleenex, unit='u-held')]},
                    {'maintenance': False, 'products': [dict(kleenex, sku='Gother')]}, {'products': []}):
            self.assertEqual(R.card_problem(bad), 'public_card_not_closed_hold_or_known_sale')


import test_parent_next_window as PNW


class RunnerApproval(PNW.Env):
    def test_runner_approval_binds_all_hold_sources_and_gas_reserve(self):
        R.run(True)
        a = self.approvals[0]
        self.assertEqual(a['install_hold']['source_sha256'], ob.source_sha256_now())
        self.assertIn('gas_receipts.py', a['install_hold']['source_sha256'])
        self.assertEqual((a['gas_reserve_credits'], a['max_gas_wei']),
                         (R.GAS_RESERVE_CREDITS, R.GAS_RESERVE_CREDITS * ob.CREDIT_WEI))


class Classify(unittest.TestCase):
    def rb(self, committed, unresolved=0):
        return {'ledger': {'committed_wei': committed, 'remaining_wei': ob.CAP_WEI - committed,
                           'unresolved': unresolved}, 'paid_batch_units': 0, 'hold_receipts': []}

    def test_pre_admission_halt_is_blocked_not_latched(self):
        out = {'state': 'execution_returned_verify_receipts', 'execution': {'ok': False, 'detail': 'gas_preflight:x'}}
        self.assertEqual(C.classify(out, self.rb(5), self.rb(5))[0], 'blocked')

    def test_spend_change_or_unknown_still_latches(self):
        out = {'state': 'execution_returned_verify_receipts', 'execution': {'ok': False}}
        self.assertEqual(C.classify(out, self.rb(5), self.rb(6))[0], 'latch')
        self.assertEqual(C.classify(out, self.rb(5), self.rb(5, unresolved=1))[0], 'latch')
        self.assertEqual(C.classify({'state': 'halted_no_automatic_retry'}, self.rb(5), self.rb(5))[0], 'latch')


if __name__ == '__main__':
    unittest.main()
