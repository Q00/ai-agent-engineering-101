"""Exercise the actual runner and publisher against disposable versions, never Aquarium."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[2] / "kit"
sys.path.insert(0, str(KIT))
import direct_forge_runtime as direct
import harness_tool_linter as lint
import tool_versions
import readonly_forge_worker as worker


def draft(**fields):
    return dict({"name": "stock_probe", "description": "Read fixture", "permission": {},
                 "logic": "def run(args, kit):\n    return 1\n",
                 "test": "def test(run, kit):\n    assert run({}, kit) == 1\n"}, **fields)


class Gate(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = root = Path(td.name).resolve()
        for d in ["logs", "tools", "inbox"]:
            (root / d).mkdir()
        overrides = patch.multiple(worker, KIT_DIR=KIT, PROJECT=root, INBOX_DIR=root/"inbox",
                                   PUBLISHED_DIR=root/"published", FAILED_DIR=root/"failed",
                                   LOG_FILE=root/"log", STATE_FILE=root/"state")
        overrides.start()
        self.addCleanup(overrides.stop)

    def publish(self, d):
        req = tool_versions.submit_request(self.root / "inbox", d)
        return worker.process_request_file(self.root / "inbox" / (req + ".json"))

    def test_publication_with_real_runner_and_advisory_only(self):
        src = "def run(args, kit):\n try: return 1\n except Exception: return 0\n"
        row = self.publish(draft(logic=src))
        self.assertEqual((row["status"], row["lint"], row["test"]), ("published", "healthy", "passed"))
        self.assertEqual(tool_versions.read_version(self.root / "tools", "stock_probe").bundle_sha,
                         row["bundle_sha"])

    def test_never_execute_or_change_version_on_failed_lint(self):
        old = self.publish(draft())
        with patch.object(worker.subprocess, "run", side_effect=AssertionError("unexpected test")):
            for code in ["def broken(", "open('bad.json','w')", "\n" * 604 + draft()["logic"]]:
                row = self.publish(draft(logic=code))
                self.assertEqual((row["status"], row["test"]), ("failed", "not_run"))
                self.assertIn(row["lint"], ("error", "needs_refactor"))
                self.assertEqual(direct.publish(self.root, draft(logic=code), "fixture")["test"], "failed")
            for bad in [None, {}, {"tool": "stock_probe", "status": "healthy", "feedback": ["x"]}]:
                with patch.object(lint, "lint_tool_source", return_value=bad):
                    self.assertEqual(self.publish(draft())["lint"], "unavailable")
            with patch.object(lint, "lint_tool_source", side_effect=RuntimeError):
                self.assertEqual(self.publish(draft())["lint"], "unavailable")
            with patch.object(worker, "harness_tool_linter", None):
                self.assertEqual(self.publish(draft())["lint"], "unavailable")
        current = tool_versions.read_version(self.root / "tools", "stock_probe")
        self.assertEqual(current.bundle_sha, old["bundle_sha"])

    def test_guard_and_negative_test(self):
        for name in worker.PROTECTED_TOOLS:
            self.assertEqual(self.publish(draft(name=name))["status"], "skipped")
        self.assertEqual(self.publish(draft(permission={"write": ["foo"]}))["status"], "skipped")
        self.assertEqual(self.publish(draft(test="def test(run,kit): assert False"))["test"], "failed")
        with patch.object(worker.subprocess, "run") as run:
            run.return_value.returncode = 0
            run.return_value.stdout = worker.MARK + json.dumps({"ok": True})
            self.assertEqual(self.publish(draft())["reason"], "runner_lint_unconfirmed")
        self.assertFalse((self.root / "tools/.active").exists())

    def test_direct(self):
        self.assertEqual(direct.publish(self.root, draft(), "fixture")["test"], "passed")


if __name__ == "__main__":
    unittest.main(verbosity=2)
