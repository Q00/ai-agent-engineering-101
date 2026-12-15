from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from strategy.observations import project, adapt_saved, supply_horizon, clock_window, supply_timing
from strategy.runtime import evidence_diagnostics, read_evidence, inventory_analysis, policy, role_context, purchase_policy_problem
from test_launch import startup


class ObservationAdapterTests(unittest.TestCase):
    def setUp(self):
        self.raw = {'inventory': {'round': 4, 'balance': 5000000, 'start': 5000000,
            'storage_due_with_next_lot': 17, 'storage_per_day': .12,
            'goods_lose_a_grade_every_hours': 48.0, 'next_dislike_fee': 300},
            'chain': {'credit_wei': 10**15, 'market_fee_bps': 100, 'network_fee_credits': 420},
            'restock': {'round': 4, 'opens_at': 1000, 'closes_at': 1180}}

    def test_exact_scalar_conversion_and_fee_split_without_inventing_local_obligations(self):
        result = project(self.raw)
        self.assertEqual(result['launch.capital_credits'], 5000000)
        self.assertEqual(result['storage_due_credits'], 17)
        self.assertEqual(result['rules.storage_per_day_bps'], 1200)
        self.assertEqual(result['rules.goods_hold_seconds'], 172800)
        self.assertEqual(result['fees.seller_fixed'], 210)
        for missing in ('money.balance_wei', 'money.gas_reserve_wei', 'money.pending_outgoing_wei',
                        'launch.acquired_units', 'launch.spent_credits', 'forum_due_credits'):
            self.assertNotIn(missing, result)

    def test_null_boolean_fractional_and_nested_aliases_are_never_zeroed_or_searched(self):
        for value in (None, True, {}, -.12, .12001, '0.12'):
            raw = deepcopy(self.raw)
            raw['inventory']['storage_per_day'] = value
            raw['inventory']['nested'] = {'storage_per_day': .12}
            self.assertNotIn('rules.storage_per_day_bps', project(raw))
        self.raw['inventory']['round'] = 3
        self.assertEqual(project(self.raw), {})

    def test_shared_adapter_uses_same_snapshot_and_preserves_unknowns_and_original_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / 'state/shop'; state.mkdir(parents=True)
            evidence = startup(1010)
            evidence['rules'] = {'storage_per_day_bps': None, 'goods_hold_seconds': None}
            evidence['launch']['capital_credits'] = None
            evidence['storage_due_credits'] = None
            evidence['next_supply_at'] = None
            evidence['money']['pending_outgoing_wei'] = None
            evidence['fees'] = {'seller_bps': 100, 'seller_fixed': 420}
            (state / 'evidence.json').write_text(json.dumps(evidence))
            path = state / 'evidence_raw.json'
            path.write_text(json.dumps({'observed_at': 1010, 'raw': self.raw}))
            before = {p.name: p.read_bytes() for p in state.iterdir()}
            result = read_evidence(root, 'shop', 1020)
            self.assertEqual(result['rules']['goods_hold_seconds'], 172800)
            self.assertEqual(result['fees']['seller_fixed'], 210)
            self.assertIsNone(result['money']['pending_outgoing_wei'])
            issues = evidence_diagnostics(root, 'shop', 1020)
            self.assertEqual(len(issues), 1, issues)
            self.assertIn('pending_outgoing_wei', issues[0])
            self.assertEqual(before, {p.name: p.read_bytes() for p in state.iterdir()})
            # A newer raw read cannot refresh an older service reconciliation.
            path.write_text(json.dumps({'observed_at': 1011, 'raw': self.raw}))
            self.assertEqual(adapt_saved(root, evidence), evidence)

    def test_window_is_usable_during_opening_and_requires_refresh_after_close(self):
        data = {'next_supply_at': 1000, 'supply_window': {'opens_at': 1000, 'closes_at': 1180}}
        self.assertEqual(supply_horizon(data, 900), 1000)
        self.assertEqual(supply_horizon(data, 1000), 1000)
        self.assertEqual(supply_horizon(data, 1179), 1179)
        self.assertLess(supply_horizon(data, 1180), 1180)

    def test_ahead_and_behind_host_clocks_use_market_window_and_elapsed_time(self):
        for offset in (742, -742, 0, 86400):
            at = 2000 + offset
            clock, window = clock_window({'round': 4, 'now': 2000, 'open': True,
                'opens_at': 1990, 'closes_at': 2170}, at)
            data = {'market_clock': clock, 'supply_window': window, 'next_supply_at': window['opens_at']}
            self.assertTrue(supply_timing(data, at)['open'])
            self.assertEqual(supply_horizon(data, at), at)
            self.assertEqual(supply_timing(data, at+100)['seconds_until_close'], 70)
            self.assertFalse(supply_timing(data, at+170)['open'])
            self.assertFalse(supply_timing(data, at-1)['open'])

    def test_future_open_and_fresh_offset_replace_previous_clock_sample(self):
        clock, window = clock_window({'round': 4, 'now': 2000, 'open': False,
            'opens_at': 2100, 'closes_at': 2280}, 2742)
        data = {'market_clock': clock, 'supply_window': window}
        self.assertEqual(supply_timing(data, 2742)['seconds_until_open'], 100)
        self.assertFalse(supply_timing(data, 2742)['open'])
        self.assertTrue(supply_timing(data, 2842)['open'])
        self.assertIn('window is not open', purchase_policy_problem({}, {'supply_timing': supply_timing(data, 2742)}))
        second, _ = clock_window({'round': 4, 'now': 2200, 'open': True,
            'opens_at': 2100, 'closes_at': 2280}, 2930, received_at=2932)
        self.assertEqual(second['local_minus_market_seconds'], 732)
        self.assertEqual(second['anchor'], 'response_received_at')

    def test_invalid_clock_sample_cannot_clear_error_or_open_window(self):
        good = {'round': 4, 'now': 2000, 'open': True, 'opens_at': 1990, 'closes_at': 2170}
        for key, value in [('now', None), ('now', True), ('now', float('nan')),
                           ('round', 3), ('open', False), ('closes_at', 1990)]:
            with self.assertRaises(ValueError): clock_window(dict(good, **{key:value}), 2742)

    def test_snapshot_clock_error_resolved_without_rewriting_or_clearing_other_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); state=root/'state/shop'; state.mkdir(parents=True)
            evidence=startup(2742)
            evidence['errors']=['restock:invalid_or_stale_window', 'inventory:HTTP503']
            raw=deepcopy(self.raw)
            raw['restock']={'round':4, 'now':2000, 'open':True, 'opens_at':1990, 'closes_at':2170}
            path=state/'evidence_raw.json'; path.write_text(json.dumps({'observed_at':2742,'raw':raw}))
            (state/'evidence.json').write_text(json.dumps(evidence))
            before={p.name:p.read_bytes() for p in state.iterdir()}
            data=read_evidence(root,'shop',2742)
            self.assertEqual(data['errors'], ['inventory:HTTP503'])
            self.assertEqual(data['market_clock']['local_minus_market_seconds'],742)
            self.assertFalse(any('supply' in i for i in evidence_diagnostics(root,'shop',2742)))
            self.assertTrue(json.loads(role_context(root,'shop',2742))['supply_timing']['open'])
            self.assertEqual(before,{p.name:p.read_bytes() for p in state.iterdir()})
            raw['restock']['open']=False
            path.write_text(json.dumps({'observed_at':2742,'raw':raw}))
            bad=read_evidence(root,'shop',2742)
            self.assertNotIn('market_clock',bad)
            self.assertIn('restock:invalid_or_stale_window',bad['errors'])
            self.assertIsNone(bad['next_supply_at'])


if __name__ == '__main__': unittest.main()
