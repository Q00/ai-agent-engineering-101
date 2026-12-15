"""Cover quote rerolls and shop policy ordering with a fake market and clock."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

import limits
import policy_ranges
from tests import test_restock_budget as fixture
from tests import test_restock_food_quote_cooldown as previous


DRAFT = Path(fixture.DRAFT).with_name("agent.v1.81.json")


def load_draft(harness):
    with patch.object(fixture, "DRAFT", DRAFT):
        fixture.RestockBudgetTests.setUp(harness)
    harness.env = harness.run_restock.__globals__
    harness.env["read_policy"] = lambda: {"thresholds": policy_ranges.defaults()}


class RestockPolicyOrderTests(fixture.RestockBudgetTests):
    def setUp(self):
        load_draft(self)

    def test_explicit_order_finishes_listed_anchor_attempts_first(self):
        tea = "G0746760c"
        case = self.fixture(fixture.NOW)
        case["trend"]["prices"][tea] = {"B": {"p25": 3000}}
        case["hist"].append({"sku": tea, "grade": "B", "cost": 1000})
        case["sold"].extend([(fixture.NOW, tea)] * 36)
        case["trend"]["counts"][tea] = [fixture.NOW] * 24
        case["asks"]["asks"][tea] = 5
        case["policy"] = {"order": [tea, fixture.RICE]}
        self.call_seconds = 0
        self.quote_cost = 4000
        self.run_restock({"fixture": case}, self.kit)
        self.assertEqual(self.quote_calls, [tea] * 3 + [fixture.RICE] * 3 + [fixture.LEEK])
        self.kit.pay.assert_not_called()

    def test_ordered_anchor_uses_the_first_three_attempts_with_tight_budget(self):
        case = self.fixture(fixture.NOW)
        case["policy"] = {"order": [fixture.RICE], "restock_cap": {}}
        self.quote_cost = 4000
        result = self.run_restock({"fixture": case}, self.kit)
        self.assertEqual(self.quote_calls, [fixture.RICE] * 3)
        self.assertEqual(result["log"][-1], {"sku": fixture.LEEK, "skip": "time budget", "elapsed_s": 57})
        self.kit.pay.assert_not_called()


class RestockRerollTests(unittest.TestCase):
    def setUp(self):
        harness = previous.RestockFoodQuoteCooldownTests()
        load_draft(harness)
        harness.last = {}
        harness.env["open"] = harness.open_result
        self.harness = harness

    def test_live_margin_rejections_do_not_skip_the_next_window(self):
        harness = self.harness
        now = fixture.NOW
        rice = fixture.RICE
        for current in (now, now + 1200, now + 2400):
            result = harness.open_window(current)
            self.assertIn(rice, harness.quote_calls)
            self.assertFalse(result["quote_run"]["skipped"])
            self.assertTrue(all(row[1].startswith("live margin ") for row in result["quote_rejections"]))
            self.assertEqual(harness.last["quote_retry"][rice][1:], [None, 0])
        harness.kit.pay.assert_not_called()

    def test_existing_live_margin_cooldown_is_discarded_on_upgrade(self):
        harness = self.harness
        now = fixture.NOW
        harness.last = {"quote_retry": {
            fixture.RICE: [now - 1200, "live margin", 2],
            fixture.LEEK: [now - 1200, "pile", 2],
        }}
        result = harness.open_window(now)
        self.assertEqual(result["quote_run"]["quoted"], [fixture.RICE])
        self.assertEqual(result["quote_run"]["skipped"], {fixture.LEEK: "pile"})
        self.assertTrue(result["quote_rejections"])
        harness.kit.pay.assert_not_called()

class RestockPolicyReleaseTests(unittest.TestCase):
    def setUp(self):
        self.draft = json.loads(DRAFT.read_bytes())
        prior = json.loads(DRAFT.with_name("agent.v1.78.json").read_bytes())
        self.live = {k: v for k, v in prior.items() if k != "_toolsrc"}
        self.source = dict(prior["_toolsrc"]["restock"], version=1, permission_yml="version: 1", kit="fixture")
        queue = json.loads(DRAFT.parent.parent.joinpath("queue.json").read_bytes())
        self.entry = next(row for row in queue["entries"] if row["version"] == "v1.81")

    def check_release(self, *, entry=None, source=None, draft=None):
        entry = self.entry if entry is None else entry
        source = self.source if source is None else source
        draft = self.draft if draft is None else draft
        policy_release = limits.policy_release(entry, self.live["goal"], draft["goal"], ["restock"])
        return limits.check_content(self.live, draft, True, {"restock": source}, policy_release=policy_release)

    def test_only_the_approved_transition_can_update_the_restock_reader(self):
        self.assertEqual(self.check_release(), [])
        with self.subTest("different installed source"):
            source = dict(self.source, logic=self.source["logic"] + "\n")
            self.assertIn("policy_tools", dict(self.check_release(source=source)))
        with self.subTest("different candidate source"):
            code = dict(self.draft["_toolsrc"]["restock"])
            code["test"] += "\n"
            draft = dict(self.draft, _toolsrc={"restock": code})
            self.assertIn("policy_tools", dict(self.check_release(draft=draft)))
        for version in ("v1.78", "v1.82"):
            with self.subTest(version=version):
                self.assertIn("policy_tools", dict(self.check_release(entry=dict(self.entry, version=version))))

    def test_release_waits_for_v178(self):
        self.assertTrue(limits.check_queue(self.entry, "v1.81", [{"version": "v1.80", "status": "kept"}], 0))
        self.assertEqual(limits.check_queue(self.entry, "v1.81", [{"version": "v1.78", "status": "watch"}], 0), [])
