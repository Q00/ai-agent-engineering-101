"""Exercise the quote selection boundary without network or a shop wallet."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, mock_open, patch

import policy_ranges
import policy_store

ROOT = Path(__file__).resolve().parents[1]
DRAFT = ROOT / "drafts/agent.v1.110.json"
SKU = "G4e4eabdb"
NOW = 1796724000


class GoodsCCostTests(unittest.TestCase):

    def setUp(self):
        logic = json.loads(DRAFT.read_text())["_toolsrc"]["restock"]["logic"]
        env = {}
        with patch.dict(sys.modules, {"httpx": SimpleNamespace(post=self.post)}):
            exec(compile(logic, "restock/logic.py", "exec"), env)
        env["open"] = mock_open()
        env["time"] = SimpleNamespace(time=lambda: NOW)
        env["read_policy"] = lambda: {"thresholds": self.values}
        self.run_restock = env["run"]
        self.values = policy_ranges.defaults()
        self.kit = SimpleNamespace(market="http://fixture", token=lambda _: "fixture", pay=Mock(return_value="tx"))
        self.settle = Mock(return_value=SimpleNamespace(status_code=200))
        self.fixture = {
            "restock": {"open": True, "closes_at": NOW + 90},
            "inventory": {"balance": 2_000_000},
            "regulars": {}, "reserved": {}, "asks": {"asks": {SKU: 2}}, "hist": [],
            "trend": {"prices": {SKU: {grade: {"p25": 400_000} for grade in "ABC"}}},
            "catalog": [{"sku": SKU, "kind": "goods"}],
        }

    def post(self, _url, *, json, **_kwargs):
        if "quote" in json:
            return self.settle(json)
        self.assertEqual(json["sku"], SKU)
        return SimpleNamespace(status_code=402, json=lambda: {
            "units": self.units, "quote": "fixture",
            "total": sum(float(row["cost"]) for row in self.units),
            "pay": {"to": "fixture", "wei": 0},
        })

    def quote(self, *units, rejected=False, reason="goods C cost cap"):
        self.kit.pay.reset_mock()
        self.settle.reset_mock()
        self.units = units
        out = self.run_restock({"fixture": self.fixture}, self.kit)
        if rejected:
            self.assertEqual(out["log"], [{"sku": SKU, "skip": reason}])
            self.assertEqual(out["quote_rejections"][0][1], reason)
            self.kit.pay.assert_not_called()
            self.settle.assert_not_called()
        else:
            self.kit.pay.assert_called_once()
            self.settle.assert_called_once()
            self.assertEqual(out["log"][0]["code"], 200)

    def test_cost_boundary_for_catalog_goods(self):
        self.quote({"grade": "C", "cost": 20_000}, rejected=True)
        self.quote({"grade": "C", "cost": 19_999})

    def test_expensive_a_and_b_goods_pass_the_new_selection(self):
        for grade in "AB":
            with self.subTest(grade=grade):
                self.quote({"grade": grade, "cost": 246_220})

    def test_expensive_c_food_passes_the_new_selection(self):
        self.fixture["catalog"][0]["kind"] = "food"
        self.quote({"grade": "C", "cost": 20_000})

    def test_one_blocked_unit_rejects_the_entire_quote(self):
        self.quote({"grade": "B", "cost": 1_000},
                   {"kind": "goods", "grade": "C", "cost": 20_000}, rejected=True)

    def test_unclassified_expensive_c_offer_is_skipped(self):
        self.fixture["catalog"] = []
        self.quote({"grade": "C", "cost": 20_000}, rejected=True, reason="C cost cap: unknown kind")

    def test_configured_limit_can_only_tighten_the_cap(self):
        self.values["goods_c_max_cost"] = 15_000
        self.quote({"grade": "C", "cost": 15_000}, rejected=True)
        self.quote({"grade": "C", "cost": 14_999})
        self.values["goods_c_max_cost"] = 30_000
        self.quote({"grade": "C", "cost": 20_000}, rejected=True)
        del self.values["goods_c_max_cost"]
        self.quote({"grade": "C", "cost": 20_000}, rejected=True)

    def test_policy_seed_preserves_existing_values_and_is_reversible(self):
        values = self.values.copy()
        del values["goods_c_max_cost"]
        self.assertEqual(policy_ranges.errors(values), [])
        for cost in (0, 20_001, 19_999.5, True):
            self.assertTrue(policy_ranges.errors(dict(values, goods_c_max_cost=cost)))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "policy.json"
            previous = {"thresholds": values, "order": [SKU]}
            policy_store.write(path, previous)
            self.assertTrue(policy_store.initialize_goods_c_max_cost(path))
            self.assertEqual(policy_store.read(path), dict(previous, thresholds=self.values))
            self.assertFalse(policy_store.initialize_goods_c_max_cost(path))
            policy_store.undo_goods_c_max_cost_initialization(path)
            self.assertEqual(policy_store.read(path), previous)
