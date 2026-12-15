"""The one alerted price notice retry keeps all other rollback stops."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cycle import deploy_rules as deploy
import watchdog


class PriceNoticeRetryTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.meta = Path(temporary.name)
        self.draft_path = self.meta / "agent/drafts/agent.v1.105a.json"
        self.draft_path.parent.mkdir(parents=True)
        patch_sources = {name: {"logic": name, "test": name + " test"}
                         for name in deploy.PRICE_NOTICE_RETRY_TOOLS}
        raw = json.dumps({"goal": "goal", "_toolsrc": patch_sources}).encode()
        self.draft_path.write_bytes(raw)
        self.recovery = dict(deploy.PRICE_NOTICE_RETRY, draft_sha256=deploy.sha(raw))
        self.enterContext(patch.object(deploy, "PRICE_NOTICE_RETRY", self.recovery))
        self.rollback = self.recovery["rolled_back_at"]
        self.boot = self.rollback + 3
        self.now = self.boot + 640
        self.entry = {"version": "v1.105a", "draft_by": "orca", "error_fix": True,
                      "tools": deploy.PRICE_NOTICE_RETRY_TOOLS, "fast": True,
                      "draft": "drafts/agent.v1.105a.json", "rollback_recovery": self.recovery,
                      "requires": {"deployed": "v1.104", "check10": "v1.104"}}
        self.restored = {"version": "v1.104", "status": "watch", "ts": self.rollback - 2000,
                         "check10_ok_at": self.boot + 610,
                         "check10": {"ok": True, "model": {"kit_started_at": self.boot}}}
        self.incident = {"version": "v1.105", "status": "rolled_back", "prev": "v1.104",
                         "rolled_back_at": self.rollback, "reason": ["check10: desk errors"],
                         "direct": {name: {"test_run": "passed", "same": True,
                                           **{k: deploy.sha(v.encode()) for k, v in code.items()}}
                                    for name, code in patch_sources.items()}}
        self.incident["check10"] = {
            "ok": False, "alive": True, "forge_ok": True, "book_problem": None,
            "tools_missing": [], "direct_differs": [],
            "protected_tool_hashes": dict.fromkeys(("refund", "refund_check", "restock", "shop_desk"), True),
            "model_judgment": {"reasons": [], "hard_4xx": 0},
            "model_check10_calls": {"successes": 1, "failures": 2, "desk_failures": 2},
            "model": {"kit_started_at": self.rollback - 700}, "model_check10_until": self.rollback - 100,
        }
        self.events = [(self.rollback - 500, "5xx"), (self.rollback - 400, "timeout"),
                       (self.boot, "start"), (self.now - 2, "503")]
        self.events += [(self.now - 20 - i, "step") for i in range(5)]
        self.get_events = self.enterContext(patch.object(watchdog, "kit_events", return_value=self.events))
        self.enterContext(patch.object(watchdog, "alive", return_value=True))
        self.enterContext(patch.object(deploy.time, "time", return_value=self.now))

    def check_fast(self, extra=()):
        return deploy.fast_queue_errors([self.restored, self.incident, *extra], [], self.meta, entry=self.entry)

    def test_exact_retry_with_failure_rate_below_twenty_percent(self):
        self.assertEqual(self.check_fast(), [])
        evidence = deploy.fast_queue_recovery(self.entry, [self.restored, self.incident], self.restored, self.meta)[1]
        self.assertEqual(evidence["recent_model_calls"], {"calls": 6, "desk_failures": 1})
        self.get_events.return_value = self.events[:-1]
        self.assertTrue(self.check_fast(), "one failure in five is exactly 20 percent")

    def test_mismatched_bytes_and_prior_retry_stay_blocked(self):
        self.assertTrue(self.check_fast(({"version": "v1.105a", "status": "rolled_back"},)))
        self.draft_path.write_bytes(self.draft_path.read_bytes() + b" ")
        self.assertTrue(self.check_fast())

    def test_missing_tool_protected_hash_and_other_rollback_stay_blocked(self):
        self.assertTrue(self.check_fast(({"version": "v1.100", "status": "rolled_back",
                                          "rolled_back_at": self.rollback + 1},)))
        check = self.incident["check10"]
        check["tools_missing"] = ["score"]
        self.assertTrue(self.check_fast())
        check["tools_missing"] = []
        check["protected_tool_hashes"]["restock"] = False
        self.assertTrue(self.check_fast())

    def test_other_original_failure_and_stale_check_stay_blocked(self):
        self.get_events.return_value = [(self.rollback - 500, "4xx"), *self.events[1:]]
        self.assertTrue(self.check_fast())
        self.get_events.return_value = self.events
        self.restored["check10_ok_at"] = self.rollback - 1
        self.assertTrue(self.check_fast())
