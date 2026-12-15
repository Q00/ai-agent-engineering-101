"""Staged routing seams. LABEL: every 'positive' here is a SEAM FIXTURE result, NOT actual official business-tool
success; no market call, quote, reservation, JWT or payment happens. Real-root reads are read-only."""
import json
from pathlib import Path
import shutil
import sys
import unittest
import uuid

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[2]
sys.path[:0] = [str(STAGE), str(ROOT)]
import scope_amendment_guard as sa
import scope_routing as sr

rg = sa.rg
NOW = 1_800_000_000.0
NEW = 'Gx0000001'
CATALOG = [{'sku': NEW, 'name': 'fixture', 'category': 'c', 'list_price': 1000, 'kind': 'goods', 'shelf_hours': None},
           {'sku': 'Gfood0001', 'name': 'f', 'category': 'c', 'list_price': 500, 'kind': 'food', 'shelf_hours': 48}]
DEMAND = {'observations': [
    {'ref': 'handler_in:cust', 'src': 'ops_memory:a2a_handler', 'at': NOW - 600, 'text': 'customer asks'},
    {'ref': 'op:1', 'src': 'ops_memory:operator', 'at': NOW - 600, 'text': 'operator'},
    {'ref': 'handler_in:old', 'src': 'ops_memory:a2a_handler', 'at': NOW - 3 * 86400, 'text': 'old history'}]}


def dm(**over):
    d = dict(obs=['handler_in:cust'], sku=NEW, grade=None, max_credits=None, min_life_s=None, resale_credits=3000)
    d.update(over)
    return d


def unit(**over):
    u = dict(sku=NEW, unit='u-abc123', grade='A', kind='goods', expires_at=None)
    u.update(over)
    return u


class DemandMatch(unittest.TestCase):
    def test_seam_positive_null_conditions_not_official(self):
        self.assertIsNone(sr.demand_match_problem(dm(), DEMAND, CATALOG, NOW))

    def test_refusals(self):
        cases = [(dm(obs=['handler_in:none']), 'unknown_observation'), (dm(obs=[]), 'unknown_observation'),
                 (dm(obs=['op:1']), 'not_customer_source'), (dm(obs=['handler_in:old']), 'observation_not_current'),
                 (dm(sku='Gnotincat'), 'sku_not_in_official_catalog'),
                 (dm(sku=rg.ELIGIBLE_SKUS_ORDERED[0]), 'sku_not_amendment_route'),
                 (dm(resale_credits=None), 'resale_required'), (dm(grade=''), 'malformed_condition'),
                 (dm(max_credits=True), 'malformed_condition'), (dict(dm(), keyword='x'),
                                                                 'model_asserted_fields_not_accepted')]
        for d, why in cases:
            self.assertEqual(sr.demand_match_problem(d, DEMAND, CATALOG, NOW), why, d)
        d = dm()
        del d['grade']
        self.assertEqual(sr.demand_match_problem(d, DEMAND, CATALOG, NOW), 'demand_match_incomplete')


class QuoteGate(unittest.TestCase):
    def gate(self, d=None, u=None, total=1000, qid='q1', deadline=int(NOW) + 100, gr=50):
        return sr.quote_gate(d or dm(), u or unit(), total, qid, deadline, gr, NOW)

    def test_seam_positive_not_official(self):
        self.assertIsNone(self.gate())

    def test_null_conditions_not_invented_explicit_mismatch_rejected(self):
        # CORRECTION (brief item 2, stricter): the unit's grade must always be known, even if not stated
        self.assertEqual(self.gate(u=unit(grade=None)), 'unit_grade_unknown')
        self.assertEqual(self.gate(d=dm(grade='A'), u=unit(grade=None)), 'grade_unconfirmed')
        self.assertEqual(self.gate(d=dm(grade='B')), 'grade_mismatch')
        self.assertEqual(self.gate(d=dm(max_credits=900)), 'over_customer_budget')
        food = dict(sku=NEW, unit='u-f1', grade='A', kind='food')
        self.assertIsNone(self.gate(u=dict(food, expires_at=NOW + 100)))
        self.assertEqual(self.gate(d=dm(min_life_s=200), u=dict(food, expires_at=NOW + 100)), 'remaining_life_short')
        self.assertEqual(self.gate(u=dict(food, expires_at=NOW - 1)), 'expiry_malformed_or_expired')

    def test_stdlib_gate_constants_equal_frozen_guard(self):
        import scope_quote_gate as qg
        self.assertEqual((qg.CREDIT_WEI, qg.CAP_WEI, qg.QUOTE_TTL), (rg.CREDIT_WEI, rg.CAP_WEI, rg.QUOTE_TTL))
        self.assertIs(sr.quote_gate, qg.quote_gate)

    def test_financial_refusals(self):
        self.assertEqual(self.gate(d=dm(resale_credits=1000)), 'non_positive_net_or_below_cost')
        self.assertEqual(self.gate(d=dm(resale_credits=1300), gr=100), 'non_positive_net_or_below_cost')
        self.assertEqual(self.gate(total=100_001), 'over_lifetime_cap')
        self.assertEqual(self.gate(deadline=int(NOW) + 500), 'quote_deadline_invalid')
        self.assertEqual(self.gate(u=unit(sku='Gother')), 'quote_unit_mismatch')
        self.assertEqual(self.gate(total=True), 'quote_total_malformed')


class QuoteGateCorrection(unittest.TestCase):
    """Brief item 2: explicit conditions are never dropped; only official kinds; unit grade always known."""

    def gate(self, d=None, u=None):
        return sr.quote_gate(d or dm(), u or unit(), 1000, 'q1', int(NOW) + 100, 50, NOW)

    def test_explicit_life_on_goods_without_expiry_holds(self):
        self.assertEqual(self.gate(d=dm(min_life_s=3600)), 'remaining_life_unverifiable')
        self.assertEqual(self.gate(d=dm(min_life_s=3600), u=unit(expires_at='soon')), 'remaining_life_unverifiable')
        self.assertEqual(self.gate(d=dm(min_life_s=3600), u=unit(expires_at=NOW - 1)), 'remaining_life_unverifiable')
        self.assertEqual(self.gate(d=dm(min_life_s=3600), u=unit(expires_at=NOW + 100)), 'remaining_life_short')
        self.assertIsNone(self.gate(d=dm(min_life_s=3600), u=unit(expires_at=NOW + 3600)))   # verifiable: seam ok
        self.assertIsNone(self.gate())                     # no explicit life: goods without expiry not refused

    def test_only_official_kinds(self):
        for k in ('invented', '', None, 'Goods', 'service', 1):
            self.assertEqual(self.gate(u=unit(kind=k)), 'kind_unknown', k)
        self.assertEqual(self.gate(u=unit(kind='food', expires_at=None)), 'expiry_malformed_or_expired')

    def test_unit_grade_always_known(self):
        for g in (None, '', 3):
            self.assertEqual(self.gate(u=unit(grade=g)), 'unit_grade_unknown', g)
            self.assertEqual(self.gate(d=dm(grade='A'), u=unit(grade=g)), 'grade_unconfirmed', g)
        self.assertIsNone(self.gate(u=unit(grade='C')))        # customer grade unspecified: any known grade ok


class Readiness(unittest.TestCase):
    def test_real_root_new_skus_are_honestly_held_today(self):
        """Read-only fact about the CURRENT production tree: no new SKU has native checkout or price registration."""
        holds = sr.checkout_readiness(ROOT, 'G000f6cda', {'sku': 'G000f6cda', 'kind': 'goods'})
        self.assertIn('generic_checkout_unregistered', holds)
        self.assertIn('price_registry_unregistered', holds)
        self.assertIn('price_integration_scope', holds)

    def test_real_root_dependencies_match_frozen_hashes(self):
        self.assertEqual(sr.dependency_problems(ROOT), {})

    def test_seam_registered_fixture_ready_not_official(self):
        root = STAGE / 'fixture-runs' / ('ready-' + uuid.uuid4().hex)
        self.addCleanup(shutil.rmtree, root, True)
        (root / 'tools/generic_sku_checkout').mkdir(parents=True)
        (root / 'evaluation/recurring-trade-100').mkdir(parents=True)
        (root / sr.GENERIC_CHECKOUT_PERMISSION).write_text(
            f'permission:\n  write: [demand_checkout_records/{NEW}.json, demand_checkout_records/{NEW}.json.tmp]\n')
        b = {'below_cost_liquidation': False,
             'skus': {NEW: {'kind': 'goods', 'ceiling_credits': 5000, 'offered_warranty_hours': 0, 'unit': None}}}
        (root / sr.PRICE_BOUNDS).write_text(json.dumps(b))
        (root / sr.PRICE_APPROVAL).write_text(json.dumps({'initial_eligible_skus': [NEW]}))
        self.assertEqual(sr.checkout_readiness(root, NEW, CATALOG[0]), [])
        b['skus'][NEW]['offered_warranty_hours'] = 24
        b['below_cost_liquidation'] = True
        (root / sr.PRICE_BOUNDS).write_text(json.dumps(b))
        self.assertEqual(sr.checkout_readiness(root, NEW, {'kind': 'food'}),
                         ['price_registry_kind_mismatch', 'warranty_not_allowed', 'below_cost_policy_enabled'])


if __name__ == '__main__':
    unittest.main()
