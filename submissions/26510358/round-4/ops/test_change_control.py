"""A changed owner check establishes a new baseline on the next measured pass."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import change_control as control


def row(sid, kind, status, tool="a2a_handler"):
    return {"id": sid, "kind": kind, "status": status, "tool": tool}


class CriteriaVersionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "ops").mkdir()
        patched = patch.object(control, "R", self.root)
        patched.start()
        self.addCleanup(patched.stop)
        self.now = time.time()

    def snapshot(self, results):
        (self.root / "ops/scenario_check.json").write_text(json.dumps({"results": results}))
        return control.snapshot("a2a_handler", {"logic.py": "# fixture"}, self.now)

    def test_existing_snapshot_only_compares_unchanged_criteria(self):
        d = self.root / "ops/tool_snapshots/a2a_handler/legacy"
        d.mkdir(parents=True)
        (d / "scenarios_before.json").write_text(json.dumps({"B-8:conversation": "pass", "A-12:audit": "pass"}))
        results = [row("B-8", "conversation", "fail"), row("A-12", "audit", "fail")]
        control.stamp_criteria(results)
        self.assertEqual(control.regressions(results, self.now)[0]["broke"], ["A-12:audit"])

    def test_snapshot_of_stale_measurement_does_not_acquire_new_version(self):
        d = self.snapshot([row("B-8", "audit", "pass")])
        self.assertEqual(json.loads((d / "scenarios_before.json").read_text()), {"B-8:audit": "pass"})
        now_failed = [row("B-8", "audit", "fail")]
        control.stamp_criteria(now_failed)
        self.assertEqual(control.regressions(now_failed, self.now), [])

    def test_pass_to_fail_on_same_revision_still_blocks(self):
        passed = [row("B-8", "conversation", "pass")]
        control.stamp_criteria(passed)
        self.snapshot(passed)
        self.assertEqual(control.regressions([{**passed[0], "status": "skip"}], self.now), [])
        self.assertEqual(control.regressions([{**passed[0], "status": "fail", "tool": "harness"}], self.now), [])
        reg = control.regressions([{**passed[0], "status": "fail"}], self.now)
        self.assertEqual(reg[0]["broke"], ["B-8:conversation@2"])

    def test_card_drift_never_rolls_back_but_fixture_regression_does(self):
        d = self.root / "ops/tool_snapshots/card_writer/before"
        d.mkdir(parents=True)
        (d / "scenarios_before.json").write_text(json.dumps({"G-5:contract@2": "pass", "G-5:replay": "pass"}))
        drift = row("G-5", "contract", "fail", tool="card_writer")
        replay = row("G-5", "replay", "pass", tool="card_writer")
        control.stamp_criteria([drift])
        self.assertEqual(control.regressions([drift, replay], self.now), [])
        replay["status"] = "fail"
        self.assertEqual(control.regressions([drift, replay], self.now)[0]["broke"], ["G-5:replay"])

    def test_retry_time_uses_same_window_attempts_and_s1_exception_as_forge_gate(self):
        now = control.CONTROL_START + 3 * control.FORGE_WINDOW
        (self.root / "logs").mkdir()
        attempts = [{"tool": "writer", "ts": now - age, "passed": ok}
                    for age, ok in [(1000, True), (300, False), (200, True), (control.FORGE_WINDOW + 1, True)]]
        attempts.append({"tool": "pricer", "ts": now})
        (self.root / "logs/forge.jsonl").write_text("\n".join(map(json.dumps, attempts)))
        report = self.root / "ops/scenario_check.json"
        report.write_text(json.dumps({"results": []}))
        retry = now - 300 + control.FORGE_WINDOW + 1
        self.assertEqual(control.forge_retry_times(attempts, [], now), {"writer": retry})
        self.assertIn("Blocked", control.forge_gate("writer", "writer", retry - 1))
        self.assertIsNone(control.forge_gate("writer", "writer", retry))
        urgent = [{"tool": "writer", "status": "fail", "sev": 1}]
        report.write_text(json.dumps({"results": urgent}))
        self.assertEqual(control.forge_retry_times(attempts, urgent, now), {})
        self.assertIsNone(control.forge_gate("writer", "writer", now))
        early = [{"tool": "x", "ts": control.CONTROL_START - 1}, {"tool": "x", "ts": control.CONTROL_START}]
        self.assertEqual(control.forge_retry_times(early, [], control.CONTROL_START), {})


if __name__ == "__main__":
    unittest.main()
