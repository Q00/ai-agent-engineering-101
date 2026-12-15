"""Exercise quote cooldowns across supply windows without network or payment."""

import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import limits
from tests import test_restock_budget as fixture
from tests import test_restock_rejections as telemetry


class RestockCooldownTests(telemetry.RestockRejectionTests):
    def setUp(self):
        draft = Path(fixture.DRAFT).with_name("agent.v1.66.json")
        with patch.object(fixture, "DRAFT", draft):
            fixture.RestockBudgetTests.setUp(self)
        self.last = {}
        self.env = self.run_restock.__globals__
        self.env["open"] = self.open_result

    def open_result(self, path, mode="r"):
        self.assertEqual(path, "data/restock.json")
        if mode == "r":
            return io.StringIO(json.dumps(self.last))
        return fixture.SimpleNamespace(write=self.save_result)

    def save_result(self, value):
        self.last = json.loads(value)

    def open_window(self, now, *, closes_at=None, cost=4000):
        self.time = now
        self.call_seconds = 0
        self.quote_cost = cost
        self.quote_calls.clear()
        case = self.fixture(now)
        if closes_at is not None:
            case["restock"]["closes_at"] = closes_at
        original = self.env["httpx"].post

        def quote(url, *, json, **kwargs):
            if json["sku"] == fixture.LEEK:
                self.quote_calls.append(fixture.LEEK)
                return fixture.SimpleNamespace(status_code=503, text="")
            return original(url, json=json, **kwargs)

        with patch.object(self.env["httpx"], "post", quote):
            return self.run_restock({"fixture": case}, self.kit)

    def test_two_distinct_windows_skip_the_sku_and_expire(self):
        now = fixture.NOW
        self.open_window(now)
        self.open_window(now + 60, closes_at=now + 180)
        rice = fixture.RICE
        self.assertEqual(self.last["quote_retry"][rice][2], 1)
        result = self.open_window(now + 1200, cost=5000)
        self.assertEqual(result["quote_run"]["skipped"], {})
        self.assertEqual(self.last["quote_retry"][rice][2], 2)
        for current in (now + 2400, now + 3600):
            result = self.open_window(current)
            self.assertEqual(self.quote_calls, [fixture.LEEK])
            self.assertEqual(result["quote_run"], {
                "quoted": [fixture.LEEK], "skipped": {rice: "live margin"}, "budget": False,
            })
            self.assertEqual(self.last["quote_retry"][rice][0], now + 1380)
        result = self.open_window(now + 1380 + 7200)
        self.assertEqual(self.quote_calls[0], rice)
        self.assertEqual(result["quote_run"]["skipped"], {})
        self.assertEqual(self.last["quote_retry"][rice][2], 1)
        self.kit.pay.assert_not_called()

    def test_different_or_mixed_outcomes_break_the_streak(self):
        now = fixture.NOW
        rice = fixture.RICE
        self.open_window(now)
        original = self.env["httpx"].post

        def shelf_quote(url, *, json, **kwargs):
            response = original(url, json=json, **kwargs)
            payload = response.json()
            payload["units"][0]["expires_at"] = self.time + 100
            return fixture.SimpleNamespace(status_code=402, json=lambda: payload)

        with patch.object(self.env["httpx"], "post", shelf_quote):
            result = self.open_window(now + 1200)
        self.assertEqual(result["quote_run"]["skipped"], {})
        self.assertEqual(self.last["quote_retry"][rice][1:], ["shelf<24h", 1])
        self.open_window(now + 1260, closes_at=now + 1380)
        self.assertEqual(self.last["quote_retry"][rice][1:], [None, 0])
        result = self.open_window(now + 2400)
        self.assertIn(rice, result["quote_run"]["quoted"])
        self.assertEqual(self.last["quote_retry"][rice][2], 1)

    def test_food_quote_with_positive_margin(self):
        now = fixture.NOW
        rice = fixture.RICE
        self.quote_price = 3000
        result = self.open_window(now, cost=2700)
        self.assertEqual(result["quote_rejections"][0][1], "food quote")
        self.assertEqual(self.last["quote_retry"][rice][1:], ["food quote", 1])


    def test_live_margin_below_trial_threshold_but_positive_is_not_tracked(self):
        self.call_seconds = 0
        self.quote_cost = 2600
        result = self.run_restock({"fixture": self.fixture(fixture.NOW)}, self.kit)
        self.assertIn("live margin 160", [row[1] for row in result["quote_rejections"]])
        self.assertEqual(self.last["quote_retry"][fixture.LEEK][1:], [None, 0])
        self.kit.pay.assert_not_called()


class RestockCooldownSizeTests(unittest.TestCase):
    def test_large_restocks_use_the_managed_source_without_a_size_approval(self):
        directory = Path(fixture.DRAFT).parent
        draft = json.loads((directory / "agent.v1.66.json").read_text())
        previous = json.loads((directory / "agent.v1.65.json").read_text())
        sources = {"restock": dict(previous.pop("_toolsrc")["restock"],
                                  version=8, permission_yml="name: restock\nversion: 8\n")}
        block = draft["_toolsrc"]["restock"]
        self.assertGreater(len(block["logic"]) + len(block["test"]), limits.BLOCK_HARD_MAX)
        for authored in (False, True):
            self.assertEqual(limits.check_content(previous, draft, authored, sources), [])
