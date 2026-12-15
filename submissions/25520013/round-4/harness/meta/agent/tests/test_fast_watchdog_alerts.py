"""Check which existing watchdog alerts may remain during a healthy fast deploy."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cycle
from cycle import deploy_rules as deploy
import watchdog


class FastWatchdogAlerts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.meta = Path(tmp.name)
        (self.meta / "agent").mkdir()
        (self.meta / "agent" / "draft.json").write_text(json.dumps({"goal": "approved fix"}))
        self.entry = {"version": "v1.100", "draft": "draft.json", "draft_by": "orca",
                      "fast": True, "error_fix": True, "tools": ["forum_watch"]}
        self.deps = [{"version": "v1.99a", "status": "watch", "restarted_at": 1000,
                      "check10_ok_at": 1600, "check10": {"ok": True}}]
        self.events = [(1300, "start"), (1500, "step"), (1900, "sleep"), (1999, "step")]
        self.alerts = {"health_alerts": ["desk_overload"], "timeout_alert_key": "outside-deploy"}

    def verdict(self, alerts=None, *, events=None, alive=True, entry=None, deps=None):
        record = self.alerts if alerts is None else alerts
        (self.meta / "wd.json").write_text(json.dumps(record))
        with (patch.object(deploy.time, "time", return_value=2000),
              patch.object(watchdog, "kit_events", return_value=self.events if events is None else events),
              patch.object(watchdog, "alive", return_value=alive)):
            result = deploy.fast_queue_errors(self.deps if deps is None else deps, [], self.meta,
                                             entry=self.entry if entry is None else entry)
        self.assertEqual(json.loads((self.meta / "wd.json").read_text()), record)
        return result

    def test_only_healthy_fast_releases_may_proceed_with_either_model_alert(self):
        for alerts in (self.alerts, {"health_alerts": ["desk_overload"]},
                       {"timeout_alert_key": "outside-deploy"}):
            with self.subTest(alerts=alerts):
                self.assertEqual(self.verdict(alerts), [])
                self.assertTrue(self.verdict(alerts, entry=dict(self.entry, fast=False)))
                self.assertTrue(self.verdict(alerts, entry=dict(self.entry, error_fix=False)))
                self.assertTrue(deploy.queue_watchdog_alert_errors(self.meta))

    def test_live_health_is_required_and_other_alerts_still_stop_fast(self):
        self.assertTrue(self.verdict(events=[], alive=True))
        self.assertTrue(self.verdict(alive=False))
        self.assertEqual(self.verdict(events=self.events[:-1]), [])
        self.assertEqual(self.verdict(events=[(1400, "step"), (1500, "step"),
                                              (1900, "start"), (1999, "step")]), [])
        self.assertTrue(self.verdict(events=[(1400, "step"), (1500, "step"),
                                             (1900, "start"), (1999, "sleep")]))
        for kind in ("403", "4xx"):
            self.assertTrue(self.verdict(events=sorted(self.events + [(1700, kind)])))
        self.assertTrue(self.verdict(dict(self.alerts, pin_alert={"restock": "pin mismatch"})))
        self.assertTrue(self.verdict(dict(self.alerts, health_alerts=["desk_overload", "book_stale"])))

    def test_check10_and_rollback_still_stop_fast(self):
        self.assertTrue(self.verdict(deps=[dict(self.deps[0], check10_ok_at=None)]))
        self.assertTrue(self.verdict(deps=[dict(self.deps[0], rollback_deferred_at=1999)]))
        self.assertTrue(self.verdict(deps=self.deps + [
            {"version": "v1.99b", "status": "rolled_back", "rolled_back_at": 1900},
        ]))

    def test_verified_layout_requires_same_boot_and_fresh_full_check(self):
        pins=dict.fromkeys(("restock","shop_desk","refund","refund_check","look","buy","forum"),True)
        model={"kit_started_at":1000}
        record=dict(differs=["published or internal tool names differ"],missing=[],alive=True,ts=1600,
                    protected_tool_hashes=pins, model=model,ok=False)
        check=dict(ok=True,model=model,model_check10_until=1600,tools_missing=[],direct_differs=[],
                   managed_program_errors={},ts=1700,protected_tool_hashes=pins)
        dep=dict(version="v1.278",meta_run="20261212-1230",check10=check,check10_ok_at=1700)
        book=self.meta/"data/book.jsonl"
        book.parent.mkdir()
        book.write_text(json.dumps({"ts":1700}))
        with (patch.object(deploy,"AG",str(self.meta)),patch.object(watchdog,"alive",return_value=True),
              patch.object(watchdog,"expected_tools",return_value=["look"]),
              patch.object(watchdog,"loaded_tools",return_value={"look"}),
              patch.object(watchdog,"check10",return_value=check) as verify):
            self.assertTrue(deploy.verified_layout_recheck(dep,record,[dep]))
            for delta in (dict(version="other"),dict(check10_ok_at=None),dict(check10=dict(check,ok=False)),
                          dict(check10=dict(check,model={"kit_started_at":1200}))):
                self.assertFalse(deploy.verified_layout_recheck(dict(dep,**delta),record,[dep]))
            for delta in (dict(missing=["buy"]),dict(differs=["refund"]),dict(alive=False),
                          dict(protected_tool_hashes=dict(pins,refund=False))):
                self.assertFalse(deploy.verified_layout_recheck(dep,dict(record,**delta),[dep]))
            verify.return_value=dict(check,ok=False)
            self.assertFalse(deploy.verified_layout_recheck(dep,record,[dep]))

    def test_premature_failure_only_clears_after_verified_same_launch(self):
        run = "20261208-1605"
        verify = self.meta / "agent" / "runs" / run / "verify.json"
        verify.parent.mkdir(parents=True)
        record = {"ok": False, "model": {"kit_started_at": 1000}}
        healthy = dict(self.deps[0], meta_run=run,
                       check10={"ok": True, "model": {"kit_started_at": 1000}})
        verify.write_text(json.dumps(record))
        os.utime(verify, (1599, 1599))
        self.assertEqual(self.verdict({}, deps=[healthy]), [])
        self.assertTrue(self.verdict({}, deps=[dict(healthy, check10_ok_at=None)]))
        self.assertTrue(self.verdict({}, deps=[
            dict(healthy, check10={"ok": True, "model": {"kit_started_at": 1200}}),
        ]))
        for ts in (1600, 1610):
            with self.subTest(ts=ts):
                verify.write_text(json.dumps(dict(record, ts=ts)))
                self.assertTrue(self.verdict({}, deps=[healthy]))
        verify.write_text(json.dumps(dict(record, ts=1599)))
        self.assertEqual(self.verdict({}, deps=[healthy]), [])

    def test_meta_verifies_only_after_600_seconds_of_the_same_boot(self):
        dep = {"version": "v1.109", "restarted_at": 998, "watch_rules": 5}
        samples = [{"ts": ts} for ts in (1599, 1600, 2199, 2200)]
        boots = [{"kit_started_at": ts} for ts in (1000, 1600, 1600, 1600)]
        result = {"tools_missing": [], "direct_differs": [], "alive": True, "ok": True}
        with (patch.object(cycle.time, "sleep") as sleep,
              patch.object(watchdog, "rd", return_value={}),
              patch.object(watchdog, "measure", side_effect=samples),
              patch.object(watchdog, "kit_events", return_value=[]),
              patch.object(watchdog, "model_health", side_effect=boots),
              patch.object(watchdog, "loaded_tools", return_value=set()),
              patch.object(watchdog, "check10", return_value=result) as check,
              patch.object(watchdog, "timeout_rise", return_value=({}, None)),
              patch.object(cycle, "rd", return_value=[dep])):
            verified = cycle.verify_deploy({"goal": "[관리 도구]"}, [], wait=0, dep=dep)
        self.assertEqual([call.args[0] for call in sleep.call_args_list][1:], [1, 600, 1])
        check.assert_called_once_with({"ts": 2200, "tools_missing": []}, dep, [dep])
        self.assertEqual(verified["ts"], 2200)

    def test_forum_retry_requires_exact_draft_and_a_fresh_healthy_restore(self):
        folder = self.meta / "agent"
        (folder / "drafts").mkdir()
        proposal = {"goal": "verified draft", "_toolsrc": {"forum_post": {"logic": "logic", "test": "test"}}}
        raw = json.dumps(proposal).encode()
        name = "drafts/agent.v1.109a.json"
        (folder / name).write_bytes(raw)
        recovery = dict(deploy.FORUM_ATTRIBUTION_RETRY, rolled_back_at=1640, draft_sha256=deploy.sha(raw))
        request = dict(self.entry, version="v1.109a", draft=name, tools=["forum_post"],
                       requires={"deployed": "v1.107", "check10": "v1.107"}, rollback_recovery=recovery)
        pins = dict.fromkeys(("refund", "refund_check", "shop_desk", "restock"), True)
        verify = folder / "runs" / "20261208-1850" / "verify.json"
        verify.parent.mkdir(parents=True)
        verify.write_text(json.dumps({
            "ts": 1599, "alive": True, "ok": False, "missing": [], "differs": [],
            "protected_tool_hashes": pins, "timeouts": {"tool": [0, 0]},
            "model": {"kit_started_at": 1000, "failures_since_deploy": 4},
        }))
        live = dict(self.deps[0], version="v1.107", status="kept")
        earlier = {"version": "v1.108", "status": "rolled_back", "rolled_back_at": 900}
        failed = dict(earlier, version="v1.109", rolled_back_at=1640, prev="v1.107", meta_run="20261208-1850",
                      reason="meta agent: 10-minute deploy check failed", direct={"forum_post": {
                          "test_run": "passed", "same": True, "logic": deploy.sha(b"logic"), "test": deploy.sha(b"test"),
                      }})
        events = [(1000, "start"), (1200, "503"), (1201, "timeout"), (1202, "503"), (1203, "timeout"),
                  (1650, "start"), (1700, "step"), (1800, "step"), (2000, "step"), (2200, "step")]
        ready = {"ts": 2250}
        valid = {"ok": True, "model": {"kit_started_at": 1650}, "protected_tool_hashes": pins}
        (self.meta / "wd.json").write_text("{}")
        with (patch.object(deploy, "FORUM_ATTRIBUTION_RETRY", recovery),
              patch.object(deploy.time, "time", return_value=2250),
              patch.object(watchdog, "kit_events", return_value=events),
              patch.object(watchdog, "alive", return_value=True),
              patch.object(watchdog, "measure", return_value=ready),
              patch.object(watchdog, "check10", return_value=valid)):
            self.assertEqual(deploy.fast_queue_errors([live, earlier, failed], [], self.meta, entry=request), [])
            self.assertTrue(deploy.fast_queue_errors(
                [live, earlier, failed, dict(failed, version="v1.109a")], [], self.meta, entry=request))
            with patch.object(deploy, "price_notice_retry_calls", return_value={"calls": 5, "desk_failures": 1}):
                self.assertTrue(deploy.fast_queue_errors([live, earlier, failed], [], self.meta, entry=request))
            (folder / name).write_bytes(raw + b"\n")
            self.assertTrue(deploy.fast_queue_errors([live, earlier, failed], [], self.meta, entry=request))
