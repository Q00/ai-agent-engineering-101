"""Layer 1's verdict on a stack of watched deploys (autonomy casebook fix 1, 2026-12-03): when the newest watched
deploy is kept, the older ones still marked watch under it are kept with it; nothing closes while the newest is
still young, and a deferred rollback closes nothing. Pure: judge() is called on lists, no shop, no network.

  /usr/bin/python3 -m unittest -v tests.test_watchdog        (from the agent folder)
"""

import json
import os
import shutil
import tempfile
import time
import unittest
import unittest.mock

from tests.watchdog_fixture import load_watchdog

W = load_watchdog()

T = 1796281455  # v1.54's deploy time


def stack():
    return [
        {"version": "v1.42c", "ts": T - 60000, "status": "kept"},
        {"version": "v1.46", "ts": T - 35000, "status": "rolled_back"},
        {"version": "v1.51", "ts": T - 6370, "status": "watch", "prev": "v1.42c"},
        {"version": "v1.52", "ts": T - 3573, "status": "watch", "prev": "v1.51"},
        {"version": "v1.53", "ts": T - 1440, "status": "watch", "prev": "v1.52"},
        {"version": "v1.54", "ts": T, "status": "watch", "prev": "v1.53"},
    ]


class Isolation(unittest.TestCase):
    def test_refuses_live_paths_and_unmocked_restart_before_io(self):
        watchdog = load_watchdog()
        live_snapshot = os.path.join(watchdog.MD, "snap", "v1.74")
        with self.assertRaisesRegex(AssertionError, "temporary path"):
            watchdog.judge({}, [])
        with tempfile.TemporaryDirectory() as root, unittest.mock.patch.multiple(watchdog, HOME=root, AG=root, MD=root):
            with self.assertRaisesRegex(AssertionError, "temporary path"):
                watchdog.restart_with(live_snapshot)
            with self.assertRaisesRegex(AssertionError, "must mock process launches"):
                watchdog.subprocess.run(["true"])


class Sandbox(unittest.TestCase):
    """Points the watchdog at a throwaway agent and meta folder (it reads agent.json and the manifest in check10)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wd-test-")
        self.saved = (W.AG, W.MD, W.kit_timeouts, W.tool_timeouts)
        W.AG, W.MD = self.tmp + "/agent", self.tmp + "/meta"
        os.makedirs(W.AG + "/tools"); os.makedirs(W.MD)
        json.dump({"goal": GOAL}, open(W.AG + "/agent.json", "w"))
        W.kit_timeouts = lambda p=None: []
        W.tool_timeouts = lambda p=None: []

    def tearDown(self):
        W.AG, W.MD, W.kit_timeouts, W.tool_timeouts = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)


LOGIC = "def run(args, ctx):\n    return {'ok': True}"
GOAL = ("3) restock: 산다. permission은 network [market.ourolabs.ai]\n[restock logic.py, 그대로]\n" + LOGIC
        + "\n[restock test.py, 그대로]\ndef test(run):\n    pass\n")


class Stack(Sandbox):
    def test_kept_top_closes_the_stack(self):
        deps = stack()
        v = W.judge({"ts": T + W.WATCH_S + 60, "tools_missing": []}, deps)
        self.assertEqual(v, {"kept": "v1.54", "closed_under": ["v1.51", "v1.52", "v1.53"]})
        self.assertEqual([d["status"] for d in deps], ["kept", "rolled_back", "kept", "kept", "kept", "kept"])
        self.assertEqual({d.get("kept_with") for d in deps[2:5]}, {"v1.54"})
        self.assertTrue(all("close_basis" in d for d in deps[2:5]))
        self.assertNotIn("kept_with", deps[0])  # an entry kept earlier is left as it was

    def test_young_top_closes_nothing(self):
        deps = stack()
        v = W.judge({"ts": T + 3600, "tools_missing": []}, deps)
        self.assertEqual(v, {"watching": "v1.54", "age_min": 60})
        self.assertEqual([d["status"] for d in deps[2:]], ["watch"] * 4)

    def test_deferred_trigger_closes_nothing(self):
        deps = stack()
        v = W.judge({"ts": T + W.WATCH_S + 60, "tools_missing": ["restock"], "window_open": True}, deps)
        self.assertIn("deferred", v)
        self.assertEqual([d["status"] for d in deps[2:]], ["watch"] * 4)

    def test_single_watch_as_before(self):
        deps = stack()[:3]
        v = W.judge({"ts": deps[-1]["ts"] + W.WATCH_S + 1, "tools_missing": []}, deps)
        self.assertEqual(v, {"kept": "v1.51"})
        self.assertEqual(deps[-1]["status"], "kept")


class Check10(Sandbox):
    """The 10-minute check that lets the next deploy go (owner 2026-12-03)."""

    def dep(self, **k):
        return dict({"version": "v1.55", "ts": T, "status": "watch", "prev": "v1.54", "watch_rules": 2,
                     "direct": {"restock": {}}}, **k)

    def test_passes_when_alive_loaded_and_same(self):
        os.makedirs(W.AG + "/tools/restock"); open(W.AG + "/tools/restock/logic.py", "w").write(LOGIC + "\n")
        deps = [self.dep()]
        W.judge({"ts": T + 300, "alive": True, "tools_missing": []}, deps)
        self.assertNotIn("check10", deps[0])  # too early
        W.judge({"ts": T + 610, "alive": True, "tools_missing": []}, deps)
        self.assertTrue(deps[0]["check10"]["ok"], deps[0]["check10"])
        self.assertEqual(deps[0]["check10_ok_at"], T + 610)

    def test_fails_on_a_changed_install_a_missing_tool_or_a_dead_shop(self):
        os.makedirs(W.AG + "/tools/restock"); open(W.AG + "/tools/restock/logic.py", "w").write(LOGIC + "  # shop's own\n")
        deps = [self.dep()]
        W.judge({"ts": T + 610, "alive": True, "tools_missing": []}, deps)
        self.assertEqual((deps[0]["check10"]["ok"], deps[0]["check10"]["direct_differs"]), (False, ["restock"]))
        self.assertNotIn("check10_ok_at", deps[0])
        open(W.AG + "/tools/restock/logic.py", "w").write(LOGIC)
        W.judge({"ts": T + 700, "alive": True, "tools_missing": ["memo"]}, deps)  # before TOOL_GRACE_S: no tool_load yet
        self.assertFalse(deps[0]["check10"]["ok"])
        W.judge({"ts": T + 800, "alive": False, "tools_missing": []}, deps)
        self.assertFalse(deps[0]["check10"]["ok"])
        W.judge({"ts": T + 900, "alive": True, "tools_missing": []}, deps)  # passes later: recorded then
        self.assertEqual(deps[0]["check10_ok_at"], T + 900)


class TimeoutRise(Sandbox):
    """timeout_rise replaced the goal size cap; entries written before it keep the old rules (v1.54)."""

    def test_rise_rolls_back_a_new_entry(self):
        W.kit_timeouts = lambda p=None: [T - 100, T + 100, T + 200, T + 300]  # 1 before, 3 after
        deps = [{"version": "v1.55", "ts": T, "status": "watch", "prev": "v1.54", "watch_rules": 2, "check10_ok_at": T + 600}]
        v = W.judge({"ts": T + W.WATCH_S + 60, "alive": True, "tools_missing": []}, deps)
        self.assertIn("timeout_rise: model 1->3", " ".join(v["trigger"]))  # no snapshot here, so it stops at the trigger
        self.assertEqual(deps[0]["timeouts"]["model"], (1, 3))
        self.assertEqual(deps[0]["status"], "trigger_no_snapshot")

    def test_small_rise_or_tool_rise(self):
        W.kit_timeouts = lambda p=None: [T - 100, T + 100]  # 1 -> 1
        W.tool_timeouts = lambda p=None: [T + 10]  # 0 -> 1: below TIMEOUT_RISE
        deps = [{"version": "v1.55", "ts": T, "status": "watch", "prev": "v1.54", "watch_rules": 2}]
        self.assertEqual(W.judge({"ts": T + W.WATCH_S + 60, "alive": True, "tools_missing": []}, deps), {"kept": "v1.55"})
        W.tool_timeouts = lambda p=None: [T + 10, T + 20]  # 0 -> 2
        deps = [{"version": "v1.55", "ts": T, "status": "watch", "prev": "v1.54", "watch_rules": 2}]
        v = W.judge({"ts": T + W.WATCH_S + 60, "alive": True, "tools_missing": []}, deps)
        self.assertIn("timeout_rise: tool 0->2", " ".join(v["trigger"]))

    def test_v154_keeps_its_rules(self):
        """The entry being watched now (no watch_rules, hold_until) is judged exactly as before."""
        W.kit_timeouts = lambda p=None: [T + i for i in range(1, 50)]
        deps = stack()
        deps[-1].update(hold_until=T + 21600)
        v = W.judge({"ts": T + W.WATCH_S + 60, "alive": True, "tools_missing": []}, deps)
        self.assertEqual(v, {"kept": "v1.54", "closed_under": ["v1.51", "v1.52", "v1.53"]})
        self.assertNotIn("timeouts", deps[-1])

    def test_kit_log_times(self):
        lt = time.localtime(T)
        base = T - (lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec)  # local midnight of that day
        p = self.tmp + "/kit.log"
        open(p, "w").write("10:00:00 model call failed: Request timed out\n10:05:00 something else\n"
                           "10:06:00 model call failed: rate limit\n10:10:00 model call failed: ReadTimeout\n")
        os.utime(p, (base + 36600, base + 36600))
        self.assertEqual(sorted(self.saved[2](p)), [base + 36000, base + 36600])


class MarketShare(Sandbox):
    def sales(self, before, after, *, error=None, peers=()):
        dep = {"version": "v1.62", "ts": T, "sales_before": before[0], "concurrent_deploys": peers}
        market = [[ts, i < own] for ts, (own, total) in ((T, before), (T + W.WATCH_S, after))
                  for i in range(total)]
        wd = {"market_since": T - W.WATCH_S, "market_checked_at": T + W.WATCH_S,
              "market_settles": market, "settles": [[ts, 0] for ts, own in market if own]}
        reason = W.sales_judgment(dep, wd, T + W.WATCH_S, error)
        return reason, dep["sales_judgment"]

    def test_market_slump_with_flat_share_does_not_roll_back(self):
        reason, report = self.sales((14, 280), (6, 120))
        self.assertIsNone(reason)
        self.assertEqual(report["before"]["share"], report["after"]["share"])

    def test_v162_raw_drop_is_under_two_standard_errors(self):
        reason, report = self.sales((14, 256), (6, 246))
        self.assertIsNone(reason)
        self.assertLess(report["after"]["share"], report["before"]["share"] / 2)
        self.assertLess(report["difference"], 2 * report["difference_se"])

    def test_completed_share_evidence_survives_cache_eviction(self):
        dep = {"version": "v1.62", "ts": T, "sales_before": 14}
        market = [[ts, i < own] for ts, own, total in ((T, 14, 256), (T + W.WATCH_S, 6, 246))
                  for i in range(total)]
        wd = {"market_since": T - W.WATCH_S, "market_checked_at": T + W.WATCH_S,
              "market_settles": market}
        self.assertIsNone(W.sales_judgment(dep, wd, T + W.WATCH_S, None))
        evidence = dep["sales_judgment"]
        self.assertIsNone(W.sales_judgment(dep, {"settles": []}, T + 21600 + 1, None))
        self.assertEqual(dep["sales_judgment"], evidence)
        self.assertEqual(dep["sales_after"], 6)

    def test_large_share_drop_rolls_back(self):
        reason, report = self.sales((80, 400), (10, 400))
        self.assertIn("sales_half: share", reason)
        self.assertTrue(report["triggered"])

    def test_raw_count_fallback_requires_more_than_two_poisson_standard_errors(self):
        reason, report = self.sales((14, 280), (6, 120), error="unavailable")
        self.assertIsNone(reason)
        self.assertEqual(report["method"], "raw_count_fallback")
        self.assertAlmostEqual(report["difference"] / report["difference_se"], 1.79, places=2)
        reason, _ = self.sales((4, 100), (0, 100), error="unavailable")
        self.assertIsNone(reason)  # exactly two standard errors
        reason, _ = self.sales((80, 400), (10, 400), error="unavailable")
        self.assertIn("sales_half: 10 < 0.5 x 80", reason)

    def test_raw_count_fallback_logs_deferral_for_concurrent_deployments(self):
        for ts in (T - 600, T + 600):
            with self.subTest(ts=ts):
                peers = [{"version": "v1.63", "ts": ts}]
                reason, report = self.sales((80, 400), (10, 400), error="unavailable", peers=peers)
                self.assertIsNone(reason)
                self.assertIsNone(report["attribution"]["version"])
                with open(W.MD + "/alerts.jsonl") as alerts:
                    self.assertEqual(json.loads(alerts.readlines()[-1])["sales_judgment"], report)

    def test_readable_ledger_without_market_activity_has_no_share_verdict(self):
        reason, report = self.sales((14, 280), (0, 0))
        self.assertIsNone(reason)
        self.assertIsNone(report["after"]["share"])

    def test_concurrent_transitions_record_operational_target_and_mixed_exposure(self):
        peer = {"version": "v1.63", "ts": T - 600}
        reason, report = self.sales((80, 400), (10, 400), peers=[peer])
        self.assertIn("sales_half", reason)
        self.assertEqual(report["attribution"]["version"], "v1.62")
        peer["ts"] = T + 600
        reason, report = self.sales((80, 400), (10, 400), peers=[peer])
        self.assertIsNone(reason)
        self.assertIsNone(report["attribution"]["version"])
        with open(W.MD + "/alerts.jsonl") as alerts:
            self.assertEqual(json.loads(alerts.readlines()[-1])["sales_judgment"], report)

    def test_settlements_are_cached_once_even_when_an_old_cursor_needs_catchup(self):
        cache = W.MD + "/agent/cache"
        os.makedirs(cache)
        ours = {"seq": 100, "ts": T - 10, "kind": "settle", "data": {"shop": W.OURS_URL}}
        other = {"seq": 101, "ts": T + 2, "kind": "settle", "data": {"shop": "other"}}
        with open(cache + "/ledger_tail.jsonl", "w") as f:
            f.write(json.dumps(ours) + "\n")
        wd = {"cursor": 101, "settles": [[T - 10, 0]]}
        with unittest.mock.patch.object(W, "get", side_effect=[[other], []]) as get:
            W.ledger(wd, T + 10)
            W.ledger(wd, T + 20)
        self.assertEqual([call.args[0] for call in get.call_args_list], ["/api/ledger?after=100", "/api/ledger?after=101"])
        self.assertEqual(wd["settles"], [[T - 10, 0]])
        self.assertEqual(wd["market_settles"], [[T - 10, True], [T + 2, False]])
        self.assertEqual(wd["market_since"], T - 10)
        self.assertEqual(wd["market_checked_at"], T + 20)


class EvalWindow(Sandbox):
    def test_kept_waits_for_the_window_the_deployer_set(self):
        deps = [{"version": "v1.55", "ts": T, "status": "watch", "prev": "v1.54", "watch_rules": 2, "eval_h": 4}]
        self.assertEqual(W.judge({"ts": T + W.WATCH_S + 60, "alive": True, "tools_missing": []}, deps)["watching"], "v1.55")
        self.assertEqual(W.judge({"ts": T + 4 * 3600 + 60, "alive": True, "tools_missing": []}, deps), {"kept": "v1.55"})
        self.assertEqual(W.eval_s({"eval_h": 12}), 6 * 3600)
        self.assertEqual(W.eval_s({"eval_h": 0.2}), 3600)
        self.assertEqual(W.eval_s({}), W.WATCH_S)


if __name__ == "__main__":
    unittest.main(verbosity=2)
