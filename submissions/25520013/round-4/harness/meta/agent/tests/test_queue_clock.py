"""Replay the deployment clock and the automatic queue-only entry point."""
import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cycle
import deploy
from tests.test_deploy_rules import W


def kst(hour, minute, second=0):
    return datetime.datetime(
        2026, 12, 6, hour, minute, second,
        tzinfo=datetime.timezone(datetime.timedelta(hours=9)),
    ).timestamp()


class QueueClock(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.queue = {"entries": [
            {"version": "v1.69", "draft_by": "orca", "error_fix": True,
             "draft": "v1.69.json", "bases": [cycle.sha("live")]},
        ]}
        for name, value in (
            ("LIVE", {}), ("agent.json", {"goal": "live"}),
            ("v1.69.json", {"goal": "next"}), ("queue.json", self.queue),
        ):
            (self.root / name).write_text(json.dumps(value))
        history = [{"ts": kst(3, 0) - 2 * 86400, "mode": "dry",
                    "ok": True, "diagnosis": True}] * cycle.limits.DRY_MIN_CYCLES
        (self.root / "decisions.jsonl").write_text("\n".join(map(json.dumps, history)))

    def ready(self, now, previous, *, open_supply=False, seconds_until_supply=900, seconds_after_close=900):
        (self.root / "deploys.json").write_text(json.dumps([previous]))
        supply = {
            "open": open_supply, "opens_at": now + seconds_until_supply,
            "closes_at": now - seconds_after_close,
        }
        with (patch.multiple(cycle, STATE=str(self.root), MD=str(self.root), AG=str(self.root)),
              patch.object(cycle.time, "time", return_value=now),
              patch.object(cycle, "restock_state", return_value=supply)):
            return cycle.automatic_queue_ready(now)

    def test_v169_uses_watchdog_verdict_at_0420_and_does_not_wait_for_the_model(self):
        last = dict(version="v1.68", status="watch", rebuild=["restock"],
                    restarted_at=kst(2, 10, 44), check10_ok_at=kst(2, 30, 1))
        self.assertFalse(self.ready(kst(2, 30), last))
        self.assertFalse(self.ready(kst(4, 11), last))
        self.assertFalse(self.ready(kst(4, 20), last))
        last.update(status="kept", kept_at=kst(4, 20, 1))
        self.assertTrue(self.ready(kst(4, 21), last))
        with (patch.object(cycle.sys, "argv", ["cycle.py", "--auto-queue"]),
              patch.object(cycle, "STATE", str(self.root)),
              patch.object(cycle, "automatic_queue_ready", return_value=True),
              patch.object(cycle, "run_cycle", return_value=(0, {})) as run):
            self.assertEqual(cycle.main(), 0)
            run.assert_called_once_with(["--auto-queue"], queue_only=True, automatic_queue=True)

    def test_fast_tick_requires_a_clean_watchdog_check_and_stops_after_rollback(self):
        self.queue["entries"][0]["fast"] = True
        (self.root / "queue.json").write_text(json.dumps(self.queue))
        now = kst(2, 32)
        last = dict(version="v1.68", status="watch", evaluation_class="trade",
                    restarted_at=kst(2, 10))
        self.assertFalse(self.ready(now, last))
        last["check10"] = {"ok": False}
        self.assertFalse(self.ready(now, last))
        last.update(check10={"ok": True}, check10_ok_at=kst(2, 30))
        self.assertTrue(self.ready(now, last))
        self.assertFalse(self.ready(now, last, open_supply=True))
        self.assertFalse(self.ready(now, dict(last, rollback_deferred_at=now)))
        self.assertFalse(self.ready(now, dict(last, status="rolled_back", rolled_back_at=now)))
        (self.root / "wd.json").write_text(json.dumps({"health_alerts": ["desk_overload"]}))
        self.assertFalse(self.ready(now, last))

    def test_failed_cycle_verification_blocks_even_after_a_watchdog_pass(self):
        self.queue["entries"][0]["fast"] = True
        (self.root / "queue.json").write_text(json.dumps(self.queue))
        run = self.root / "agent" / "runs" / "20261206-0210"
        run.mkdir(parents=True)
        (run / "verify.json").write_text(json.dumps({"ok": False}))
        last = dict(version="v1.68", status="watch", evaluation_class="trade",
                    restarted_at=kst(2, 10), check10_ok_at=kst(2, 30), meta_run=run.name)
        self.assertFalse(self.ready(kst(2, 32), last))

    def test_owner_approval_enables_fast_strategy_only_for_the_exact_draft(self):
        root = Path(cycle.A)
        entry = next(row for row in json.loads((root / "queue.json").read_bytes())["entries"]
                     if row["version"] == "v1.82")
        draft = json.loads((root / entry["draft"]).read_bytes())
        self.assertFalse(deploy.automatic_queue_fix(dict(entry, fast=False), draft))
        entry["fast"] = True
        self.assertTrue(deploy.automatic_queue_fix(entry, draft))
        self.assertFalse(deploy.automatic_queue_fix(entry, {"goal": draft["goal"]}))
        self.assertEqual(cycle.limits.deployment_kind(entry), "strategy")
        now = kst(3, 0)
        autonomous = [{"ts": now - 60}, {"ts": now - 30}]
        approved = cycle.limits.deployment_policy(entry, autonomous, now)
        self.assertEqual((approved["owner_fast"], approved["allowed"]), (True, True))
        history = autonomous + [{"ts": now, "deployment_policy": approved}]
        self.assertEqual(cycle.limits.deployment_policy(None, history, now)["used"], 2)

    def test_queue_writer_defaults_fast_only_when_a_required_release_is_registered(self):
        rows = self.queue["entries"]
        rows.extend([
            {"version": "v1.70", "structural_fix": True},
            {"version": "v1.71", "owner_approval": {"kind": "recorded"}},
            {"version": "v1.72", "error_fix": True, "fast": False},
        ])
        with patch.object(cycle, "STATE", str(self.root)):
            cycle.write_queue(self.queue)
            self.assertNotIn("fast", rows[0])
            self.assertNotIn("fast", rows[1])
            self.assertIs(rows[2]["fast"], True)
            self.assertIs(rows[3]["fast"], False)
            rows[0]["draft_at"] = kst(2, 30)
            cycle.write_queue(self.queue)
            self.assertIs(rows[0]["fast"], True)

    def test_supply_window_and_both_margins_still_block_automatic_tick(self):
        now = kst(4, 21)
        last = dict(version="v1.68", status="kept", kept_at=kst(4, 20, 1))
        self.assertFalse(self.ready(now, last, open_supply=True))
        self.assertFalse(self.ready(now, last, seconds_until_supply=89))
        self.assertFalse(self.ready(now, last, seconds_after_close=89))
        self.assertTrue(self.ready(now, last, seconds_until_supply=90, seconds_after_close=90))

    def test_minute_tick_can_reach_a_structural_deadline_before_the_next_tick(self):
        deadline = kst(5, 20, 37)
        now = kst(5, 20, 1)
        previous = dict(version="v1.68", status="watch", evaluation_class="structural",
                        restarted_at=deadline - 3600, check10_ok_at=deadline - 3000)
        (self.root / "deploys.json").write_text(json.dumps([previous]))
        supply = {"open": False, "opens_at": deadline + 100}
        with (patch.multiple(cycle, STATE=str(self.root), MD=str(self.root), AG=str(self.root)),
              patch.object(cycle.time, "time", side_effect=[now, deadline, deadline]),
              patch.object(cycle.time, "sleep") as sleep,
              patch.object(cycle, "restock_state", return_value=supply)):
            self.assertTrue(cycle.automatic_queue_ready(now, wait_for_deadline=True))
            sleep.assert_called_once_with(36)

    def test_strategy_and_an_invalid_owner_approval_are_ineligible(self):
        row = self.queue["entries"][0]
        row["error_fix"] = False
        (self.root / "queue.json").write_text(json.dumps(self.queue))
        last = dict(version="v1.68", status="kept", kept_at=kst(4, 20, 1))
        self.assertFalse(self.ready(kst(4, 21), last))
        row.update(error_fix=True, owner_approval={"kind": "wrong"})
        (self.root / "queue.json").write_text(json.dumps(self.queue))
        self.assertFalse(self.ready(kst(4, 21), last))


class Overlap(unittest.TestCase):
    def test_recorded_drafts_get_the_expected_clock(self):
        root = Path(cycle.A)
        queue = json.loads((root / "queue.json").read_bytes())
        entries = {entry["version"]: entry for entry in queue["entries"]}
        fixed = dict(
            v1_69="standard", v1_70="structural", v1_71="structural",
            v1_72="structural", v1_73="structural", v1_74="trade",
            v1_75="trade", v1_76="trade", v1_77="trade",
            v1_80="trade", v1_78="trade", v1_79="standard",
        )
        previous = "v1.68"
        for release, kind in fixed.items():
            version = release.replace("_", ".")
            entry = entries[version]
            before, after = (json.loads((root / entries[v]["draft"]).read_bytes())["goal"]
                             for v in (previous, version))
            with self.subTest(version=version):
                self.assertEqual(deploy.evaluation_class(entry, entry["tools"], before, after), kind)
            previous = version

    def test_v170_and_v171_admit_the_next_fix_at_one_hour_after_check10(self):
        for version, start in (("v1.70", kst(11, 31)), ("v1.71", kst(12, 31))):
            dep = dict(version=version, status="watch", evaluation_class="structural", restarted_at=start)
            with self.subTest(version=version):
                self.assertEqual(self.blocked(dep, start + 3600), [version])
                dep["check10_ok_at"] = start + 600
                self.assertEqual(self.blocked(dep, start + 3599), [version])
                self.assertEqual(self.blocked(dep, start + 3600), [])
                dep["rollback_deferred_at"] = start + 3500
                self.assertEqual(self.blocked(dep, start + 3600), [version])
                dep.pop("rollback_deferred_at")
                dep["book_judgment_pending"] = {"reason": "stale"}
                self.assertEqual(self.blocked(dep, start + 3600), [version])

    def test_trade_deploys_wait_for_watchdog_even_if_next_tools_differ(self):
        for version in ("v1.75", "v1.76", "v1.77", "v1.80", "v1.78"):
            start = kst(12, 0)
            dep = dict(version=version, status="watch", evaluation_class="trade",
                       restarted_at=start, eval_h=1, check10_ok_at=start + 600)
            with self.subTest(version=version):
                self.assertEqual(W.eval_s(dep), 7200)
                self.assertEqual(self.blocked(dep, start + 7199), [version])
                self.assertEqual(self.blocked(dep, start + 7200), [version])
                dep.update(status="kept", kept_at=start + 7200)
                self.assertEqual(self.blocked(dep, start + 7200), [])

    def test_watchdog_kept_verdict_starts_the_existing_queue_only_runner(self):
        with tempfile.TemporaryDirectory() as root, patch.object(W, "MD", root), \
             patch.object(W.subprocess, "Popen") as launch:
            W.queue_tick_after_keep({"verdict": {"watching": "v1.68"}})
            launch.assert_not_called()
            W.queue_tick_after_keep({"verdict": {"kept": "v1.68"}})
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0][-1], "--auto-queue")

    def test_overlapping_releases_record_both_sides_even_when_unscoped(self):
        older = dict(version="v1.70", status="watch", restarted_at=kst(11, 31))
        newer = dict(version="v1.71", status="watch", restarted_at=kst(12, 31))
        cycle.scoring.record_concurrent_deploys([older, newer])
        self.assertEqual(older["concurrent_deploys"][0]["version"], "v1.71")
        self.assertEqual(newer["concurrent_deploys"][0]["version"], "v1.70")

    @staticmethod
    def blocked(dep, now):
        return list(deploy.evaluation_blockers([dep], {"tools": ["memo"]}, now, automatic=True))
