"""Owned integration candidate tests. Fixture roots under ./fixture-runs only. The official fetchers are PATCHED with
fixture bytes, so every positive here is plumbing on a fixture DB, NOT an official market-tool success."""
import json
import os
from pathlib import Path
import pickle
import shutil
import sys
import unittest
from unittest.mock import patch

STAGE = Path(__file__).resolve().parent
sys.path.insert(0, str(STAGE))
import test_scope_amendment as T                    # sets sys.path; fixture helpers (Base, CATALOG, X, Y, demand)
import scope_amendment_guard as sa
import scope_routing as sr
import owned_integration as oi
import recurring_trade_guard as rg

X, Y = T.X, T.Y


def reply(nonce, sku=X, obs=('handler_in:aaaa',), resale=3000, conditions=None, extra=None):
    d = {'sku': sku, 'obs': list(obs), 'resale_credits': resale}
    if conditions is not None:
        d['conditions'] = conditions
    if extra:
        d.update(extra)
    return f'review {nonce}\n' + json.dumps({oi.DECISION_KEY: d})


class Owned(T.Base):
    def setUp(self):
        super().setUp()
        con = self.amend.connect()
        try:
            oi.apply_owned_binding(con)
            con.commit()
        finally:
            con.close()
        self.ledger = oi.OwnedLedger(self.root, self.init_id, clock=self.clock)       # PRODUCTION provenance set
        self.catalog = [dict(r) for r in T.CATALOG]
        for p in (patch.object(sa, 'official_catalog_get', lambda timeout=30: self.catalog),
                  patch.object(sa, 'owned_demand_collect', lambda root: T.demand(self.clock())),
                  patch.object(sr, 'DEPENDENCIES', {})):
            p.start()
            self.addCleanup(p.stop)
        self.calls = []

    def base_call(self, tool, args):
        self.calls.append((tool, args))
        return {'ok': True, 'tool': tool}

    def session(self):
        s = oi.OwnedReview.begin(self.root, self.ledger, now=self.clock)
        self.addCleanup(s.close)
        return s

    def decided(self, **kw):
        s = self.session()
        s.snapshots()
        n = s.issue_nonce()
        return s, s.decision_stage(reply(n, **kw))

    def ready(self):
        p = patch.object(sr, 'checkout_readiness', lambda root, sku, row: [])
        p.start()
        self.addCleanup(p.stop)


class Provenance(Owned):
    def test_caller_official_flag_refused(self):
        cat, dem = self.snaps()
        d = dict(schema=sa.DECISION_SCHEMA, amendment_id=sa.AMENDMENT_ID, review_event='caller:1',
                 catalog_snapshot_id=cat['id'], catalog_snapshot_sha256=cat['sha256'], demand_snapshot_id=dem['id'],
                 demand_snapshot_sha256=dem['sha256'], obs=['handler_in:aaaa'], sku=X,
                 conditions={'grade': None, 'max_credits': None, 'min_life_s': None}, resale_credits=3000)
        for inv in (None, {'official': True}, True, 'official', object(), oi._Token()):
            self.refused(lambda: self.ledger.record_official_decision(d, inv), 'token')
        self.refused(lambda: sa.AmendmentLedger(self.root, self.init_id).record_official_decision(d, {'official': 1}),
                     'not integrated')                         # staged guard stays INERT

    def test_decision_without_owned_lease_or_nonce_refused(self):
        (self.root / oi.LEASE).write_text('{"at": 1}')         # caller-chosen / pre-existing lease
        self.assertRaises(FileExistsError, oi.OwnedReview.begin, self.root, self.ledger, self.clock)
        os.unlink(self.root / oi.LEASE)
        s = self.session()
        self.refused(lambda: s.decision_stage(reply('0' * 32)), 'out of order')     # no snapshots / nonce yet
        s.snapshots()
        n = s.issue_nonce()
        self.refused(lambda: s.decision_stage(reply('f' * 32)), 'nonce')            # caller nonce
        self.assertRaises(TypeError, oi.OwnedReview, self.root, self.ledger)
        s2 = oi.OwnedReview.__new__(oi.OwnedReview)
        self.assertFalse(hasattr(s2, 'stage'))
        os.unlink(self.root / oi.LEASE)                                              # lease lost mid-review
        self.refused(lambda: s.decision_stage(reply(n)), 'lease not held')

    def test_lease_swap_refused(self):
        s = self.session()
        s.snapshots()
        n = s.issue_nonce()
        (self.root / oi.LEASE).write_text('{"at": 2, "owned_session": "x"}')
        self.refused(lambda: s.decision_stage(reply(n)), 'lease not held')

    def test_owned_writer_records_official_and_replay_refused(self):
        s, dec = self.decided()
        self.assertEqual(dec['provenance'], sa.OFFICIAL_DECISION)
        d, _, _ = self.ledger.read_decision(dec['id'], dec['sha256'])
        self.assertEqual((d['sku'], d['review_event']), (X, 'owned-review:' + s.session_id))
        self.refused(lambda: s.decision_stage(reply(s.nonce)), 'out of order')          # same session replay
        con = self.ledger.connect()
        try:
            raw, sha = con.execute('select decision, sha256 from market_decisions where id=?', (dec['id'],)).fetchone()
            self.refused(lambda: con.execute(                                      # direct DB replay of the row
                'insert into market_decisions(provenance, decision, sha256, sku, decided_at, recorded) '
                'values (?, ?, ?, ?, ?, ?)', (sa.OFFICIAL_DECISION, raw, sha, X, 0, 0)), 'owned review binding')
            self.refused(lambda: con.execute(                                      # unbound official row
                'insert into market_decisions(provenance, decision, sha256, sku, decided_at, recorded) '
                'values (?, ?, ?, ?, ?, ?)', (sa.OFFICIAL_DECISION, b'{}', 'y' * 64, X, 0, 0)), 'owned review binding')
            self.refused(lambda: con.execute('delete from owned_invocations'), 'immutable')
        finally:
            con.close()

    def test_token_single_use_and_not_transferable(self):
        s = self.session()
        s.snapshots()
        n = s.issue_nonce()
        seen = []
        real = oi.OwnedLedger.record_official_decision

        def spy(led, d, tok):
            seen.append((d, tok))
            return real(led, d, tok)
        with patch.object(oi.OwnedLedger, 'record_official_decision', spy):
            s.decision_stage(reply(n))
        d, tok = seen[0]
        self.refused(lambda: self.ledger.record_official_decision(d, tok), 'already used')
        self.assertRaises(TypeError, pickle.dumps, tok)

    def test_snapshot_older_than_1800_refused(self):
        s = self.session()
        s.snapshots()
        n = s.issue_nonce()
        self.clock.t += rg.REVIEW_SECONDS + 1
        self.refused(lambda: s.decision_stage(reply(n)), 'stale')
        self.assertEqual(s.stage, 'failed')

    def test_customer_event_text_cannot_decide(self):
        s = self.session()
        s.snapshots()
        s.issue_nonce()
        self.refused(lambda: s.decision_stage(reply('customer-said')), 'nonce')
        self.refused(lambda: s.decision_stage(reply(s.nonce, extra={'official': True})), 'not accepted')


class Ordering(Owned):
    def test_execute_before_decision_never_calls_executor(self):
        s = self.session()
        s.snapshots()
        r = oi.dispatch(self.root, sa.NEW_TOOL, {'market_decision_id': 1, 'market_decision_sha256': 'x'},
                        self.base_call, self.fail)
        self.assertIn('before the official decision', r['error'])
        self.assertEqual(self.calls, [])

    def test_no_session_refused_and_old_tool_passthrough(self):
        r = oi.dispatch(self.root, sa.NEW_TOOL, {}, self.base_call, self.fail)
        self.assertEqual(r['error'], 'scope_precheck:no_owned_review')
        old = oi.dispatch(self.root, rg.TOOL, {'execute': True}, self.fail, lambda t, a: ('old', t, a))
        self.assertEqual(old, ('old', rg.TOOL, {'execute': True}))
        self.assertEqual(self.calls, [])

    def test_decision_then_execute_order_and_single_use(self):
        self.ready()
        s, dec = self.decided()
        args = dict(market_decision_id=dec['id'], market_decision_sha256=dec['sha256'])
        self.refused(lambda: s.execute(dict(args, market_decision_id=dec['id'] + 1), self.base_call), 'this review')
        r = oi.dispatch(self.root, sa.NEW_TOOL, args, self.base_call, self.fail)
        self.assertTrue(r['ok'])
        self.assertEqual(self.calls, [(sa.NEW_TOOL, dict(args, cycle_id=X + '.c1'))])
        r2 = oi.dispatch(self.root, sa.NEW_TOOL, args, self.base_call, self.fail)
        self.assertIn('after use', r2['error'])
        self.assertEqual(len(self.calls), 1)

    def test_checkout_unregistered_holds_before_executor(self):
        s, dec = self.decided()
        r = oi.dispatch(self.root, sa.NEW_TOOL, dict(market_decision_id=dec['id'],
                                                     market_decision_sha256=dec['sha256']), self.base_call, self.fail)
        self.assertIn('HOLD:', r['error'])
        self.assertEqual(self.calls, [])

    def test_fixture_decision_cannot_execute_via_session(self):
        self.ready()
        s, dec = self.decided()
        cat, dem = self.snaps()
        fx = self.decide(X, cat, dem)
        r = s.execute.__func__                                  # args naming a different (fixture) decision
        self.refused(lambda: r(s, dict(market_decision_id=fx['id'], market_decision_sha256=fx['sha256']),
                               self.base_call), 'this review')
        self.assertEqual(self.calls, [])


class Constraints(Owned):
    def test_unspecified_conditions_are_null_not_fabricated(self):
        s, dec = self.decided(conditions={'grade': 'A'})
        self.catalog[0]['grade'] = 'A'
        d, _, _ = self.ledger.read_decision(dec['id'], dec['sha256'])
        self.assertEqual(d['conditions'], {'grade': 'A', 'max_credits': None, 'min_life_s': None})

    def test_unverifiable_grade_life_kind_fail(self):
        self.ready()
        s, dec = self.decided(conditions={'grade': 'A'})          # catalog row has no grade
        r = oi.dispatch(self.root, sa.NEW_TOOL, dict(market_decision_id=dec['id'],
                                                     market_decision_sha256=dec['sha256']), self.base_call, self.fail)
        self.assertIn('grade_unverified', r['error'])
        self.assertEqual(self.calls, [])
        row = dict(T.CATALOG[0])
        self.assertEqual(oi.condition_verifiable_problem({}, dict(row, kind='mystery')), 'catalog_kind_unknown')
        self.assertEqual(oi.condition_verifiable_problem({'min_life_s': 10}, dict(row, kind='service')),
                         'life_unverified')
        self.assertEqual(oi.condition_verifiable_problem({'min_life_s': 7200}, dict(row, shelf_hours=1)),
                         'life_insufficient')
        self.assertEqual(oi.condition_verifiable_problem({'max_credits': 999}, row), 'max_credits_unverified')
        self.assertIsNone(oi.condition_verifiable_problem({'max_credits': 1000}, row))

    def test_parse_rejects_two_or_unknown_fields(self):
        two = reply('n') + '\n' + json.dumps({oi.DECISION_KEY: {'sku': Y, 'obs': ['a'], 'resale_credits': 1}})
        self.assertRaises(oi.Refused, oi.parse_decision, two)
        self.assertRaises(oi.Refused, oi.parse_decision, reply('n', conditions={'budget': 5}))
        self.assertRaises(oi.Refused, oi.parse_decision, 'no decision')


class StatusSignerSources(Owned):
    def test_status_uses_global_snapshot(self):
        self.buy_old(T.A, 1, 100)
        self.rpc.confirm_all() if hasattr(self.rpc, 'confirm_all') else None
        g = self.ledger.global_snapshot()
        st = oi.status_global({'remaining_wei': 'stale-rg', 'skus': {}}, self.ledger)
        self.assertEqual(st['remaining_wei'], str(g['remaining_wei']))
        self.assertEqual(st['lifetime_view'], 'global_both_routes')
        bad = oi.status_global({'remaining_wei': '1'}, object())
        self.assertIsNone(bad['remaining_wei'])

    def test_composed_signer_over_chain_not_factory(self):
        Old = T.rg.recurring_signer(T.gg.guarded_signer(T.kit.Signer), T.kit.Signer, {T.OLD_SHA}, self.init_id,
                                    self.unit_settled, clock=self.clock)
        cls = oi.composed_signer(Old, T.kit.Signer, {T.NEW_SHA}, self.init_id, self.mig['record_sha256'],
                                 self.unit_settled, clock=self.clock)
        self.assertTrue(issubclass(cls, Old) and cls.scope_amendment_guard)
        self.assertRaises(oi.Refused, oi.composed_signer, T.kit.Signer, T.kit.Signer, {T.NEW_SHA}, self.init_id,
                          self.mig['record_sha256'], self.unit_settled)

    def test_runtime_signer_candidate_without_pins_is_live_path(self):
        import recurring_trade_runtime as rt
        seen = []
        original = lambda g, o: (lambda keys, root: seen.append((g, o, root)) or 'live')   # explicit ORIGINAL factory
        S = oi.runtime_signer_candidate(T.kit.Signer, T.kit.Signer, lambda root: None, original_signer=original)
        self.assertEqual(S({}, self.root), 'live')
        self.assertEqual(seen, [(T.kit.Signer, T.kit.Signer, self.root)])

    def test_approved_source_pins(self):
        root = T.ROOT
        for rel in oi.SOURCE_PINS:
            self.assertEqual(oi._h(oi.approved_source(root, rel)), oi.SOURCE_PINS[rel])
        self.assertRaises(oi.Refused, oi.approved_source, root, 'shop_wallet.key')
        self.assertRaises(oi.Refused, oi.approved_source, root, next(iter(oi.SOURCE_PINS)),
                          {next(iter(oi.SOURCE_PINS)): '0' * 64})
        pk = oi.handoff_packet(root)
        self.assertEqual(pk['decision_contract']['two_stage'], 'decision_then_execute')

    def test_registration_staging_is_not_ready(self):
        s, dec = self.decided()
        out = self.root / 'staging'
        self.assertRaises(oi.Refused, oi.stage_registration, self.ledger, dec, {'sku': Y, 'credits': 5,
                                                                               'quote_id': 'q'}, out)
        reg = oi.stage_registration(self.ledger, dec, {'sku': X, 'credits': 900, 'quote_id': 'q1'}, out)
        self.assertFalse(reg['native_business_ready'])
        self.assertEqual(reg['decision_provenance'], sa.OFFICIAL_DECISION)
        self.assertTrue((out / f'registration_{X}.json').exists())
        self.assertFalse((self.root / 'demand_checkout_records').exists())


if __name__ == '__main__':
    unittest.main()
