"""Record rejected supply quote amounts without changing buy decisions."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

import limits
import policy_ranges
from tests import test_restock_budget as fixture


class RestockQuotePaymentTests(unittest.TestCase):
    def setUp(self):
        draft = Path(fixture.DRAFT).with_name("agent.v1.78.json")
        self.harness = fixture.RestockBudgetTests()
        with patch.object(fixture, "DRAFT", draft):
            self.harness.setUp()
        self.harness.call_seconds = 0
        self.env = self.harness.run_restock.__globals__
        self.env["read_policy"] = lambda: {"thresholds": policy_ranges.defaults()}
        self.quote_requests = []

    def reject(self, units, total, p25):
        payment = {"to": "fixture", "wei": "120000000", "data": "0x1234"}
        payload = {"units": units, "total": total, "pay": dict(payment, unused="omit")}
        case = self.harness.fixture(fixture.NOW, price={fixture.RICE: p25})
        case["hist"] = [u for u in case["hist"] if u["sku"] == fixture.RICE]

        def quote(_url, *, json, **_kwargs):
            self.quote_requests.append(json)
            return fixture.SimpleNamespace(status_code=402, json=lambda: payload)

        self.env["httpx"].post = quote
        result = self.harness.run_restock({"fixture": case}, self.harness.kit)
        self.harness.kit.pay.assert_not_called()
        self.assertGreater(result["plan"][0]["qty"], 1)
        self.assertTrue(self.quote_requests)
        self.assertTrue(all(row["qty"] == 1 for row in self.quote_requests))
        self.assertTrue(result["quote_rejections"])
        for row in result["quote_rejections"]:
            self.assertEqual(row[4], dict(total=total, pay=payment, unit_count=len(units)))
        saved = json.loads(self.env["open"]().write.call_args.args[0])
        self.assertEqual(saved["quote_rejections"], result["quote_rejections"])
        return result["quote_rejections"][0]

    def test_food_rejection_keeps_the_single_unit_total_guard(self):
        # Observed grades, costs and p25. The original quote totals were not logged.
        for cost, p25 in ((10513, 11831), (10087, 11705)):
            with self.subTest(cost=cost):
                row = self.reject([{"grade": "B", "cost": cost}], 12000, p25)
                self.assertEqual(row[1], "food quote")
                self.assertEqual(row[3][0][1], cost)

    def test_unexpected_multiple_units_are_still_rejected(self):
        row = self.reject([{"grade": "B", "cost": 1000}] * 2, 2000, 5000)
        self.assertEqual(row[1], "food quote")

    def test_empty_quote_logs_zero_units(self):
        row = self.reject([], 12000, 11831)
        self.assertEqual(row[4]["unit_count"], 0)


class RestockQuoteReleaseTests(unittest.TestCase):
    def setUp(self):
        drafts = Path(fixture.DRAFT).parent
        self.before = json.loads((drafts / "agent.v1.80.json").read_text())
        self.after = json.loads((drafts / "agent.v1.78.json").read_text())
        base = json.loads((drafts / "agent.v1.75.json").read_text())["_toolsrc"]["restock"]
        self.sources = {"restock": dict(base, version=1, permission_yml="version: 1", kit="fixture")}
        queue = json.loads((drafts.parent / "queue.json").read_text())
        self.entries = {e["version"]: dict(e, status="queued") for e in queue["entries"]}

    def test_exact_logging_release_can_pass_the_meta_reader_guard(self):
        goal = self.before["goal"]
        entry = self.entries["v1.78"]
        self.assertTrue(limits.policy_release(entry, goal, goal, ["restock"]))
        self.assertFalse(limits.policy_release(dict(entry, draft_by="meta-agent"), goal, goal, ["restock"]))
        self.assertFalse(limits.policy_release(dict(entry, version="v1.81"), goal, goal, ["restock"]))
        self.assertFalse(limits.policy_release(entry, goal, goal + "changed", ["restock"]))
        self.assertFalse(limits.policy_release(entry, goal, goal, ["restock", "price_rule"]))
        self.assertEqual(limits.check_content(self.before, self.after, True, self.sources,
                                             policy_release=True), [])
        self.assertIn("policy_tools", dict(limits.check_content(self.before, self.after, True, self.sources)))

    def test_wrong_base_or_payment_change_is_rejected(self):
        saved = self.sources["restock"]["logic"]
        self.sources["restock"]["logic"] += "# alternate base\n"
        self.assertIn("policy_tools", dict(limits.check_content(
            self.before, self.after, True, self.sources, policy_release=True)))
        self.sources["restock"]["logic"] = saved
        restock = self.after["_toolsrc"]["restock"]
        restock["logic"] = restock["logic"].replace("z['total'] + 210", "z['total'] + 211")
        self.assertIn("policy_tools", dict(limits.check_content(
            self.before, self.after, True, self.sources, policy_release=True)))

    def test_forum_watch_follows_v180_after_v178_leaves_the_queue(self):
        releases = ("v1.77", "v1.80", "v1.78", "v1.79")
        self.assertEqual([v for v in self.entries if v in releases], list(releases))
        queue = {"entries": [self.entries[v] for v in releases[2:]]}
        history = [{"version": "v1.80", "status": "kept"}]
        self.assertTrue(limits.check_queue(limits.queue_top(queue), "v1.79", history, 0))
        for status in ("rolled_back", "superseded"):
            with self.subTest(status=status):
                queue["entries"][0]["status"] = status
                self.assertEqual(limits.check_queue(limits.queue_top(queue), "v1.79", history, 0), [])
