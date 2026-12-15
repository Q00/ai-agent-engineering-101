"""Scope amendment 1 on the SAME recurring authority: real SDK forge_runner.Kit(testing=False) -> official kit.Signer.do
-> maroo.pay with a fake RPC and ephemeral wallets. Fixture roots live under ./fixture-runs inside this stage only.
Every positive here uses provenance 'fixture' snapshots: it is a SEAM FIXTURE, NOT an official market business success."""
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest
import uuid
from unittest.mock import patch

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
sys.path[:0] = [str(STAGE), str(ROOT), str(ROOT.parents[2] / 'scripts/round4'), str(STAGE.parent)]
import agent_kit as kit
import forge_runner
import maroo
import gas_budget_guard as gg
import recurring_trade_guard as rg
import test_recurring_trade_guard as base          # helpers only (FakeRpc, Clock, write_preintent, gas constants)
import scope_amendment_guard as sa

TO, PADDED, PRICE, GAS_WEI = base.TO, base.PADDED, base.PRICE, base.GAS_WEI
A = rg.ELIGIBLE_SKUS_ORDERED[0]
LOGIC_OLD = base.LOGIC
LOGIC_NEW = b'# approved scope_restock_100a fixture (NOT the official generated wrapper)\n'
OLD_SHA, NEW_SHA = hashlib.sha256(LOGIC_OLD).hexdigest(), hashlib.sha256(LOGIC_NEW).hexdigest()
FIXTURES = STAGE / 'fixture-runs'
RECORD = (STAGE / 'OWNER_SCOPE_AMENDMENT.json').read_bytes()
X, Y = 'Gx0000001', 'Gy0000002'                         # fixture catalog SKUs (not business choices)
CATALOG = [{'sku': X, 'name': 'fixture x', 'category': 'c', 'list_price': 1000, 'kind': 'goods', 'shelf_hours': None},
           {'sku': Y, 'name': 'fixture y', 'category': 'c', 'list_price': 1000, 'kind': 'goods', 'shelf_hours': None}]


def approval(init_id, record=RECORD, **over):
    a = dict(schema=sa.MIGRATION_APPROVAL_SCHEMA, accepted=True, execution_accepted=True,
             amendment_id=sa.AMENDMENT_ID, amendment_record_sha256=hashlib.sha256(record).hexdigest(),
             base_init_id=init_id, db_name=rg.DB_NAME, new_budget=False, reset=False)
    a.update(over)
    return json.dumps(a).encode()


def new_root():
    root = FIXTURES / uuid.uuid4().hex
    for tool, logic in ((rg.TOOL, LOGIC_OLD), (sa.NEW_TOOL, LOGIC_NEW)):
        (root / 'tools' / tool).mkdir(parents=True)
        (root / 'tools' / tool / 'logic.py').write_bytes(logic)
    return root


def demand(now, refs=('handler_in:aaaa',), age=60):
    return {'observations': [{'ref': r, 'src': 'ops_memory:a2a_handler', 'at': now - age, 'text': 'fixture'}
                             for r in refs], 'sources': {}, 'collected_at': now}


def write_amend(root, sku, seq, credits, now, cat, dem, obs=('handler_in:aaaa',), qid=None, prior=None,
                conditions=None, decision=None, **over):
    x = dict(schema=sa.PREINTENT_SCHEMA, amendment_id=sa.AMENDMENT_ID, mandate_id=rg.MANDATE_ID,
             cycle_id=f'{sku}.c{seq}', sku=sku, cycle_seq=seq, units=1, quote_id=qid or f'qa-{sku}-{seq}',
             credits=credits, wei=str(credits * rg.CREDIT_WEI), to=TO, data='0xab', quote_requested_at=int(now) - 5,
             quote_expires_at=int(now) + 100,
             prior_settlement=prior if prior is not None else (None if seq == 1 else f'order-{sku}-{seq - 1}'),
             catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'], demand_snapshot_id=dem['id'],
             demand_snapshot_sha256=dem['sha256'], demand_obs=list(obs),
             conditions=conditions or {'grade': None, 'max_credits': None, 'min_life_s': None},
             market_decision_id=decision and decision['id'], market_decision_sha256=decision and decision['sha256'])
    x.update(over)
    d = Path(root) / sa.PREINTENT_DIR
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"amend_intent_{x['cycle_id']}.json"
    p.write_text(json.dumps(x), encoding='utf-8')
    return p


class Base(unittest.TestCase):
    def setUp(self):
        self.root = new_root()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.clock = base.Clock()
        self.keys = {'shop': maroo.Wallet.generate(), 'buyer': maroo.Wallet.generate()}
        self.init_id = rg.RecurringLedger(self.root).initialize()          # fixture provisioning only
        self.amend = sa.AmendmentLedger(self.root, self.init_id, clock=self.clock, accepted_provenance={sa.FIXTURE})
        self.mig = self.amend.migrate(RECORD, approval(self.init_id))
        Old = rg.recurring_signer(gg.guarded_signer(kit.Signer), kit.Signer, {OLD_SHA}, self.init_id,
                                  self.unit_settled, clock=self.clock)
        self.Signer = sa.amendment_signer(Old, kit.Signer, {NEW_SHA}, self.init_id, self.mig['record_sha256'],
                                          self.unit_settled, clock=self.clock, accepted_provenance={sa.FIXTURE})
        self.signer = self.Signer(self.keys, self.root)
        self.addCleanup(self.signer.http.server_close)
        self.addCleanup(self.signer.http.shutdown)
        self.rpc = base.FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)

    def unit_settled(self, sku, prior_cycle_id, prior_settlement):
        return prior_settlement is not None and not prior_settlement.startswith('UNSETTLED')

    def kit_for(self, tool):
        return forge_runner.Kit({'signer': self.signer.url, 'cap': self.signer.grant(tool, base.PERM, 10)},
                                base.PERM, False)

    def snaps(self, catalog=CATALOG, dem=None):
        cat = self.amend.record_snapshot('catalog', fetch=lambda: catalog)
        d = self.amend.record_snapshot('demand', fetch=lambda: dem or demand(self.clock()))
        return cat, d

    def decide(self, sku, cat, dem, obs=('handler_in:aaaa',), conditions=None, resale=3000, **over):
        """FIXTURE market-AI decision record (provenance 'fixture'): stands in for the official consumer's output in
        seam tests only. Engineering never chooses the SKU; tests pass it explicitly."""
        d = dict(schema=sa.DECISION_SCHEMA, amendment_id=sa.AMENDMENT_ID, review_event='fixture-review:1',
                 catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'], demand_snapshot_id=dem['id'],
                 demand_snapshot_sha256=dem['sha256'], obs=list(obs), sku=sku,
                 conditions=conditions or {'grade': None, 'max_credits': None, 'min_life_s': None},
                 resale_credits=resale)
        d.update(over)
        return self.amend.record_fixture_decision(d)

    def buy_new(self, sku, seq, credits, wei=None, **kw):
        """Without snap=: fresh fixture snapshots + a fixture decision selecting exactly this purchase (if the
        decision itself cannot be recorded the preintent carries none and admission must refuse). With snap= and no
        decision=: NO decision is bound (the parent probe case)."""
        if 'snap' in kw:
            cat, dem = kw.pop('snap')
        else:
            cat, dem = self.snaps()
            if 'decision' not in kw:
                try:
                    kw['decision'] = self.decide(sku, cat, dem, kw.get('obs', ('handler_in:aaaa',)),
                                                 kw.get('conditions'))
                except sa.GuardRejected:
                    kw['decision'] = None
        write_amend(self.root, sku, seq, credits, self.clock(), cat, dem, **kw)
        return self.kit_for(sa.NEW_TOOL).pay(TO, credits * rg.CREDIT_WEI if wei is None else wei, '0xab',
                                             role='shop')

    def buy_old(self, sku, seq, credits, **kw):
        base.write_preintent(self.root, sku, seq, credits, self.clock(), **kw)
        return self.kit_for(rg.TOOL).pay(TO, credits * rg.CREDIT_WEI, '0xab', role='shop')

    def next_review(self):
        self.clock.t += rg.REVIEW_SECONDS

    def g(self):
        return self.amend.global_snapshot()

    def refused(self, fn, text):
        with self.assertRaises(Exception) as e:
            fn()
        self.assertIn(text, str(e.exception))


class SeamPositivesNotOfficial(Base):
    """LABEL: fixture-provenance seam proofs, NOT actual official market business success."""

    def test_fixture_new_route_signs_confirms_global_count(self):
        self.buy_new(X, 1, 9000)
        s = self.g()
        self.assertEqual([(i['route'], i['sku'], i['outcome']) for i in s['intents']], [('amendment', X, 'confirmed')])
        self.assertEqual(s['spent_wei'], 9000 * rg.CREDIT_WEI + GAS_WEI)
        self.assertEqual(rg.RecurringLedger(self.root).snapshot()['intents'], [])   # original table untouched

    def test_old_route_keeps_working_with_original_guard_after_migration(self):
        self.buy_old(A, 1, 5000)
        self.next_review()
        self.buy_new(X, 1, 5000)
        self.next_review()
        self.buy_old(A, 2, 5000)
        self.assertEqual([i['route'] for i in self.g()['intents']], ['original', 'original', 'amendment'])
        self.assertEqual(self.g()['spent_wei'], 3 * (5000 * rg.CREDIT_WEI + GAS_WEI))

    def test_null_conditions_preserved_not_fabricated(self):
        self.buy_new(X, 1, 100)
        row = json.loads((self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').read_text())
        self.assertEqual(row['conditions'], {'grade': None, 'max_credits': None, 'min_life_s': None})

    def test_same_sku_rebuy_needs_settlement(self):
        self.buy_new(X, 1, 100)
        self.next_review()
        self.refused(lambda: self.buy_new(X, 2, 100, prior='UNSETTLED-1'), 'not proven settled')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c2.json').unlink()
        self.buy_new(X, 2, 100)
        self.assertEqual(len(self.g()['intents']), 2)


class Amendment(Base):
    def test_revoked_amendment_closes_new_route_only(self):
        self.amend.revoke('parent revoked')
        self.refused(lambda: self.buy_new(X, 1, 100), 'revoked')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.buy_old(A, 1, 100)
        self.assertEqual([i['route'] for i in self.g()['intents']], ['original'])
        con = self.amend.connect()
        try:   # DB-level too (bypassing Python admission)
            self.refused(lambda: con.execute('delete from amend_revocations'), 'immutable')
        finally:
            con.close()

    def test_empty_or_unaccepted_amendment_migration_refused(self):
        root = new_root()
        self.addCleanup(shutil.rmtree, root, True)
        init = rg.RecurringLedger(root).initialize()
        led = sa.AmendmentLedger(root, init)
        rec = json.loads(RECORD)
        for bad, text in ((dict(rec, scope=''), 'amendment_empty'), (dict(rec, scope='   '), 'amendment_empty'),
                          (dict(rec, new_budget=True), 'amendment_terms'), ({}, 'amendment_schema'),
                          (dict(rec, lifetime_cap_tokrw=200), 'amendment_terms')):
            b = json.dumps(bad).encode()
            self.refused(lambda: led.migrate(b, approval(init, b)), text)
        self.refused(lambda: led.migrate(RECORD, approval(init, execution_accepted=False)), 'approval_not_accepted')
        self.refused(lambda: led.migrate(RECORD, approval(init, accepted=False)), 'approval_not_accepted')
        self.refused(lambda: led.migrate(RECORD, approval('0' * 32)), 'approval_binding')
        self.refused(lambda: led.migrate(RECORD, approval(init, new_budget=True)), 'approval_binding')
        self.refused(lambda: sa.AmendmentLedger(root, init).connect(), 'not migrated')   # nothing written
        con = rg.RecurringLedger(root).connect()
        try:
            self.assertNotIn('scope_amendment', sa._tables(con))
        finally:
            con.close()

    def test_inert_template_cannot_migrate(self):
        root = new_root()
        self.addCleanup(shutil.rmtree, root, True)
        init = rg.RecurringLedger(root).initialize()
        t = json.loads((STAGE / 'APPROVAL_TEMPLATE.json').read_text(encoding='utf-8'))
        self.assertEqual((t['accepted'], t['execution_accepted']), (False, False))
        t['base_init_id'] = init
        self.refused(lambda: sa.AmendmentLedger(root, init).migrate(RECORD, json.dumps(t).encode()),
                     'approval_not_accepted')

    def test_remigrate_and_missing_corrupt_db_refused(self):
        self.refused(lambda: self.amend.migrate(RECORD, approval(self.init_id)), 'never re-migrate')
        root = new_root()
        self.addCleanup(shutil.rmtree, root, True)
        with self.assertRaises(gg.GuardUnavailable):            # unprovisioned: never creates an authority
            sa.AmendmentLedger(root, '1' * 32).migrate(RECORD, approval('1' * 32))
        self.assertFalse((root / '.kit' / rg.DB_NAME).exists())
        init = rg.RecurringLedger(root).initialize()
        (root / '.kit' / rg.DB_NAME).write_bytes(b'corrupt' * 100)
        with self.assertRaises(gg.GuardRejected):
            sa.AmendmentLedger(root, init).migrate(RECORD, approval(init))
        with self.assertRaises(gg.GuardRejected):                # foreign base init id
            sa.AmendmentLedger(self.root, '2' * 32).connect()

    def test_caller_arbitrary_sku_and_original_sku_refused(self):
        self.refused(lambda: self.buy_new('Gzzzzzzz9', 1, 100), 'not exactly one SKU of the official catalog')
        (self.root / sa.PREINTENT_DIR / 'amend_intent_Gzzzzzzz9.c1.json').unlink()
        self.refused(lambda: self.buy_new(A, 1, 100), 'original route')
        self.assertEqual(self.g()['intents'], [])

    def test_fake_catalog_provenance_refused_by_production_reader(self):
        cat, dem = self.snaps()
        write_amend(self.root, X, 1, 100, self.clock(), cat, dem)
        prod = sa.AmendmentLedger(self.root, self.init_id, clock=self.clock)          # production provenance
        w = maroo.Wallet.generate()
        tx = dict(chainId=gg.CHAIN_ID, nonce=1, to=TO, value=100 * rg.CREDIT_WEI, data=b'\xab', gas=PADDED,
                  gasPrice=PRICE)
        self.refused(lambda: prod.sign(w.account, tx, (TO, 100 * rg.CREDIT_WEI, b'\xab'), NEW_SHA, None, []),
                     'is not official evidence')
        # a caller dict handed to the writer is always recorded as fixture, never official
        self.assertEqual(self.amend.record_snapshot('catalog', fetch=lambda: CATALOG)['provenance'], sa.FIXTURE)
        # unknown snapshot id / wrong kind
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(dict(cat, id=999), dem)), 'not recorded')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(dem, dem)), 'not recorded')
        self.assertEqual(self.g()['intents'], [])

    def test_snapshot_tamper_and_stale_refused(self):
        cat, dem = self.snaps()
        con = self.amend.connect()
        try:
            self.refused(lambda: con.execute("update snapshots set raw = x'00' where id = ?", (cat['id'],)),
                         'immutable')
            self.refused(lambda: con.execute('delete from snapshots'), 'immutable')
        finally:
            con.close()
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(dict(cat, sha256='0' * 64), dem)), 'tampered')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.clock.t += sa.SNAPSHOT_MAX_AGE + 1
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat, dem)), 'stale')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, obs=('handler_in:other',)), 'not in the owned demand snapshot')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        old = self.snaps(dem=demand(self.clock(), age=sa.DEMAND_MAX_AGE + 5))
        self.refused(lambda: self.buy_new(X, 1, 100, snap=old), 'not current')
        self.assertEqual(self.g()['intents'], [])

    def test_admitted_amend_preintent_tamper_holds(self):
        self.buy_new(X, 1, 100)
        p = self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json'
        p.write_text(p.read_text().replace('"credits": 100', '"credits": 100 '))
        self.next_review()
        self.refused(lambda: self.buy_new(Y, 1, 100), 'changed after admission')

    def test_malformed_conditions_and_preintent_refused(self):
        self.refused(lambda: self.buy_new(X, 1, 100, conditions={'grade': '', 'max_credits': None,
                                                                 'min_life_s': None}), 'conditions_malformed')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, conditions={'grade': None}), 'conditions_schema')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, units=2), 'exactly one unit')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, wei=101 * rg.CREDIT_WEI), 'does not match')


class GlobalInvariants(Base):
    def test_old_unresolved_holds_new_and_new_unresolved_holds_old(self):
        self.rpc.send_error = RuntimeError('broadcast lost')
        with self.assertRaises(Exception):
            self.buy_old(A, 1, 100)                     # signed, no confirmed outcome => UNKNOWN
        self.rpc.send_error = None
        self.next_review()
        self.refused(lambda: self.buy_new(X, 1, 100), 'UNKNOWN')
        # reverse direction on a fresh root
        self.tearDown_and_fresh()
        self.rpc.send_error = RuntimeError('broadcast lost')
        with self.assertRaises(Exception):
            self.buy_new(X, 1, 100)
        self.rpc.send_error = None
        self.next_review()
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')   # trigger aborts original guard insert
        self.assertEqual([(i['route'], i['outcome']) for i in self.g()['intents']], [('amendment', 'UNKNOWN')])

    def tearDown_and_fresh(self):
        self.doCleanups()
        self.setUp()

    def test_review_slot_shared_across_routes(self):
        self.buy_old(A, 1, 100)
        self.refused(lambda: self.buy_new(X, 1, 100), 'review window')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.next_review()
        self.buy_new(X, 1, 100)
        self.refused(lambda: self.buy_old(A, 2, 100), 'nothing signed')

    def test_all_in_global_cap_negative_both_directions(self):
        big = 70_000                                               # 70 tOKRW + gas
        self.buy_old(A, 1, big)
        self.next_review()
        rem = self.g()['remaining_wei']
        over = (rem - GAS_WEI) // rg.CREDIT_WEI + 1
        self.refused(lambda: self.buy_new(X, 1, over), 'exceeds global remaining')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json').unlink()
        self.buy_new(X, 1, 20_000)
        self.next_review()
        # the ORIGINAL guard alone sees 70k spent and would admit 25k; the DB trigger refuses (global > 100)
        self.refused(lambda: self.buy_old(A, 2, 25_000), 'nothing signed')
        s = self.g()
        self.assertLessEqual(s['spent_wei'], rg.CAP_WEI)
        self.assertEqual(len(s['intents']), 2)

    def test_exact_boundary_and_sql_trigger_cap_without_python(self):
        most = (rg.CAP_WEI - GAS_WEI) // rg.CREDIT_WEI
        self.buy_new(X, 1, most)
        rem = self.g()['remaining_wei']
        self.assertTrue(0 <= rem < rg.CREDIT_WEI)
        con = self.amend.connect()
        cols = ','.join(rg.COLUMNS)

        def raw(total):
            vals = (2, 'raw.c1', 'raw', 1, 'q-raw', 99999999, None, 'f' * 64, '1', '0x' + '11' * 20, gg.CHAIN_ID,
                    '1', TO, '1', '1', 'legacy', '1', '0', '0x', str(total), '{}', 'e' * 64, OLD_SHA, 'presign',
                    None, self.clock() + rg.REVIEW_SECONDS, None)   # valid created (spacing trigger)
            con.execute(f'insert into intents ({cols}) values ({",".join("?" * len(vals))})', vals)
        try:   # bypasses every Python check: SQLite alone holds the global all-in line, to the exact wei
            self.refused(lambda: raw(rem + 1), 'lifetime 100 tOKRW')
            con.execute('begin')
            raw(rem)                                   # exactly the remaining wei is admissible
            con.execute('rollback')
        finally:
            con.close()

    def test_sql_decimal_arithmetic_matches_python(self):
        con = sqlite3.connect(':memory:')
        for v in ('1', '999999999999', '1000000000000', '17088820000000000000', '82911180000000000000',
                  '100000000000000000000', '100000000000000000001'):
            h, lo = con.execute(f"select {sa._hi('?')}, {sa._lo('?')}".replace('?', f"'{v}'")).fetchone()
            self.assertEqual(h * 10**12 + lo, int(v))

    def test_two_os_processes_old_and_new_route_cannot_exceed_100(self):
        credits = 60_000                                         # each alone fits, both together cannot (120 > 100)
        t_old, t_new = self.clock(), self.clock() + rg.REVIEW_SECONDS   # different review slots: the cap decides
        base.write_preintent(self.root, A, 1, credits, t_old)
        self.clock.t = t_new
        cat, dem = self.snaps()
        write_amend(self.root, X, 1, credits, t_new, cat, dem, decision=self.decide(X, cat, dem))
        procs = [subprocess.Popen([sys.executable, __file__, 'child', route, str(self.root), self.init_id,
                                   str(credits), str(n), str(t)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True) for route, n, t in (('old', 7, t_old), ('new', 8, t_new))]
        outs = [p.communicate(timeout=120) for p in procs]
        results = [o[0].strip().splitlines()[-1] if o[0].strip() else 'NONE ' + o[1][-300:] for o in outs]
        self.assertEqual(sum(r.startswith('OK') for r in results), 1, results)
        self.assertEqual(sum(r.startswith('REFUSED') for r in results), 1, results)
        s = self.g()
        self.assertEqual(len(s['intents']), 1)
        self.assertLessEqual(s['spent_wei'], rg.CAP_WEI)
        print('\n[two-process]', results, file=sys.stderr)


B = rg.ELIGIBLE_SKUS_ORDERED[1]


class CorrectionElapsedSpacing(Base):
    """Brief item 1: >= 1800 s ELAPSED between admissions over both routes (a new UTC slot alone is not enough)."""

    def slot_end(self):
        self.clock.t = (int(self.clock.t) // rg.REVIEW_SECONDS + 1) * rg.REVIEW_SECONDS - 1
        return self.clock.t

    def test_old_then_new_across_slot_boundary_2s_refused_exact_1800_ok(self):
        first = self.slot_end()
        self.buy_old(A, 1, 100)
        self.clock.t = first + 2
        self.refused(lambda: self.buy_new(X, 1, 100), 'review spacing')
        self.clock.t = first + rg.REVIEW_SECONDS - 1
        self.refused(lambda: self.buy_new(X, 1, 100), 'review spacing')
        self.clock.t = first + rg.REVIEW_SECONDS                     # exact 1800 s: admitted
        self.buy_new(X, 1, 100)
        self.assertEqual([i['route'] for i in self.g()['intents']], ['original', 'amendment'])

    def test_new_then_old_across_slot_boundary_2s_refused_exact_1800_ok(self):
        first = self.slot_end()
        self.buy_new(X, 1, 100)
        self.clock.t = first + 2      # the unmodified original guard passes its slot check; the SQLite trigger refuses
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')
        self.clock.t = first + rg.REVIEW_SECONDS - 1
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')
        self.assertEqual(len(self.g()['intents']), 1)
        self.clock.t = first + rg.REVIEW_SECONDS
        self.buy_old(A, 1, 100)
        self.assertEqual([i['route'] for i in sorted(self.g()['intents'], key=lambda i: i['created'])],
                         ['amendment', 'original'])

    def test_two_old_originals_obey_elapsed_bound_after_migration(self):
        first = self.slot_end()
        self.buy_old(A, 1, 100)
        self.clock.t = first + 2
        self.refused(lambda: self.buy_old(B, 1, 100), 'nothing signed')
        self.assertEqual(len(self.g()['intents']), 1)
        self.clock.t = first + rg.REVIEW_SECONDS
        self.buy_old(B, 1, 100)
        self.assertEqual(len(self.g()['intents']), 2)

    def test_clock_regression_refused_both_routes(self):
        self.buy_new(X, 1, 100)
        self.clock.t -= rg.REVIEW_SECONDS + 5          # an EARLIER slot: slot uniqueness alone would admit it
        self.refused(lambda: self.buy_new(Y, 1, 100), 'clock regression')
        self.refused(lambda: self.buy_old(A, 1, 100), 'nothing signed')
        self.assertEqual(len(self.g()['intents']), 1)

    def raw_insert(self, table, created):
        con = self.amend.connect()
        con.row_factory = sqlite3.Row
        try:
            r = dict(con.execute(f'select * from {table} order by id desc limit 1').fetchone())
            r.update(id=r['id'] + 100, cycle_id=r['cycle_id'] + 'z', quote_id=r['quote_id'] + 'z', cycle_seq=r['cycle_seq'] + 100,
                     review_slot=r['review_slot'] + 100, preintent_sha256='f' * 64, nonce=str(int(r['nonce']) + 100),
                     signed_hash=None, status='presign', signed_at=None, created=created, total_wei='1')
            if 'market_decision_id' in r:
                r['market_decision_id'] += 100
            con.execute('begin immediate')
            try:
                con.execute(f"insert into {table} ({','.join(r)}) values ({','.join('?' * len(r))})", list(r.values()))
            finally:
                con.execute('rollback')
        finally:
            con.close()

    def test_sql_trigger_spacing_without_python_both_tables(self):
        self.buy_old(A, 1, 100)
        for table in ('intents', 'amend_intents'):
            if table == 'amend_intents':                  # needs a template row: admit one properly first
                self.next_review()
                self.buy_new(X, 1, 100)
            last = self.g()['last_created']
            for created in (last + 1, last + rg.REVIEW_SECONDS - 1, last - 1):
                with self.assertRaises(sqlite3.IntegrityError) as e:
                    self.raw_insert(table, created)
                self.assertIn('review spacing', str(e.exception))
            self.raw_insert(table, last + rg.REVIEW_SECONDS)          # exact 1800: trigger admits (rolled back)


class CorrectionMarketDecisionBinding(Base):
    """Brief item 3: a valid catalog SKU + any current observation is NOT a grant; only the bound decision."""

    def test_missing_decision_refused_parent_probe_case(self):
        cat, dem = self.snaps()
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat, dem)), 'market decision binding missing')
        self.assertEqual(self.g()['intents'], [])

    def test_valid_catalog_sku_not_selected_by_decision_refused(self):
        cat, dem = self.snaps()
        dec = self.decide(X, cat, dem)
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat, dem), decision=dec), "['sku']")
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{Y}.c1.json').unlink()
        self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec)             # the selected SKU: seam positive
        self.assertEqual([i['sku'] for i in self.g()['intents']], [X])

    def test_changed_conditions_obs_price_snapshot_refused(self):
        cat, dem = self.snaps(dem=demand(self.clock(), refs=('handler_in:aaaa', 'handler_in:bbbb')))
        dec = self.decide(X, cat, dem)
        f = self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c1.json'
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec,
                                          conditions={'grade': 'A', 'max_credits': None, 'min_life_s': None}),
                     "['conditions']")
        f.unlink()
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec, obs=('handler_in:bbbb',)),
                     "['obs']")
        f.unlink()
        repriced = [dict(CATALOG[0], list_price=2000), CATALOG[1]]
        cat2 = self.amend.record_snapshot('catalog', fetch=lambda: repriced)
        self.refused(lambda: self.buy_new(X, 1, 100, snap=(cat2, dem), decision=dec), 'catalog_snapshot')
        f.unlink()
        self.assertEqual(self.g()['intents'], [])

    def test_decision_reuse_tamper_and_unknown_refused(self):
        cat, dem = self.snaps()
        dec = self.decide(X, cat, dem)
        self.buy_new(X, 1, 100, snap=(cat, dem), decision=dec)
        self.next_review()
        cat2, dem2 = self.snaps()
        f = self.root / sa.PREINTENT_DIR / f'amend_intent_{X}.c2.json'
        self.refused(lambda: self.buy_new(X, 2, 100, snap=(cat, dem), decision=dec), 'already used')
        f.unlink()
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat2, dem2), decision=dict(dec, id=999)), 'not recorded')
        (self.root / sa.PREINTENT_DIR / f'amend_intent_{Y}.c1.json').unlink()
        self.refused(lambda: self.buy_new(Y, 1, 100, snap=(cat2, dem2), decision=dict(dec, sha256='0' * 64)),
                     'tampered')
        con = self.amend.connect()
        try:
            self.refused(lambda: con.execute("update market_decisions set sku = 'Gz0000003'"), 'immutable')
            self.refused(lambda: con.execute('delete from market_decisions'), 'immutable')
        finally:
            con.close()
        self.assertEqual(len(self.g()['intents']), 1)

    def test_fake_or_caller_official_decision_provenance_refused(self):
        cat, dem = self.snaps()
        d = dict(schema=sa.DECISION_SCHEMA, amendment_id=sa.AMENDMENT_ID, review_event='caller:1',
                 catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'], demand_snapshot_id=dem['id'],
                 demand_snapshot_sha256=dem['sha256'], obs=['handler_in:aaaa'], sku=X,
                 conditions={'grade': None, 'max_credits': None, 'min_life_s': None}, resale_credits=3000)
        for inv in (None, {'official': True}, True, 'official'):    # caller flags never authorize
            self.refused(lambda: self.amend.record_official_decision(d, inv), 'not integrated')
        con = self.amend.connect()
        try:                                                   # a direct DB writer cannot plant 'official' either
            self.refused(lambda: con.execute(
                'insert into market_decisions(provenance, decision, sha256, sku, decided_at, recorded) '
                'values (?, ?, ?, ?, ?, ?)', (sa.OFFICIAL_DECISION, sa.canon(d), 'x', X, 0, 0)), 'PENDING')
            self.assertEqual(con.execute('select count(*) from market_decisions').fetchone()[0], 0)
        finally:
            con.close()
        dec = self.amend.record_fixture_decision(d)
        self.assertEqual(dec['provenance'], sa.FIXTURE)
        prod = sa.AmendmentLedger(self.root, self.init_id, clock=self.clock)      # production provenance set
        self.refused(lambda: prod.read_decision(dec['id'], dec['sha256']), 'not an official market-AI decision')
        self.assertNotIn(sa.FIXTURE, sa.PRODUCTION_PROVENANCE)
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, obs=['handler_in:nope'])),
                     'not in the owned demand snapshot')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, sku='Gnotincat')), 'exactly one SKU')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, sku=A)), 'sku_not_amendment_route')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, resale_credits=0)), 'resale_required')
        self.refused(lambda: self.amend.record_fixture_decision(dict(d, keyword='x')), 'schema')


class CorrectionPrecheck(Base):
    """scope_routing.precheck reads the decision from the ledger; caller demand_match is compared, never trusted."""

    def setUp(self):
        super().setUp()
        import scope_routing as sr
        self.sr = sr
        p = patch.object(sr, 'DEPENDENCIES', {})              # fixture root has no production files
        p.start()
        self.addCleanup(p.stop)

    def pre(self, args):
        return self.sr.precheck(self.root, self.amend, args, self.clock())

    def test_precheck_binding_spacing_and_regression(self):
        cat, dem = self.snaps()
        dec = self.decide(X, cat, dem)
        args = dict(market_decision_id=dec['id'], market_decision_sha256=dec['sha256'])
        caller_dm = dict(obs=['handler_in:aaaa'], sku=Y, grade=None, max_credits=None, min_life_s=None,
                         resale_credits=3000)
        self.refused(lambda: self.pre(args), 'HOLD:generic_checkout_unregistered')   # decision verified, then HOLD
        self.refused(lambda: self.pre({}), 'market decision binding missing')
        self.refused(lambda: self.pre({'demand_match': caller_dm}), 'market decision binding missing')
        self.refused(lambda: self.pre(dict(args, demand_match=caller_dm)), 'demand_match_not_the_market_decision')
        self.buy_old(A, 1, 100)
        t = self.clock.t
        self.clock.t = t + 2
        self.refused(lambda: self.pre(args), 'review_spacing_under_1800s')
        self.clock.t = t - 5
        self.refused(lambda: self.pre(args), 'clock_regression')


class MigrationOnRealLedgerCopy(unittest.TestCase):
    """Copies the private production ledger READ-ONLY (sqlite backup from a mode=ro connection) into a fixture root,
    migrates the COPY, and proves same init/authority/spent/remaining. Production is never opened for writing."""

    def test_copy_migrate_preserves_authority_spent_remaining(self):
        prod_db, prod_marker = ROOT / '.kit' / rg.DB_NAME, ROOT / '.kit' / (rg.DB_NAME + '.init.json')
        if not prod_db.exists():
            self.skipTest('no production ledger')
        before = hashlib.sha256(prod_db.read_bytes()).hexdigest()
        root = FIXTURES / ('realcopy-' + uuid.uuid4().hex)
        (root / '.kit').mkdir(parents=True)
        self.addCleanup(shutil.rmtree, root, True)
        src = sqlite3.connect(prod_db.as_uri() + '?mode=ro', uri=True)
        dst = sqlite3.connect(root / '.kit' / rg.DB_NAME)
        src.backup(dst)
        src.close()
        dst.close()
        shutil.copyfile(prod_marker, root / '.kit' / (rg.DB_NAME + '.init.json'))
        baseline = json.loads((STAGE / 'SOURCE_BASELINE.json').read_text(encoding='utf-8'))
        init = rg.RecurringLedger(root).init_id()
        self.assertEqual(init, baseline['authority'][0]['init_id'])
        old_view = rg.RecurringLedger(root, expect_init_id=init).snapshot()
        res = sa.AmendmentLedger(root, init).migrate(RECORD, approval(init))
        self.assertEqual(res['pre'], res['post'])
        self.assertEqual(res['pre']['sha256'], baseline['snapshot_canonical_sha256'])
        self.assertEqual((res['post']['spent_wei'], res['post']['remaining_wei']),
                         (baseline['committed_all_in_wei'], baseline['remaining_wei']))
        self.assertEqual(rg.RecurringLedger(root, expect_init_id=init).snapshot(), old_view)   # original reader
        g = sa.AmendmentLedger(root, init).global_snapshot()
        self.assertEqual(str(g['remaining_wei']), baseline['remaining_wei'])
        self.assertEqual(hashlib.sha256(prod_db.read_bytes()).hexdigest(), before)          # prod bytes unchanged
        out = STAGE / 'MIGRATION_COPY_PROOF.json'
        out.write_text(json.dumps(dict(pre=res['pre'], post=res['post'], record_sha256=res['record_sha256'],
                                       prod_db_sha256_before_after=before, baseline=baseline['snapshot_canonical_sha256'],
                                       note='migration applied to a read-only COPY in fixture-runs, deleted after test'),
                                  indent=2, default=str) + '\n', encoding='utf-8')


def child(route, root, init_id, credits, nonce, now):
    w = maroo.Wallet.generate()
    tx = dict(chainId=gg.CHAIN_ID, nonce=nonce, to=TO, value=credits * rg.CREDIT_WEI, data=b'\xab', gas=PADDED,
              gasPrice=PRICE)
    expect = (TO, credits * rg.CREDIT_WEI, b'\xab')
    try:
        if route == 'old':
            rg.RecurringLedger(root, lock_timeout=30, clock=lambda: now).sign(w.account, tx, expect, OLD_SHA, None,
                                                                              [])
        else:
            sa.AmendmentLedger(root, init_id, clock=lambda: now, accepted_provenance={sa.FIXTURE},
                               lock_timeout=30).sign(w.account, tx, expect, NEW_SHA, None, [])
        print('OK', route)
    except (gg.GuardRejected, gg.GuardUnavailable) as e:
        print('REFUSED', route, e)


if __name__ == '__main__' and len(sys.argv) == 8 and sys.argv[1] == 'child':
    child(sys.argv[2], sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]), float(sys.argv[7]))
elif __name__ == '__main__':
    unittest.main()
