"""Offline regression checks for the kit runner, not agent trading tools."""
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "course_support"))
import agent_kit as kit


class RunnerEncodingTests(unittest.TestCase):
    def setUp(self):
        runtime = (ROOT / ".runtime").resolve()
        runtime.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=runtime, prefix="runner-test-")
        self.root = pathlib.Path(self.temp.name).resolve()
        assert self.root.parent == runtime
        self.addCleanup(self.temp.cleanup)
        (self.root / "logs").mkdir()
        self.tool = self.root / "fixture"
        self.tool.mkdir()
        (self.tool / "permission.yml").write_text(
            "name: fixture\npermission:\n  timeout: 10\n", encoding="utf-8")
        (self.tool / "logic.py").write_text(
            "def run(args, kit):\n"
            "    return {'item': '사과 🍎', 'text': args.get('text')}\n",
            encoding="utf-8")
        self.signer = types.SimpleNamespace(url="http://127.0.0.1:1/",
                                            grant=Mock(return_value=None), revoke=Mock(return_value=[]))
        self.toolbox = kit.Toolbox(self.root, {
            "market": "https://example.invalid", "name": "offline-test",
            "tokens": {}, "addresses": {}, "signer": self.signer})

    def run_fixture(self, args=None):
        return self.toolbox.run("fixture", "call", args, d=self.tool)

    def test_korean_and_emoji_survive_real_isolated_subprocess(self):
        result = self.run_fixture({"text": "빠른 거래"})
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["result"], {"item": "사과 🍎", "text": "빠른 거래"})

    def test_missing_output_becomes_failure_instead_of_splitlines_crash(self):
        with patch.object(kit.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, None, None)):
            result = self.run_fixture()
        self.assertFalse(result["ok"])
        self.assertIn("no result", result["error"])

    def test_invalid_utf8_is_rejected_and_payment_evidence_is_kept(self):
        self.signer.grant.return_value = "offline-capability"
        self.signer.revoke.return_value = [{"evidence": "mock-transfer-for-unit-test-only"}]
        with patch.object(kit.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"\xff", b"")):
            result = self.run_fixture()
        self.assertFalse(result["ok"])
        self.assertIn("not valid UTF-8", result["error"])
        self.assertEqual(result["payments_sent"], self.signer.revoke.return_value)
        self.signer.revoke.assert_called_once_with("offline-capability")

    def test_korean_tool_exception_returns_structured_failure(self):
        (self.tool / "logic.py").write_text(
            "def run(args, kit):\n    raise ValueError('재고 없음')\n", encoding="utf-8")
        result = self.run_fixture()
        self.assertFalse(result["ok"])
        self.assertIn("재고 없음", result["error"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
