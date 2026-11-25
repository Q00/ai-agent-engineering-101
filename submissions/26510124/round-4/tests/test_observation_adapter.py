from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from strategy.observations import project, adapt_saved, supply_horizon
from strategy.runtime import evidence_diagnostics, read_evidence, inventory_analysis, policy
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


if __name__ == '__main__': unittest.main()
