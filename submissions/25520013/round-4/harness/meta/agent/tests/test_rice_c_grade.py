from copy import deepcopy
import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import limits
import policy_ranges
import policy_store
from tests import test_restock_budget as fixture


class RiceCGradeTests(unittest.TestCase):
    def test_rice_c_grade_is_accepted(self):
        result, h = self.quote()
        self.assertEqual(sum(row.get("bought", 0) for row in result["log"]), 3)
        self.assertEqual(h.kit.pay.call_count, 3)

    def test_reserved_rice_counts_toward_the_cap(self):
        result, h = self.quote(stock=3)
        self.assertTrue(result["quote_rejections"])
        self.assertTrue(all(row[1] == "food quote" for row in result["quote_rejections"]))
        h.kit.pay.assert_not_called()

    def test_successive_c_quotes_cannot_overrun_remaining_capacity(self):
        result, h = self.quote(stock=2)
        self.assertTrue(result["quote_rejections"])
        self.assertEqual(sum(row.get("bought", 0) for row in result["log"]), 1)
        h.kit.pay.assert_called_once()

    def test_other_food_c_grades_remain_ineligible(self):
        for sku in ("Gab7c8b3d", "G3c4127d8", "G35745411"):
            with self.subTest(sku=sku):
                result, h = self.quote(sku=sku)
                self.assertTrue(result["quote_rejections"])
                h.kit.pay.assert_not_called()

    def test_c_grade_quote_below_food_floor_is_rejected(self):
        result, h = self.quote(price=1290)
        self.assertTrue(result["quote_rejections"])
        self.assertTrue(all(row[1] == "food quote" for row in result["quote_rejections"]))
        h.kit.pay.assert_not_called()

    def test_shop_can_set_cap_to_zero(self):
        result, h = self.quote(cap=0)
        self.assertTrue(result["quote_rejections"])
        h.kit.pay.assert_not_called()

    def quote(self, *, sku=fixture.RICE, stock=0, price=3000, cap=3):
        h = fixture.RestockBudgetTests()
        with patch.object(fixture, "DRAFT", Path(__file__).resolve().parents[1] / "drafts" / "agent.v1.82.json"):
            h.setUp()
        h.call_seconds = 0
        h.kit.pay = Mock(return_value="fixture-tx")
        env = h.run_restock.__globals__
        env["read_policy"] = lambda: {
            "thresholds": policy_ranges.defaults(),
            "restock_cap": {},
            "food_c_cap": {fixture.RICE: cap},
        }
        case = h.fixture(fixture.NOW)
        case["hist"] = [dict(sku=sku, grade="B", cost=1000)] if sku != "G35745411" else []
        case["sold"] = [(fixture.NOW, sku)] * 36
        case["asks"]["asks"][sku] = 8
        case["trend"] = {
            "counts": {sku: [fixture.NOW] * 24},
            "prices": {sku: {"B": {"p25": 3000}, "C": {"p25": price}}},
        }
        case["inventory"]["units"] = [
            {"sku": sku, "grade": "C", "unit": f"reserved-{i}"} for i in range(stock)
        ]
        case["reserved"] = {u["unit"]: {"until": fixture.NOW + 300} for u in case["inventory"]["units"]}

        def post(_url, *, json, **_kwargs):
            if "quote" in json:
                return fixture.SimpleNamespace(status_code=200)
            data = {"units": [{"grade": "C", "cost": 1000}], "total": 1000,
                    "pay": {"to": "fixture", "wei": 0}, "quote": "fixture"}
            return fixture.SimpleNamespace(status_code=402, json=lambda: data)

        env["httpx"].post = post
        return h.run_restock({"fixture": case}, h.kit), h

    def test_shop_policy_cap_validation(self):
        draft = json.loads((Path(__file__).resolve().parents[1] / "drafts" / "agent.v1.82.json").read_bytes())
        env = {}
        exec(compile(draft["_toolsrc"]["policy"]["logic"], "policy/logic.py", "exec"), env)
        case = dict(now=fixture.NOW, policy={"restock_cap": {}, "food_c_cap": {fixture.RICE: 3}},
                    stock={}, trend={}, restock={}, asks={}, book=[], regulars={}, regular_demand={}, economics={})
        for cap in (0, 2, 3, 4, -1, False):
            with self.subTest(cap=cap):
                change = {"food_c_cap": {fixture.RICE: cap}, "reason": "정책 상한을 시험하기 위하여", "fixture": deepcopy(case), "dry": True}
                result = env["run"](change, None)
                if type(cap) is int and 0 <= cap <= 3:
                    self.assertEqual(result["policy"]["food_c_cap"], {fixture.RICE: cap})
                    self.assertTrue(result["changed"])
                else:
                    self.assertIn("error", result)
                    self.assertNotIn("changed", result)


class RiceCReleaseTests(unittest.TestCase):
    def setUp(self):
        self.drafts = Path(__file__).resolve().parents[1] / "drafts"
        self.draft = json.loads((self.drafts / "agent.v1.82.json").read_bytes())
        source = json.loads((self.drafts / "agent.v1.81.json").read_bytes())
        policy = json.loads((self.drafts / "agent.v1.76.json").read_bytes())
        self.before = {k: v for k, v in source.items() if k != "_toolsrc"}
        self.sources = {name: dict(code, version=1, permission_yml="version: 1", kit="fixture")
                        for name, code in {**source["_toolsrc"], **policy["_toolsrc"]}.items()
                        if name in {"restock", "policy"}}
        queue = json.loads(self.drafts.parent.joinpath("queue.json").read_bytes())
        self.entry = next(row for row in queue["entries"] if row["version"] == "v1.82")
        self.approval = limits.queue_owner_approval(self.entry, ["restock", "policy"])

    def test_approval_is_bound_to_the_release_and_both_source_hashes(self):
        self.assertTrue(limits.approval_matches(self.approval, self.draft))
        self.assertEqual(limits.check_content(self.before, self.draft, True, self.sources, approval=self.approval), [])
        for version in ("v1.81", "v1.83"):
            with self.subTest(version=version):
                self.assertIsNone(limits.queue_owner_approval(dict(self.entry, version=version), ["restock", "policy"]))
        edits = deepcopy(self.draft)
        edits["_toolsrc"]["policy"]["test"] += "\n"
        self.assertFalse(limits.approval_matches(self.approval, edits))
        self.assertIn("policy_tools", dict(limits.check_content(
            self.before, edits, True, self.sources, approval=self.approval)))
        self.sources["restock"]["logic"] += "\n"
        self.assertIn("policy_tools", dict(limits.check_content(
            self.before, self.draft, True, self.sources, approval=self.approval)))

    def test_strategy_rate_checks_apply_without_verified_fast_approval(self):
        now = 1796538700
        history = [{"ts": now - 30}, {"ts": now - 60}]
        self.assertEqual(limits.deployment_kind(self.entry), "strategy")
        self.assertIn("deploy_rate", dict(limits.check_queue_gap(self.entry, history, now)))
        policy = limits.deployment_policy(dict(self.entry, fast=False), history, now)
        self.assertIn("strategy_daily_cap", dict(limits.check_strategy_cap(policy)))
        fast = limits.deployment_policy(dict(self.entry, fast=True), history, now)
        self.assertEqual(limits.check_strategy_cap(fast), [])

    def test_policy_initialization_preserves_any_existing_valid_cap(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "policy.json")
            start = {"thresholds": policy_ranges.defaults(), "order": [fixture.RICE]}
            policy_store.write(path, start)
            self.assertTrue(policy_store.initialize_food_c_cap(path))
            self.assertEqual(policy_store.read(path), dict(start, food_c_cap={fixture.RICE: 6}))
            policy_store.undo_food_c_cap_initialization(path)
            self.assertEqual(policy_store.read(path), start)
            for cap in range(7):
                with self.subTest(cap=cap):
                    policy_store.write(path, dict(start, food_c_cap={fixture.RICE: cap}))
                    before = path.read_bytes()
                    self.assertFalse(policy_store.initialize_food_c_cap(path))
                    self.assertEqual(path.read_bytes(), before)
            policy_store.write(path, dict(start, food_c_cap={fixture.RICE: 7}))
            with self.assertRaises(ValueError):
                policy_store.initialize_food_c_cap(path)



class RiceCapPolicyTests(unittest.TestCase):
    def test_approved_cap_preserves_other_policy_values_and_can_be_restored(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, "policy.json")
            previous = Path(directory, "previous.json")
            start = {"food_c_cap": {fixture.RICE: 3}, "thresholds": policy_ranges.defaults()}
            policy_store.write(path, start)
            policy_store.apply_food_c_cap(path, previous)
            self.assertEqual(policy_store.read(path), dict(start, food_c_cap={fixture.RICE: 6}))

            edited = policy_store.read(path)
            edited["thresholds"]["forum_repeat_s"] = 7200
            policy_store.write(path, edited)
            policy_store.restore_food_c_cap(path, policy_store.read(previous))
            self.assertEqual(policy_store.read(path)["food_c_cap"], start["food_c_cap"])
            self.assertEqual(policy_store.read(path)["thresholds"]["forum_repeat_s"], 7200)

    def test_meta_can_change_only_the_rice_cap_and_watchdog_restores_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path, proposal = root / "policy.json", root / "proposal.json"
            start = {"food_c_cap": {fixture.RICE: 6}, "thresholds": policy_ranges.defaults()}
            policy_store.write(path, start)
            snapshot = policy_store.editable_values(start, rice=True)
            reason = "6시간 쌀 C 재고 회전과 판매율을 근거로 조정"
            for cap in (0, 6, 7, -1, True):
                policy_store.write(proposal, {"set": {"food_c_cap": {fixture.RICE: cap}}, "reason": reason})
                if type(cap) is int and 0 <= cap <= 6:
                    self.assertEqual(policy_store.proposal(proposal, snapshot, rice_only=True)[0]["food_c_cap"],
                                     {fixture.RICE: cap})
                else:
                    with self.assertRaises(ValueError):
                        policy_store.proposal(proposal, snapshot, rice_only=True)
            policy_store.write(proposal, {"set": {"forum_repeat_s": 7200}, "reason": reason})
            with self.assertRaises(ValueError):
                policy_store.proposal(proposal, snapshot, rice_only=True)
            after = dict(snapshot, food_c_cap={fixture.RICE: 4})
            changes = []
            policy_store.update(path, root, root, changes, snapshot, after, reason, 1000, "fixture", 1)
            self.assertEqual(policy_store.read(path)["food_c_cap"], {fixture.RICE: 4})
            policy_store.rollback(path, root, root, changes, changes[-1], 1300, ["fixture"])
            self.assertEqual(policy_store.read(path), start)
