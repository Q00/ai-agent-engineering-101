"""The fast queue uses an actual recovery check on the running kit."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cycle import deploy_rules as deploy
import watchdog


class RestoredFastGate(unittest.TestCase):
    def setUp(self):
        self.meta = self.enterContext(tempfile.TemporaryDirectory())
        self.live = {"version": "v1.100", "status": "kept", "ts": 100,
                     "check10_ok_at": 701}
        self.older = {"version": "v1.101", "status": "rolled_back", "prev": "v1.100",
                      "ts": 800, "rolled_back_at": 1100}
        self.newer = {"version": "v1.102", "status": "rolled_back", "prev": "v1.100",
                      "ts": 1150, "rolled_back_at": 1300}
        self.deploys = [self.live, self.older, self.newer]
        self.boot = 1301
        self.now = 1902
        self.events = [(self.boot, "start"), (self.boot + 90, "step"),
                       (self.boot + 210, "step"), (self.boot + 360, "step")]

    def record(self, *, ok=True):
        check = {"ok": ok, "ts": self.now, "model_check10_until": self.boot + watchdog.CHECK10_S,
                 "model": {"kit_started_at": self.boot}}
        with patch.object(watchdog, "check10", return_value=check) as evaluate:
            sample = {"ts": self.now, "alive": True}
            watchdog.record_restored_check(sample, self.deploys, self.events, self.live)
            self.assertEqual(evaluate.call_args.args[1]["restarted_at"], self.boot)
        self.assertEqual(self.live["recovery_check10"]["rollback_version"], "v1.102")
        self.assertEqual(self.live["check10_ok_at"], 701)

    def blocked(self, more=(), *, alive=True, events=None, policy=()):
        with (patch.object(watchdog, "kit_events", return_value=self.events if events is None else events),
              patch.object(watchdog, "alive", return_value=alive),
              patch.object(deploy.time, "time", return_value=self.now)):
            return deploy.fast_queue_errors(self.deploys + list(more), list(policy), self.meta)

    def test_kept_release_requires_a_recovery_check_for_its_active_boot(self):
        self.assertTrue(self.blocked())
        self.record(ok=False)
        self.assertTrue(self.blocked())
        self.record()
        self.assertEqual([], self.blocked())
        self.assertTrue(self.blocked(alive=False))
        self.assertTrue(self.blocked(events=[(self.boot + 1, "start")]))
        self.live["recovery_check10"]["ts"] = self.boot + watchdog.CHECK10_S - 1
        self.assertTrue(self.blocked())

    def test_recovery_does_not_clear_other_faults_or_pending_alerts(self):
        self.record()
        self.assertEqual([], self.blocked())
        for status in ("aborted", "trigger_no_snapshot", "rollback_pending"):
            with self.subTest(status=status):
                self.assertTrue(self.blocked([{"version": "other", "status": status, "ts": 1250}]))
        self.assertTrue(self.blocked([dict(self.newer, version="v1.103", rolled_back_at=1310)]))
        self.assertTrue(self.blocked(policy=[dict(self.older, version="policy-1")]))
        (Path(self.meta) / "wd.json").write_text('{"health_alerts":["book_stale"]}')
        self.assertTrue(self.blocked())
