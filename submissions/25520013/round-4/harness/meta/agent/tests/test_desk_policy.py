"""Regression tests for deployment-specific model-desk judgment."""
import unittest

from tests.watchdog_fixture import isolate_watchdog, load_watchdog

wd = load_watchdog()
T = 1796364000


class DeskPolicy(unittest.TestCase):
    def setUp(self):
        isolate_watchdog(self, wd)

    def deployment(self):
        return {"version": "v1.58b", "prev": "v1.57a", "ts": T, "restarted_at": T,
                "watch_rules": 4, "status": "watch"}

    def tick(self, events, age):
        now = T + age
        return {"ts": now, "alive": True, "window_open": False, "book_ts": now - 1,
                "deploy_model_health": wd.model_health(events, now, T),
                "deploy_model_judgment": wd.deploy_model_judgment(events, [], now, T)}

    def test_three_503s_allow_check_if_steps_continue(self):
        dep = self.deployment()
        events = [(T, 'start'), (T + 50, 'step'), (T + 500, '503'), (T + 550, '503'),
                  (T + 585, '503'), (T + 590, 'step')]
        m = self.tick(events, 600)
        result = wd.judge(m, [dep])
        self.assertEqual("v1.58b", result["watching"])
        self.assertTrue(dep["check10"]["ok"])
        self.assertEqual(3, dep["check10"]["model_judgment"]["desk_failures"])

    def test_403_and_other_4xx_rollback_without_waiting_ten_minutes(self):
        for kind in ("403", "4xx"):
            with self.subTest(kind=kind):
                events = [(T, 'start'), (T + 5, 'step'), (T + 10, kind)]
                result = wd.judge(self.tick(events, 12), [self.deployment()])
                self.assertIn("HTTP 4xx except 429", result["trigger"][0])

    def test_zero_model_steps_rolls_back_at_ten_minutes(self):
        events = [(T, 'start'), (T + 10, '429'), (T + 590, 'timeout')]
        result = wd.judge(self.tick(events, 600), [self.deployment()])
        self.assertIn("zero successful model steps for 10 minutes", result["trigger"])

    def test_recent_success_prevents_rollback_after_a_historical_gap(self):
        previous = [(T, "start"), (T + 25, "step"), (T + 700, "start"),
                    (T + 810, "step"), (T + 865, "timeout"),
                    (T + 905, "step"), (T + 1060, "sleep")]
        result = wd.deploy_model_judgment(previous, [], T + 1180, T)
        self.assertEqual(120, result["current_gap_s"])
        self.assertEqual([], result["reasons"])

        resumed = [(T, "start"), (T + 25, "step"), (T + 700, "step")]
        result = wd.deploy_model_judgment(resumed, [], T + 705, T)
        self.assertEqual(675, result["max_step_gap_s"])
        self.assertEqual([], result["reasons"])

    def test_sleep_response_counts_as_recent_progress_without_a_tool_step(self):
        events = [(T, "start"), (T + 25, "step"), (T + 130, "sleep")]
        result = wd.deploy_model_judgment(events, [], T + 650, T)
        self.assertEqual(520, result["current_gap_s"])
        self.assertEqual([], result["reasons"])

    def test_zero_model_steps_in_a_completed_run_rolls_back_early(self):
        result = wd.judge(self.tick([(T, 'start'), (T + 10, 'sleep')], 11), [self.deployment()])
        self.assertIn("zero successful model steps in 1 completed run(s)", result["trigger"])

    def test_429_timeouts_and_other_5xx_are_alerts_with_progress(self):
        events = [(T, 'start'), (T + 10, '429'), (T + 11, '503'), (T + 12, 'timeout'),
                  (T + 13, '5xx'), (T + 15, 'step')]
        model = wd.deploy_model_judgment(events, [], T + 600, T)
        self.assertFalse(model["reasons"])
        self.assertEqual(4, model["desk_failures"])

    def test_sustained_excess_requires_v157a_at_the_same_clock_time(self):
        now = T + 1220
        yesterday = T - 86400
        deps = [{"version": "v1.57a", "ts": yesterday - 500},
                {"version": "v1.58b", "ts": T}]
        events = [(yesterday - 500, "start")] + [(yesterday + n, "step") for n in (100, 400, 700, 1000)]
        events += [(yesterday + 120, "503"), (T, "start")]
        for n in (100, 400, 700, 1000):
            events += [(T + n, "step"), (T + n + 6, "503")]
        # Progress with only transient 503s is an alert, even across four buckets.
        transient = wd.deploy_model_judgment(events, deps, now, T)
        self.assertFalse(transient["reasons"])
        self.assertEqual(0.5, transient["desk_20m"]["ratio"])
        # Preserve the historical v4 sustained-failure test with non-transient 5xx.
        events = [(t, "5xx" if t >= T and kind == "503" else kind) for t, kind in events]
        good = wd.deploy_model_judgment(events, deps, now, T)
        self.assertEqual(0.2, good["desk_20m"]["baseline_ratio"])
        self.assertTrue(any("50.0% over 20 min" in reason for reason in good["reasons"]))
        alert_only = wd.deploy_model_judgment(events, deps, now, T, overload_rollback=False)
        self.assertFalse(alert_only["reasons"])
        self.assertEqual(alert_only["desk_20m"], good["desk_20m"])
        no_match = wd.deploy_model_judgment(events, deps[1:], now, T)
        self.assertFalse(no_match["reasons"])
        self.assertIsNone(no_match["desk_20m"]["baseline_ratio"])
        high = sorted(events + [(yesterday + 420, "503")])
        self.assertFalse(wd.deploy_model_judgment(high, deps, now, T)["reasons"])
        spike_only = [(stamp, kind) for stamp, kind in events if stamp != T + 406]
        self.assertFalse(wd.deploy_model_judgment(spike_only, deps, now, T)["reasons"])

    def test_hard_faults_still_raise_when_overload_is_alert_only(self):
        hard = wd.deploy_model_judgment([(T + 30, "403")], [], T + 40, T, overload_rollback=False)
        gaps = wd.deploy_model_judgment([(T + 30, "503")], [], T + 600, T, overload_rollback=False)
        self.assertEqual(1, hard["hard_4xx"])
        self.assertIn("HTTP 4xx", hard["reasons"][0])
        self.assertIn("zero successful model steps for 10 minutes", gaps["reasons"])
