import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import scoring

from tests.watchdog_fixture import isolate_watchdog, load_watchdog

wd = load_watchdog()

T = 1796364000


class PostDeployHealth(unittest.TestCase):
    def setUp(self):
        isolate_watchdog(self, wd)

    def deploy(self):
        return {"version": "v1.58b", "prev": "v1.57a", "ts": T - 15,
                "restarted_at": T, "watch_rules": 3, "status": "watch"}

    def tick(self, offset=601, events=(), book=None):
        now = T + offset
        return {"ts": now, "alive": True, "tools_missing": [], "window_open": False,
                "book_ts": now - 1 if book is None else book,
                "deploy_model_health": wd.model_health(events, now, T)}

    def test_only_the_latest_start_supplies_model_steps(self):
        events = [(T - 10, "start"), (T - 1, "step"), (T, "start"), (T + 1, "step"),
                  (T + 300, "start")]
        dep = self.deploy()
        result = wd.judge(self.tick(901, events), [dep])
        self.assertEqual(0, dep["check10"]["model"]["steps"])
        self.assertFalse(dep["check10"]["ok"])
        self.assertTrue(any("check10" in reason for reason in result["trigger"]))

    def test_step_after_restart_passes(self):
        dep = self.deploy()
        wd.judge(self.tick(events=[(T, "start"), (T + 5, "step")]), [dep])
        self.assertTrue(dep["check10"]["ok"])
        self.assertEqual(T + 601, dep["check10_ok_at"])

    def test_mixed_failures_straddling_ticks_trigger_rollback(self):
        events = [(T - 20, "403"), (T, "start"), (T + 580, "403"), (T + 590, "failure"),
                  (T + 610, "timeout"), (T + 615, "step")]
        dep = self.deploy()
        dep["check10_ok_at"] = T + 600
        result = wd.judge(self.tick(1200, events), [dep])
        self.assertIn("model failures: 3", result["trigger"][0])

    def test_check10_demands_zero_failures_zero_forges_and_updated_book(self):
        cases = (("403", None), ("failure", None), ("forge", None), (None, T - 1))
        for event, book in cases:
            with self.subTest(event=event, book=book):
                events = [(T, "start"), (T + 5, "step")]
                if event:
                    events.append((T + 10, event))
                check = wd.check10(self.tick(events=events, book=book), self.deploy())
                self.assertFalse(check["ok"])

    def test_old_book_defers_cash_and_keep(self):
        dep = self.deploy()
        dep.update(check10_ok_at=T + 600, value0=1000000)
        tick = self.tick(7201, [(T, "start"), (T + 1, "step")], T + 10)
        tick.update(balance=0, stock_cost=0)
        with patch.object(wd, "timeout_rise", return_value=({}, None)):
            result = wd.judge(tick, [dep])
        self.assertIn("older than 30 minutes", result["judgment_pending"])
        self.assertNotIn("value_drop", tick)
        self.assertEqual("watch", dep["status"])

    def test_parser_counts_403_and_other_failures_without_exposing_body(self):
        path = Path(self.enterContext(tempfile.TemporaryDirectory())) / "kit.log"
        path.write_text(
            "23:59:59 [mind] model call failed: OSError: HTTP 403: not_the_kit\n"
            "00:00:00 [kit] agent_kit v5.3, /tmp/dry\n"
            "00:00:04 [mind] model call failed: rate limit\n"
            "00:00:06 [mind] model call failed: TimeoutError\n"
            "00:00:10 [mind] plan | run\n",
            encoding="utf-8",
        )
        events = wd.kit_events(path)
        self.assertEqual(["403", "start", "failure", "timeout", "step"], [kind for _, kind in events])
        self.assertEqual(1, events[1][0] - events[0][0])


class PostDeployVerdicts(unittest.TestCase):
    def deploy(self, metric):
        return {"version": "v1.58b", "status": "watch", "restarted_at": T,
                "watch_rules": 3, "check": {"at": T + 1800, "value": 10, "op": ">=", "metric": metric}}

    def sample(self, **fields):
        return dict({"ts": T + 1801, "snapshot_ts": T + 1801, "active_version": "v1.58b",
                     "book_ts": T + 1800, "sales_3h": 12, "cash": 12, "window_from": T}, **fields)

    def test_stale_book_defers_then_fresh_book_scores(self):
        dep = self.deploy("cash")
        scoring.fill_deploy_verdicts([dep], [self.sample(book_ts=T - 1)])
        self.assertIn("older than 30 minutes", dep["verdict_pending"]["reason"])
        self.assertNotIn("verdict", dep)
        scoring.fill_deploy_verdicts([dep], [self.sample()])
        self.assertTrue(dep["verdict"]["pass"])
        self.assertNotIn("verdict_pending", dep)

    def test_window_must_exclude_predeploy_calls_and_later_version(self):
        dep = self.deploy("sales_3h")
        scoring.fill_deploy_verdicts([dep], [self.sample(window_from=T - 1)])
        self.assertIn("before the deployment", dep["verdict_pending"]["reason"])
        scoring.fill_deploy_verdicts([dep], [self.sample(active_version="v1.59")])
        self.assertIn("no longer active", dep["verdict_pending"]["reason"])
        scoring.fill_deploy_verdicts([dep], [self.sample()])
        self.assertTrue(dep["verdict"]["pass"])


class GatewayCheck10(unittest.TestCase):
    def setUp(self):
        isolate_watchdog(self, wd)

    def test_exact_gateway_statuses_survive_log_parsing(self):
        path = Path(wd.AG) / "agent-kit.log"
        path.write_text(
            "02:00:00 [kit] agent_kit fixture\n"
            "02:01:00 [mind] model call failed: HTTP 502\n"
            "02:02:00 [mind] model call failed: HTTP Error 503\n"
            "02:03:00 [mind] model call failed: HTTP 504\n"
            "02:04:00 [mind] model call failed: HTTP 500\n"
        )
        self.assertEqual([kind for _, kind in wd.kit_events(str(path))],
                         ["start", "502", "503", "504", "5xx"])

    def test_only_healthy_boots_allow_isolated_gateway_alerts(self):
        dep = {"version": "fixture", "status": "watch", "ts": T, "watch_rules": 5}
        now = T + 600
        goal = wd.toolsource.CLEAN_LAYOUT
        for code in ("502", "503", "504"):
            for cause in ("none", "silence", "code", "hash", "hard 4xx"):
                with self.subTest(code=code, cause=cause):
                    events = [(T, "start"), (T + 30, code)]
                    if cause != "silence":
                        events.extend(((T + 60, "step"), (T + 180, "sleep")))
                    if cause == "hard 4xx":
                        events.append((T + 200, "4xx"))
                    corrupt = ["refund"] if cause == "hash" else []
                    faults = {"look": "TypeError: fixture"} if cause == "code" else {}
                    sample = {"ts": now, "alive": True, "book_ts": now - 1,
                              "autonomy_audit": ({"refund": not corrupt}, corrupt),
                              "deploy_model_health": wd.model_health(events, now, T)}
                    with (patch.object(wd, "kit_events", return_value=events),
                          patch.object(wd, "rd", side_effect=lambda path, default: {"goal": goal}
                                       if path.endswith("/agent.json") else default),
                          patch.object(wd, "managed_program_errors", return_value=faults)):
                        result = wd.check10(sample, dep, [dep])
                    self.assertEqual(result["ok"], cause == "none", result)
                    if cause == "none":
                        self.assertEqual(result["model_check10_transient_alerts"], {code: 1})


class DeclaredSleepHealth(unittest.TestCase):
    def setUp(self):
        isolate_watchdog(self, wd)

    def test_declared_700_seconds_proves_liveness_and_delays_silence_gate(self):
        log = Path(wd.AG) / "agent-kit.log"
        log.write_text("03:28:14 [kit] agent_kit fixture\n03:29:02 [mind] sleeps 700 s: 기다림\n")
        events = wd.kit_events(str(log))
        boot, _ = events[0]
        declared, kind = events[1]
        self.assertEqual(kind, "sleep")
        self.assertEqual(kind.seconds, 700)
        self.assertEqual(wd.model_health(events, boot + 601, boot)["steps"], 1)
        for offset in (600, 700, 819):
            with self.subTest(offset=offset):
                self.assertFalse(wd.deploy_model_judgment(events, [], declared + offset, boot)["reasons"])
        result = wd.deploy_model_judgment(events, [], declared + 820, boot)
        self.assertEqual(result["sleep_until"], declared + 700)
        self.assertTrue(any("declared sleep" in reason for reason in result["reasons"]))
        active = events + [(declared + 710, "step")]
        self.assertFalse(wd.deploy_model_judgment(active, [], declared + 820, boot)["reasons"])

    def test_declared_sleep_does_not_hide_a_hard_call_error(self):
        events = [(T, "start"), (T+10, wd.DeclaredSleep(700)), (T+30, "403")]
        self.assertEqual(wd.deploy_model_judgment(events, [], T+600, T)["hard_4xx"], 1)


class RestoreManagedErrors(unittest.TestCase):
    def setUp(self):
        isolate_watchdog(self, wd)

    def test_bad_release_error_does_not_cascade_into_its_restored_predecessor(self):
        root = Path(wd.AG)
        (root / "logs").mkdir(exist_ok=True)
        (root / "agent.json").write_text(json.dumps({"goal": wd.toolsource.CLEAN_LAYOUT}))
        log = root / "logs/react.jsonl"

        def fault(stamp):
            return json.dumps({"ts": stamp, "action": "buy",
                               "observation": {"ok": False, "trace": "fixture", "error": "TypeError: fixture"}}) + "\n"

        previous = dict(version="previous", prev="older", status="watch", ts=T - 100, watch_rules=5,
                        toolsrc=True, check10_ok_at=T - 50)
        faulty = dict(version="failed", prev="previous", status="rolled_back", ts=T - 20,
                      rolled_back_at=T)
        events = [(T - 20, "start"), (T + 2, "start"), (T + 10, "step")]
        sample = dict(ts=T + 25, alive=True, tools_missing=[], window_open=False, book_ts=T + 20,
                      autonomy_audit=({}, []),
                      deploy_model_health=wd.model_health(events, T + 25, T - 100),
                      deploy_model_judgment={"reasons": []})
        (Path(wd.MD) / "snap/older/tools").mkdir(parents=True)
        with (patch.object(wd, "kit_events", return_value=events),
              patch.object(wd, "restart_with", return_value="fixture"),
              patch.object(wd.toolsource, "visible", return_value={"buy"})):
            log.write_text(fault(T - 1) + fault(T + 1))
            result = wd.judge(sample, [previous, faulty])
            self.assertFalse(result and result.get("rollback"), result)
            log.write_text(log.read_text() + fault(T + 3))
            result = wd.judge(sample, [previous, faulty])
            self.assertEqual(result["rollback"], "previous")
            self.assertIn("managed tool buy: TypeError: fixture", result["why"])
