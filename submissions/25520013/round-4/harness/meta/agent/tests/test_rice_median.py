"""Verify the rice quote basis and the exact v1.83 release approval."""

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import limits
import policy_ranges
import toolsource
from tests import test_restock_budget as fixture


AGENT = Path(__file__).resolve().parents[1]
RICE = fixture.RICE
OTHER_FOOD = "Gab7c8b3d"
MARKET_PRICES = {
    "A": {"p25": 14000, "median": 18200, "n": 9},
    "B": {"p25": 11800, "median": 14700, "n": 28},
    "C": {"p25": 8000, "median": 9405, "n": 4},
}


def draft(version):
    return json.loads((AGENT / "drafts" / f"agent.{version}.json").read_bytes())


class RiceMedianQuoteTests(unittest.TestCase):
    def quote(self, grade, cost, *, sku=RICE, prices=None, version="v1.83"):
        h = fixture.RestockBudgetTests()
        with patch.object(fixture, "DRAFT", AGENT / "drafts" / f"agent.{version}.json"):
            h.setUp()
        h.kit.pay = Mock(return_value="fixture-tx")
        env = h.run_restock.__globals__
        env["read_policy"] = lambda: {
            "thresholds": policy_ranges.defaults(),
            "restock_cap": {sku: 1},
            "food_c_cap": {RICE: 3},
        }
        case = h.fixture(fixture.NOW)
        case["asks"]["asks"] = {sku: 8}
        case["hist"] = [dict(sku=sku, grade="A", cost=1000)]
        case["sold"] = [(fixture.NOW, sku)] * 36
        case["trend"] = {
            "counts": {sku: [fixture.NOW] * 24},
            "prices": {sku: MARKET_PRICES if prices is None else prices},
        }
        quote = {
            "units": [{"grade": grade, "cost": cost}],
            "total": cost,
            "pay": {"to": "fixture", "wei": 0},
            "quote": "fixture",
        }

        def post(_url, *, json, **_kwargs):
            if "quote" in json:
                return SimpleNamespace(status_code=200)
            return SimpleNamespace(status_code=402, json=lambda: quote)

        env["httpx"].post = post
        result = h.run_restock({"fixture": case}, h.kit)
        return result, h.kit.pay

    def test_rice_a_and_b_quotes_accept_at_market_median(self):
        examples = {
            "A": (15055, 14940, 15569),
            "B": (12353, 12248, 12269, 10513, 10087, 12438, 12113, 11902),
        }
        for grade, costs in examples.items():
            for cost in costs:
                with self.subTest(grade=grade, cost=cost):
                    result, pay = self.quote(grade, cost)
                    self.assertEqual(result["log"][0]["bought"], 1, result)
                    pay.assert_called_once()
        for grade, cost in (("A", 15055), ("B", 12353)):
            with self.subTest(grade=grade):
                old, pay = self.quote(grade, cost, version="v1.82")
                self.assertTrue(old["quote_rejections"][0][1].startswith("live margin"), old)
                pay.assert_not_called()

    def test_other_food_keeps_p25_for_both_quote_checks(self):
        result, pay = self.quote("B", 11100, sku=OTHER_FOOD)
        rejection = result["quote_rejections"][0]
        self.assertEqual(rejection[:3], [OTHER_FOOD, "food quote", 372.0])
        self.assertEqual(rejection[3][0][2], "B:p25*0.97")
        pay.assert_not_called()

    def test_rice_food_floor_still_rejects_positive_live_margin(self):
        result, pay = self.quote("B", 14150)
        rejection = result["quote_rejections"][0]
        self.assertEqual(rejection[:3], [RICE, "food quote", 193.0])
        self.assertEqual(rejection[3][0][2:6], ["B:median*0.97", 14259.0, 28, 14874.5])
        pay.assert_not_called()

    def test_no_samples_for_quoted_grade_still_rejects(self):
        prices = {"A": MARKET_PRICES["A"]}
        for version in ("v1.82", "v1.83"):
            with self.subTest(version=version):
                result, pay = self.quote("B", 10000, prices=prices, version=version)
                rejection = result["quote_rejections"][0]
                self.assertEqual(rejection[:2], [RICE, "food quote"])
                self.assertGreater(rejection[2], 0)
                self.assertEqual(rejection[3][0][2:5], [None, 0, 0])
                pay.assert_not_called()

    def test_a_single_market_sample_retains_previous_eligibility(self):
        prices = dict(MARKET_PRICES, B={"p25": 14700, "median": 14700, "n": 1})
        for version in ("v1.82", "v1.83"):
            with self.subTest(version=version):
                result, pay = self.quote("B", 12353, prices=prices, version=version)
                self.assertEqual(result["log"][0]["bought"], 1, result)
                pay.assert_called_once()

    def test_rice_c_quote_remains_eligible_below_existing_cap(self):
        result, pay = self.quote("C", 8100)
        self.assertEqual(result["log"][0]["bought"], 1, result)
        pay.assert_called_once()


class RiceMedianApprovalTests(unittest.TestCase):
    def setUp(self):
        base = draft("v1.82")
        self.previous = {k: v for k, v in base.items() if k != "_toolsrc"}
        self.sources = {
            name: dict(code, version=1, permission_yml="version: 1", kit="fixture")
            for name, code in base["_toolsrc"].items()
        }
        self.candidate = draft("v1.83")
        entries = json.loads((AGENT / "queue.json").read_bytes())["entries"]
        idx = next(i for i, row in enumerate(entries) if row["version"] == "v1.82")
        self.entry = entries[idx + 1]
        self.assertEqual(self.entry["version"], "v1.83")
        self.approval = limits.queue_owner_approval(self.entry, ["restock"])

    def test_exact_pair_is_accepted_and_preserves_other_sources(self):
        self.assertEqual(limits.check_queue_approval(self.entry, ["restock"], self.candidate), [])
        self.assertEqual(limits.check_content(
            self.previous, self.candidate, True, self.sources, approval=self.approval), [])
        sources = toolsource.apply(self.sources, self.candidate["_toolsrc"])
        self.assertEqual(sources["policy"], self.sources["policy"])

    def test_approval_does_not_apply_to_other_versions_or_release_types(self):
        for changes in (
            {"version": "v1.82"}, {"version": "v1.83a"}, {"version": "v1.84"},
            {"error_fix": True}, {"structural_fix": True},
            {"requires": {"deployed": "v1.81"}},
        ):
            with self.subTest(changes=changes):
                entry = dict(self.entry, **changes)
                self.assertIn("owner_approval", dict(limits.check_queue_approval(
                    entry, ["restock"], self.candidate)))

    def test_approval_rejects_a_different_base_or_candidate(self):
        self.sources["restock"]["logic"] += "\n"
        self.assertIn("policy_tools", dict(limits.check_content(
            self.previous, self.candidate, True, self.sources, approval=self.approval)))
        edited = deepcopy(self.candidate)
        edited["_toolsrc"]["restock"]["test"] += "\n"
        self.assertFalse(limits.approval_matches(self.approval, edited))
        for field in ("base_sha256", "sha256"):
            with self.subTest(field=field):
                self.assertFalse(limits.approval_matches(
                    dict(self.approval, **{field: "0" * 64}), self.candidate))

    def test_queue_requires_v182_to_be_deployed(self):
        now = fixture.NOW
        self.assertIn("queue", dict(limits.check_queue(self.entry, "v1.83", [], now)))
        prior = [{"version": "v1.82", "status": "kept"}]
        self.assertEqual(limits.check_queue(self.entry, "v1.83", prior, now), [])

    def test_requires_approval_and_preserves_strategy_limits(self):
        self.assertIn("policy_tools", dict(limits.check_content(
            self.previous, self.candidate, True, self.sources)))
        now = fixture.NOW
        history = [{"ts": now - 30}, {"ts": now - 60}]
        self.assertEqual(limits.deployment_kind(self.entry), "strategy")
        self.assertIn("deploy_rate", dict(limits.check_queue_gap(self.entry, history, now)))
        policy = limits.deployment_policy(dict(self.entry, fast=False), history, now)
        self.assertIn("strategy_daily_cap", dict(limits.check_strategy_cap(policy)))
        fast = limits.deployment_policy(dict(self.entry, fast=True), history, now)
        self.assertEqual(limits.check_strategy_cap(fast), [])
