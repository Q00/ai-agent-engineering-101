"""Exercise round-robin restock quotes without network, filesystem writes or a shop wallet."""

import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, mock_open, patch

DRAFT = Path(__file__).resolve().parents[1] / "drafts" / "agent.v1.64.json"
RICE = "G08f8a849"
LEEK = "G42d033fd"
NOW = 1796458800


class RestockBudgetTests(unittest.TestCase):
    def setUp(self):
        self.time = NOW
        self.quote_calls = []
        self.quote_price = 100
        self.quote_cost = 1000
        self.call_seconds = 19
        self.kit = SimpleNamespace(market="http://fixture", token=lambda _: "fixture",
                                   pay=Mock(side_effect=AssertionError("must not pay")))
        code = json.loads(DRAFT.read_text())["_toolsrc"]["restock"]["logic"]
        transport = SimpleNamespace(post=self.quote)
        env = {}
        with patch.dict(sys.modules, {"httpx": transport}):
            exec(compile(code, "restock/logic.py", "exec"), env)
        env["open"] = mock_open()
        env["time"] = SimpleNamespace(time=lambda: self.time, sleep=self.advance)
        self.run_restock = env["run"]

    def advance(self, seconds):
        self.time += seconds

    def quote(self, _url, *, json, **_kwargs):
        sku = json["sku"]
        self.quote_calls.append(sku)
        self.advance(self.call_seconds)
        payload = {"units": [{"grade": "B", "cost": self.quote_cost}],
                   "total": self.quote_price, "pay": {"to": "fixture", "wei": 0}}
        return SimpleNamespace(status_code=402, json=lambda: payload)

    def fixture(self, window, *, price=None):
        skus = (RICE, LEEK)
        return dict(
            restock={"open": True, "opens_at": window, "closes_at": window + 180},
            inventory={"units": [], "balance": 200000},
            reserved={}, regulars={}, asks={"asks": {RICE: 5}},
            hist=[{"sku": sku, "grade": "B", "cost": 1000} for sku in skus],
            sold=[(window, sku) for sku in skus for _ in range(36)],
            trend={"prices": {sku: {"B": {"p25": (price or {}).get(sku, 3000)}} for sku in skus},
                   "counts": {sku: [window] * 24 for sku in skus}},
        )

    def test_a_non_anchor_reaches_its_quote_before_anchors_repeat(self):
        self.quote_cost = 4000
        result = self.run_restock({"fixture": self.fixture(NOW)}, self.kit)
        self.assertEqual(self.quote_calls, [RICE, LEEK, RICE])
        self.assertEqual(result["log"][-1], {"sku": RICE, "skip": "time budget", "elapsed_s": 57})
        self.assertTrue(result["log"][1]["skip"].startswith("live margin"))
        self.kit.pay.assert_not_called()

    def test_attempt_limits_are_unchanged_when_time_is_available(self):
        self.call_seconds = 0
        self.quote_cost = 4000
        self.run_restock({"fixture": self.fixture(NOW)}, self.kit)
        self.assertEqual(self.quote_calls, [RICE, LEEK, RICE, RICE])
        self.kit.pay.assert_not_called()

    def test_food_floor_rejects_a_positive_margin_quote_below_the_price_floor(self):
        self.call_seconds = 0
        self.quote_price = 1000
        case = self.fixture(NOW, price={RICE: 1290, LEEK: 500})
        result = self.run_restock({"fixture": case}, self.kit)
        self.assertTrue(result["log"])
        self.assertTrue(all(row["skip"] == "food quote" for row in result["log"]))
        self.kit.pay.assert_not_called()
