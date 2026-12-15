"""Offline tests of the patched, pinned Toolbox.run and its registry refresh."""

import ast
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from policy_fix import apply


STAGING = Path(__file__).resolve().parent
PIN = "df87e545:submissions/25512085/round-4/kit/agent_kit.py"
LEGACY = "c38d8f92cb4485fd261d7fba20716d9f55195a58be8e057866e35ad553a2c21c"
NEW = hashlib.sha256(b"replacement fixture").hexdigest()
MARK = "TEST_RESULT:"
CANDIDATE = None
if "--candidate" in sys.argv:
    i = sys.argv.index("--candidate")
    CANDIDATE = Path(sys.argv.pop(i + 1))
    sys.argv.pop(i)


def fixture_snapshot(bundle_sha, version):
    files = {"permission.yml": b"fixture", "logic.py": str(version).encode("ascii")}
    return SimpleNamespace(bundle_sha=bundle_sha, version=version, pinned=True,
                           sha=hashlib.sha256(files["logic.py"]).hexdigest(),
                           files=tuple(files.values()), as_bytes=lambda: files)


class SyncPolicyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = subprocess.check_output(["git", "show", PIN], cwd=STAGING).decode("utf-8")
        patched = CANDIDATE.read_text(encoding="utf-8") if CANDIDATE else apply(source)
        compile(patched, PIN, "exec")
        toolbox = next(node for node in ast.parse(patched).body
                       if isinstance(node, ast.ClassDef) and node.name == "Toolbox")
        methods = [node for node in toolbox.body
                   if isinstance(node, ast.FunctionDef) and node.name in {"run", "_refresh"}]
        # Do not import the kit or launch a real worker.
        cls.methods = compile(ast.Module(body=methods, type_ignores=[]), PIN, "exec")

    def setUp(self):
        temp_base = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "Temp" / "opencode"
        temp = tempfile.TemporaryDirectory(prefix="sync-policy-", dir=temp_base if temp_base.is_dir() else None)
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.kit = base / "operator-kit"
        self.kit.mkdir()
        self.root = base / "project"
        self.tools = self.root / "tools"
        self.tools.mkdir(parents=True)
        self.trust = self.kit / "sync_policy_trust.json"
        deployed = CANDIDATE.parent if CANDIDATE else STAGING
        self.trust.write_bytes((deployed / self.trust.name).read_bytes())
        self.policy = self.root / "policy.json"
        self.policy.write_bytes(b"before")
        self.signer = Mock()
        self.signer.grant.return_value = None
        self.worker = Mock(side_effect=self.run_worker)
        self.integrity = Mock()
        self.integrity.current_bytes.side_effect = lambda root, name: (root / name).read_bytes()
        self.read_version = Mock(return_value=fixture_snapshot(LEGACY, 1))
        self.log = Mock()
        self.globals = {
            "HERE": self.kit, "RUNNER": self.kit / "forge_runner.py", "TOOL_TIMEOUT": 60,
            "versions": SimpleNamespace(NAME=re.compile(r"[a-z_]+"), read_version=self.read_version,
                                        digest=lambda b: hashlib.sha256(b).hexdigest()),
            "forge_runner": SimpleNamespace(parse_permission=lambda _: {
                "name": self.tool_name, "version": self.read_version.return_value.version}),
            "integrity": self.integrity, "log": self.log, "MARK": MARK,
            "track_supply_calls": lambda run: run,  # No activity tracker in the fixture.
            "subprocess": SimpleNamespace(run=self.worker, TimeoutExpired=subprocess.TimeoutExpired),
            "base64": base64, "json": json, "os": os, "re": re, "sys": sys, "time": time,
        }
        self.tool_name = "sync_policy"
        exec(self.methods, self.globals)
        toolbox_class = type("Toolbox", (), {name: self.globals[name] for name in ("run", "_refresh")})
        self.box = toolbox_class()
        self.box.root, self.box.dir = self.root, self.tools
        self.box.tools, self.box.warnings, self.box.activation = {}, {}, {}
        self.box.lock, self.box._write_status = threading.RLock(), Mock()
        self.box.ctx = {"signer": self.signer, "tokens": {}, "market": "fixture",
                        "name": "fixture", "addresses": {}}

    def run_worker(self, command, *, input, **kwargs):
        self.policy.write_bytes(base64.b64decode(json.loads(input)["verified_files"]["logic.py"]))
        return SimpleNamespace(stdout=MARK + '{"ok": true, "result": {"ok": true}}')

    def deny(self, message):
        self.worker.reset_mock()
        self.signer.reset_mock()
        self.integrity.reset_mock()
        before = self.policy.read_bytes()
        result = self.box.run("sync_policy", "call")
        self.assertIs(result["ok"], False)
        self.assertEqual(result["error"], message)
        self.signer.grant.assert_not_called()
        self.worker.assert_not_called()
        self.integrity.current_bytes.assert_not_called()
        self.integrity.record_transition.assert_not_called()
        self.assertEqual(self.policy.read_bytes(), before)

    def approve_replacement(self):
        replacement = self.kit / "manifest.next"
        replacement.write_text(json.dumps([NEW]), encoding="utf-8")
        replacement.replace(self.trust)

    def test_operator_can_replace_approved_bundle_without_source_change(self):
        self.assertTrue(self.box.run("sync_policy", "call")["ok"])
        self.integrity.record_transition.assert_called_once_with(
            self.root, "policy.json", b"before", b"1", "sync_policy")
        self.read_version.return_value = fixture_snapshot(NEW, 2)
        self.deny("sync_policy bundle is not approved")
        self.approve_replacement()
        result = self.box.run("sync_policy", "call")
        self.assertTrue(result["ok"])
        self.assertEqual(result["_handler"]["version"], 2)
        self.worker.assert_called_once()
        self.integrity.record_transition.assert_called_once_with(
            self.root, "policy.json", b"1", b"2", "sync_policy")
        self.read_version.return_value = fixture_snapshot(LEGACY, 1)
        self.deny("sync_policy bundle is not approved")

    def test_missing_pre_write_bytes_blocks_approved_replacement_before_grant(self):
        self.read_version.return_value = fixture_snapshot(NEW, 2)
        self.approve_replacement()
        self.policy.unlink()
        self.integrity.current_bytes.side_effect = None
        self.integrity.current_bytes.return_value = None
        result = self.box.run("sync_policy", "call")
        self.assertIs(result["ok"], False)
        self.assertEqual(result["error"], "sync_policy pre-write policy bytes unavailable")
        self.integrity.current_bytes.assert_called_once_with(self.root, "policy.json")
        self.signer.grant.assert_not_called()
        self.worker.assert_not_called()
        self.integrity.record_transition.assert_not_called()
        self.assertFalse(self.policy.exists())
        self.log.assert_called_once_with("[integrity] sync_policy pre-write policy bytes unavailable; worker not started")

    def assert_post_write_failure(self, result, problem):
        diagnostic = f"sync_policy {problem}; policy may already have changed; do not retry automatically"
        self.assertIs(result["ok"], False)
        self.assertIs(result["retryable"], False)
        self.assertIs(result["policy_may_have_changed"], True)
        self.assertEqual(result["error"], diagnostic)
        self.assertNotIn("result", result)
        self.assertEqual(result["_handler"]["version"], 2)
        self.assertEqual(self.policy.read_bytes(), b"2")
        self.worker.assert_called_once()
        self.log.assert_called_once_with(f"[integrity] {diagnostic}")

    def test_missing_post_write_bytes_is_not_success_or_retryable(self):
        self.read_version.return_value = fixture_snapshot(NEW, 2)
        self.approve_replacement()
        self.integrity.current_bytes.side_effect = [b"before", None]
        result = self.box.run("sync_policy", "call")
        self.assert_post_write_failure(result, "post-write policy bytes unavailable")
        self.integrity.record_transition.assert_not_called()

    def test_transition_error_is_not_success_or_retryable(self):
        self.read_version.return_value = fixture_snapshot(NEW, 2)
        self.approve_replacement()
        self.integrity.record_transition.side_effect = OSError("internal journal path")
        result = self.box.run("sync_policy", "call")
        self.assert_post_write_failure(result, "transition could not be recorded")
        self.integrity.record_transition.assert_called_once_with(
            self.root, "policy.json", b"before", b"2", "sync_policy")

    def test_corrupt_bundle_does_not_use_retained_snapshot(self):
        self.assertTrue(self.box.run("sync_policy", "call")["ok"])
        self.read_version.side_effect = ValueError("internal fixture path")
        self.deny("sync_policy bundle verification failed")
        self.assertEqual(self.box.tools["sync_policy"]["snapshot"].bundle_sha, LEGACY)
        self.log.assert_called_once_with("[forge] sync_policy: keeping previous (invalid_bundle)")

    def test_bundle_path_resolution_runtime_error_is_a_fixed_diagnostic(self):
        self.read_version.side_effect = RuntimeError("internal fixture path: symlink loop")
        self.deny("sync_policy bundle verification failed")

    def test_missing_manifest_never_falls_back_to_project_or_tools(self):
        self.trust.unlink()
        for directory in (self.root, self.tools):
            (directory / self.trust.name).write_text(json.dumps([LEGACY]), encoding="utf-8")
        self.deny("sync_policy trust manifest is unavailable")

    def test_kit_inside_project_is_not_a_trust_boundary(self):
        self.globals["HERE"] = self.root
        (self.root / self.trust.name).write_bytes(self.trust.read_bytes())
        self.deny("sync_policy trust location is not allowed")

    def test_hardlinked_manifest_is_not_a_trust_boundary(self):
        try:
            os.link(self.trust, self.tools / self.trust.name)
        except (NotImplementedError, OSError) as exc:
            self.skipTest(f"fixture filesystem lacks hard links: {type(exc).__name__}")
        self.deny("sync_policy trust location is not allowed")

    def test_corrupt_manifest_never_even_uses_a_valid_entry(self):
        for contents in (b'["internal fixture path"', b"\xff", b" " * 16385, b"[]",
                         json.dumps([LEGACY, "broken"]).encode(),
                         json.dumps([LEGACY, LEGACY]).encode()):
            with self.subTest(contents=contents[:16]):
                self.trust.write_bytes(contents)
                self.deny("sync_policy trust manifest is invalid")

    def test_other_tools_do_not_require_sync_policy_approval(self):
        self.trust.unlink()
        self.tool_name = "other"
        self.assertTrue(self.box.run("other", "call")["ok"])
        self.worker.assert_called_once()
        self.integrity.record_transition.assert_not_called()


if __name__ == "__main__":
    unittest.main()
