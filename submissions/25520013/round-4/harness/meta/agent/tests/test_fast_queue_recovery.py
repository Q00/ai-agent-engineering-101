"""The sealed reader recovery authorizes one exact incident and release."""
from pathlib import Path
import tempfile
import unittest

from cycle import deploy_rules as deploy
import limits


class ApprovedRollbackRecovery(unittest.TestCase):
    def test_recovery_only_lifts_the_named_incident_after_a_new_health_check(self):
        provenance = deploy.SEALED_V185_RECOVERY
        incident_at = provenance["rolled_back_at"]
        tools, predecessor, base, after, draft = limits.SEALED_RELEASES["v1.85"]
        entry = {
            "version": "v1.85", "draft_by": "orca", "tools": list(tools), "fast": True,
            "requires": {"deployed": predecessor},
            "owner_approval": {"kind": limits.SEALED_SALES, "reason": "item 68 e1346", "message": "approved",
                               "base_sha256": base, "sha256": after, "draft_sha256": draft},
            "rollback_recovery": provenance,
        }
        restored = {"version": "v1.87", "status": "watch", "ts": incident_at - 2000,
                    "check10_ok_at": incident_at + 720,
                    "check10": {"ok": True, "model": {"kit_started_at": incident_at + 2}}}
        rollback = {"version": "v1.88", "prev": "v1.87", "status": "rolled_back",
                    "rolled_back_at": incident_at,
                    "check10": {"ok": False, "model_judgment": {"desk_failures": 1},
                                "model": {"failures_since_deploy": 1, "http_403_since_deploy": 0}}}
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp)
            self.assertEqual(deploy.fast_queue_errors([restored, rollback], [], meta, entry=entry), [])
            self.assertTrue(deploy.fast_queue_errors([restored, rollback], [], meta))
            self.assertTrue(deploy.fast_queue_errors(
                [restored, rollback], [], meta, entry=dict(entry, version="v1.86")))
            self.assertTrue(deploy.fast_queue_errors(
                [dict(restored, check10_ok_at=incident_at - 1), rollback], [], meta, entry=entry))
            self.assertTrue(deploy.fast_queue_errors(
                [restored, dict(rollback, rolled_back_at=incident_at + 1)], [], meta, entry=entry))
            unexpected = dict(rollback, version="v1.80", rolled_back_at=incident_at + 2)
            self.assertTrue(deploy.fast_queue_errors([restored, rollback, unexpected], [], meta, entry=entry))
            evidence = deploy.fast_queue_recovery(entry, [restored, rollback], restored)[1]
            self.assertEqual(evidence["restored_check10_at"], restored["check10_ok_at"])
