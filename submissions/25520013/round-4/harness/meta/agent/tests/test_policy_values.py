"""Offline tests for range validation, audit, recovery, and the guarded release."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import limits
import policy_ranges
import policy_store
import scoring

from tests.watchdog_fixture import load_watchdog

W = load_watchdog()


class PolicyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.meta = self.root / "meta"
        self.state = self.meta / "agent"
        self.state.mkdir(parents=True)
        self.shop = self.root / "agent"
        (self.shop / "data").mkdir(parents=True)
        self.path = self.shop / "data" / "policy.json"
        self.before = policy_ranges.defaults()
        self.after = dict(self.before, trial_margin=450)
        self.now = 1796491500
        policy_store.write(self.path, dict(thresholds=self.before, restock_cap={"rice": 7}))

    def test_bounds_protect_a_positive_live_margin_and_the_food_floor(self):
        self.assertEqual(policy_ranges.errors(self.before), [])
        self.assertEqual(self.before["food_expiry_hours"], 8)
        self.assertEqual(policy_ranges.errors(dict(self.before, food_expiry_hours=0)), [])
        for key, unsafe in (("food_floor_multiple", 1.029), ("food_floor_add", 299),
                            ("regular_margin", -1), ("trial_margin", 0), ("purchase_margin", False),
                            ("goods_clear_after_days", 7), ("goods_clear_daily_drop", .13), ("goods_clear_min_fraction", .39),
                            ("price_stat", "max"), ("quote_cooldown_s", float("inf")),
                            ("food_expiry_hours", -1), ("food_expiry_hours", 9),
                            ("food_expiry_hours", True), ("food_floor_exception", "clearC")):
            self.assertTrue(policy_ranges.errors(dict(self.before, **{key: unsafe})), key)

    def test_only_threshold_edits_are_accepted(self):
        output = self.root / "proposal.json"
        reason = "The trial price check needs a larger margin."
        policy_store.write(output, {"set": {"trial_margin": 450}, "reason": reason})
        self.assertEqual(policy_store.proposal(output, self.before), (self.after, reason))
        policy_store.write(output, {"set": {"restock_cap": {"rice": 12}}, "reason": reason})
        with self.assertRaises(ValueError):
            policy_store.proposal(output, self.before)
        self.assertEqual(policy_store.read(self.path)["restock_cap"], {"rice": 7})

    def record(self, changes):
        return policy_store.update(self.path, self.meta, self.state, changes, self.before, self.after,
                                   "Observed lower realized trial margin.", self.now, "test", 200000)

    def test_write_audit_recovery_and_rollback_preserve_shop_policy(self):
        changes = []
        decision = self.record(changes)
        new = policy_store.read(self.path)
        self.assertEqual(new["thresholds"], self.after)
        self.assertEqual(new["restock_cap"], {"rice": 7})
        changes[0]["status"] = "pending"  # a crash after replacing the policy file
        policy_store.save_history(self.meta, changes)
        policy_store.recover(self.path, self.meta, self.state, changes)
        self.assertEqual(changes[0]["status"], "watch")
        log = self.state / "decisions.jsonl"
        self.assertEqual([json.loads(line) for line in log.read_text().splitlines()], [decision])
        self.assertEqual(decision["evaluation_at"], self.now + 86400)
        self.assertEqual(scoring.decision_deploy(decision, changes), changes[0])

        policy_store.write(self.path, dict(new, restock_cap={"rice": 9}))
        policy_store.rollback(self.path, self.meta, self.state, changes, changes[0],
                              self.now + 600, ["cash drop"])
        self.assertEqual(policy_store.read(self.path), dict(thresholds=self.before, restock_cap={"rice": 9}))
        policy_store.recover(self.path, self.meta, self.state, changes)
        self.assertEqual(len(log.read_text().splitlines()), 2)

    def test_rollbacks_still_count_toward_shared_daily_cap(self):
        changes = []
        self.record(changes)
        history = [{"ts": self.now - 1}, dict(changes[0], status="rolled_back")]
        result = limits.deployment_policy(None, history, self.now)
        self.assertEqual(result["used"], 2)
        self.assertFalse(result["allowed"])
        self.assertTrue(limits.deployment_policy({"structural_fix": True}, history, self.now)["allowed"])

    def test_policy_only_watchdog_reuses_incident_and_window_checks(self):
        changes = []
        self.record(changes)
        event = [(self.now - 90, "start"), (self.now + 20, "step")]
        sample = dict(ts=self.now + 500, book_ts=self.now + 499,
                      balance=10, stock_cost=200, window_open=True, tools_missing=[])
        with patch.multiple(W, AG=str(self.shop), MD=str(self.meta)), patch.object(W, "kit_events", return_value=event), \
             patch.object(W, "refunds_paid_since", return_value=0), patch.object(W, "restart_with") as restart:
            self.assertIn("deferred", W.watch_policy(sample, [], {}, event))
            self.assertEqual(policy_store.read(self.path)["thresholds"], self.after)
            sample["window_open"] = False
            self.assertTrue(W.watch_policy(sample, [], {}, event)["policy"])
            restart.assert_not_called()
        self.assertEqual(policy_store.read(self.path)["thresholds"], self.before)
        self.assertEqual(W.model_health(event, sample["ts"], self.now, in_place=True)["steps"], 1)
        self.assertEqual(W.model_health(event, sample["ts"], self.now)["steps"], 0)

    def test_policy_releases_wait_for_predecessor_without_extending_the_watch_gate(self):
        entry = {"version": "v1.75", "draft": "draft.json", "requires": {"deployed": "v1.74"}}
        predecessor = {"version": "v1.74", "status": "rolled_back"}
        for deps in ([], [predecessor]):
            self.assertTrue(limits.check_queue(entry, "v1.75", deps, self.now))
        deps = [dict(predecessor, status="watch", check10_ok_at=self.now - 1)]
        self.assertEqual(limits.check_queue(entry, "v1.75", deps, self.now), [])
        self.assertEqual(limits.check_state(deps, self.now, {"open": False, "opens_at": self.now + 3600}), [])

    def test_only_the_queued_owner_floor_fix_can_replace_the_price_reader(self):
        goal = "[정책 값] test"
        entry = {"version": "v1.80", "draft_by": "orca", "structural_fix": True}
        self.assertTrue(limits.policy_release(entry, goal, goal, ["price_rule"]))
        self.assertFalse(limits.policy_release(dict(entry, draft_by="meta-agent"), goal, goal, ["price_rule"]))
        self.assertFalse(limits.policy_release(dict(entry, version="v1.81"), goal, goal, ["price_rule"]))
        self.assertFalse(limits.policy_release(entry, goal, goal + " changed", ["price_rule"]))
        self.assertFalse(limits.policy_release(entry, goal, goal, ["price_rule", "restock"]))

    def test_model_cannot_replace_a_managed_reader(self):
        goal = "[정책 값] test"
        live = {"goal": goal}
        for tool in ("restock", "price_rule"):
            with self.subTest(tool=tool):
                additions = {tool: {"logic": "def run(a, kit): pass", "test": "def test(run, kit): pass"}}
                sources = {tool: dict(logic="def run(a, kit): return 1", test="def test(run, kit): pass",
                                      version=1, permission_yml="version: 1", kit="test")}
                violations = limits.check_content(live, dict(live, _toolsrc=additions), True, sources)
                self.assertIn("policy_tools", {key for key, _ in violations})


if __name__ == "__main__":
    unittest.main()
