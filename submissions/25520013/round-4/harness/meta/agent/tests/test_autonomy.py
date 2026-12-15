"""Offline tests for the opt-in runtime forge rules."""
import json
from pathlib import Path
import tempfile
import unittest

import autonomy
import toolsource


def put_tool(root, name, permission=None):
    folder = root / name
    folder.mkdir(exist_ok=True)
    (folder / "permission.yml").write_text(
        f"name: {name}\npermission:\n" + "\n".join(f"  {k}: {v}" for k, v in (permission or {}).items())
    )
    (folder / "logic.py").write_text("def run(args, kit): return 1\n")
    (folder / "test.py").write_text("def test(run, kit): pass\n")
    (folder / "forge.json").write_text(json.dumps({
        "tool": name, "version": 2, "sha256": toolsource.folder_hashes(folder),
    }))
    return folder


class GuardTest(unittest.TestCase):
    def test_new_tool_can_analyze_with_own_data_directory(self):
        perm = {"network": ["market.ourolabs.ai", "explorer-testnet.maroo.io"], "write": ["data/my_metrics"]}
        self.assertEqual(autonomy.permission_errors("my_metrics", perm, None), [])
        for restricted in (
            {"wallet": ["sign_jwt"]}, {"identity": ["shop"]}, {"exec": True}, {"handles": ["a2a"]},
            {"network": ["other.example"]}, {"write": ["data/policy.json"]},
            {"write": ["data/my_metrics/../prices.json"]},
        ):
            self.assertTrue(autonomy.permission_errors("my_metrics", restricted, None))

    def test_existing_tool_can_keep_only_its_previous_grants(self):
        baseline = {"write": ["card.json"], "identity": ["shop"]}
        self.assertEqual(autonomy.permission_errors("card_writer", baseline, baseline), [])
        self.assertTrue(autonomy.permission_errors("card_writer", {"wallet": ["pay"]}, baseline))
        self.assertTrue(autonomy.permission_errors("card_writer", {"write": ["data/prices.json"]}, baseline))
        self.assertTrue(autonomy.permission_errors("card_writer", {"identity": ["buyer"]}, baseline))

    def test_integrity_checks_respect_the_protected_set(self):
        with tempfile.TemporaryDirectory() as tmp:
            tools = Path(tmp)
            plan = put_tool(tools, "plan", {"write": "[data/plan.json]"})
            files = toolsource.folder_hashes(plan)
            self.assertTrue(autonomy.record_matches(plan))
            (plan / "logic.py").write_text("changed\n")
            self.assertFalse(autonomy.record_matches(plan))
            for name in ("refund", "refund_check", "shop_desk", "restock"):
                self.assertIn(name, autonomy.PROTECTED)
            self.assertNotIn("price_rule", autonomy.PROTECTED)
            self.assertEqual(set(files), {"permission.yml", "logic.py", "test.py"})

    def test_failed_forge_is_not_a_new_installed_grant(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp, "forge.jsonl")
            entries = [
                {"ts": 100, "tool": "pay_helper", "passed": False, "permission": {"wallet": ["pay"]}},
                {"ts": 101, "tool": "pay_helper", "passed": True, "permission": {"wallet": ["sign"]}},
                {"ts": 104, "tool": "stock_metrics", "passed": True, "permission": {"write": ["data/stock_metrics"]}},
            ]
            log.write_text("\n".join(json.dumps(x) for x in entries))
            hits = autonomy.forge_violations(log, {}, 100)
            self.assertEqual(len(hits), 1)
            self.assertIn("pay_helper", hits[0])
            self.assertEqual(autonomy.forge_violations(log, {}, 102), [])


class AutonomyApprovalTest(unittest.TestCase):
    def test_fast_release_binds_goal_patch_and_preceding_health_check(self):
        import limits

        before = "기존 가게 목표"
        after = "[가게 자율성] 새 목표"
        draft = {
            "goal": after, toolsource.PATCH: {"plan": {"logic": "logic", "test": "test"}},
        }
        approval = {
            "kind": "agent_autonomy", "reason": "item 62 12-07 채팅 승인", "message": "승인",
            "base_sha256": toolsource.sha(before.encode()), "sha256": toolsource.sha(after.encode()),
            "draft_sha256": limits.sealed_digest(draft),
        }
        entry = {
            "version": "v1.88", "draft_by": "orca", "draft": "drafts/agent.v1.88.json",
            "tools": ["plan"], "fast": True, "bases": [approval["base_sha256"]],
            "requires": {"deployed": "v1.87", "check10": "v1.87"}, "owner_approval": approval,
        }
        self.assertEqual(limits.queue_owner_approval(entry, ["plan"]), approval)
        self.assertTrue(limits.approval_matches(approval, draft))
        self.assertFalse(limits.approval_matches(approval, dict(draft, goal=after + "변경")))
        self.assertFalse(limits.approval_matches(
            approval, dict(draft, **{toolsource.PATCH: {"plan": {"logic": "logic", "test": "changed"}}}),
        ))
        rice = {"version": "v1.87", "status": "watch"}
        pending = limits.check_queue(entry, "v1.88", [rice], 6000)
        self.assertTrue(any(label == "queue_time" for label, _ in pending), pending)
        rice["check10_ok_at"] = 5900
        self.assertEqual(limits.check_queue(entry, "v1.88", [rice], 6000), [])

    def test_overlap_is_kept_for_the_full_price_experiment(self):
        import scoring

        price = {"version": "v1.87", "status": "kept", "ts": 100,
                 "owner_approval": {"kind": "rice_price_raise", "experiment": {"hours": 24}}}
        release = {"version": "v1.88", "status": "watch", "ts": 10000,
                   "owner_approval": {"kind": "agent_autonomy"}}
        scoring.record_concurrent_deploys([price, release])
        self.assertEqual(price["experiment_window_overlap"][0]["version"], "v1.88")
        self.assertEqual(release["experiment_window_overlap"][0]["version"], "v1.87")
        self.assertEqual(release["experiment_window_overlap"][0]["end"], 86500)


class WatchdogAutonomyTest(unittest.TestCase):
    def setUp(self):
        from tests.watchdog_fixture import isolate_watchdog, load_watchdog
        self.wd = load_watchdog()
        isolate_watchdog(self, self.wd)

    def test_allowed_forge_does_not_fail_healthy_check10(self):
        wd = self.wd
        start = 10000
        now = start + 650
        dep = {"version": "v1.88", "status": "watch", "ts": start, "watch_rules": 5}
        health = wd.model_health([(start, "start"), (start + 5, "step"), (start + 10, "forge")], now, start)
        m = {"ts": now, "alive": True, "tools_missing": [], "book_ts": now - 1,
             "deploy_model_health": health, "deploy_model_judgment": {"reasons": []},
             "autonomy_audit": ({name: True for name in autonomy.PROTECTED}, [])}
        from unittest.mock import patch
        recorded = [(start, "start"), (start + 5, "step"), (start + 10, "forge"),
                    (start + 645, "timeout")]
        m["deploy_model_health"] = wd.model_health(recorded, now, start)
        with patch.object(wd, "kit_events", return_value=recorded):
            result = wd.check10(m, dep, [dep])
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["model_check10_until"], start + 600)
        self.assertEqual(result["model"]["failures_since_deploy"], 0)
        self.assertEqual(result["model_since_deploy"]["failures_since_deploy"], 1)
        recorded[-1] = (start + 590, "timeout")
        m["deploy_model_health"] = wd.model_health(recorded, now, start)
        with patch.object(wd, "kit_events", return_value=recorded):
            inside = wd.check10(m, dep, [dep])
        self.assertTrue(inside["ok"], inside)
        self.assertEqual(inside["model_check10_transient_alerts"], {"timeout": 1})
        self.assertNotIn("model_check10_transient_alerts", result)
        self.assertEqual(result["model"]["forges"], 1)
        self.assertEqual(result["protected_tool_hashes"], {name: True for name in autonomy.PROTECTED})

    def test_check10_records_transient_desk_alerts_with_progress(self):
        from unittest.mock import patch
        wd = self.wd
        start, now = 10000, 10650
        dep = {"version": "v1.88", "status": "watch", "ts": start, "watch_rules": 5}
        steps = [(start, "start"), (start + 50, "step"), (start + 150, "step"),
                 (start + 550, "sleep")]
        failures = [(start + 100, "timeout"), (start + 160, "503")]
        audit = ({name: True for name in autonomy.PROTECTED}, [])
        for name, events, missing, expected in (
            ("three successes, two desk errors", steps + failures, [], True),
            ("exactly half", steps + failures + [(start + 300, "timeout")], [], True),
            ("timeouts without a step", steps[:1] + failures, [], False),
            ("repeated gateway errors", steps + [(start + 100, "502"), (start + 120, "504")], [], False),
            ("two successes, one timeout", steps[:-1] + failures[:1], [], True),
            ("hard 403", steps + [(start + 100, "403")], [], False),
            ("unapproved error kind", steps + [(start + 100, "5xx")], [], False),
            ("missing tool", steps + failures, ["plan"], False),
        ):
            with self.subTest(name=name):
                events = sorted(events)
                m = {"ts": now, "alive": True, "tools_missing": missing, "book_ts": now - 1,
                     "deploy_model_health": wd.model_health(events, now, start),
                     "deploy_model_judgment": wd.deploy_model_judgment(events, [dep], now, start,
                                                                      overload_rollback=False),
                     "autonomy_audit": audit}
                with patch.object(wd, "kit_events", return_value=events):
                    result = wd.check10(m, dep, [dep])
                self.assertEqual(result["ok"], expected, result)
                if expected:
                    from collections import Counter
                    self.assertEqual(result["model_check10_transient_alerts"],
                                     Counter(kind for _,kind in events if kind in ("timeout","503")))
                self.assertEqual(result["model_check10_calls"]["successes"],
                                 sum(kind in wd.MODEL_SUCCESSES for _, kind in events))

    def test_guard_uses_the_rollback_path_after_release_is_kept(self):
        wd = self.wd
        start = 10000
        now = start + 7200
        dep = {"version": "v1.88", "prev": "v1.87", "status": "kept", "ts": start,
               "watch_rules": 5, "check10_ok_at": start + 650}
        health = wd.model_health([(start, "start"), (start + 5, "step")], now, start)
        reasons = ["protected tool hash: restock"]
        m = {"ts": now, "alive": True, "tools_missing": [], "book_ts": now - 1, "window_open": True,
             "deploy_model_health": health, "deploy_model_judgment": {"reasons": []},
             "autonomy_audit": ({"restock": False}, reasons)}
        self.assertEqual(wd.judge(m, [dep]), {"deferred": reasons})
        self.assertEqual(dep["rollback_deferred_at"], now)
        m["window_open"] = False
        self.assertEqual(wd.judge(m, [dep]), {"trigger": reasons, "error": "no snapshot for v1.87"})


class AutonomousReplayTest(unittest.TestCase):
    def test_plan_replay_validates_the_approved_output(self):
        from replay import autonomous_plan_output
        args = {"fixture": {"restock": {"open": True, "opens_at": 120},
                            "refunds_approved": [{"id": "r1"}], "score": {"rank": 2, "cash": 150, "ts": 100}}}
        out = {"due": ["restock", "refund_check", "refund", "book_check"], "supply_open": True, "opens_at": 120,
               "refund_pending": 1, "score": {"rank": 2, "cash": 150, "ts": 100}}
        self.assertTrue(autonomous_plan_output(args, json.dumps(out)))
        self.assertFalse(autonomous_plan_output(args, json.dumps(dict(out, due=["refund_check"]))))
        self.assertFalse(autonomous_plan_output(args, json.dumps(dict(out, opens_at=200))))
