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


    def test_forge_test_writes_are_isolated_from_business_state(self):
        live = self.root / "holds.json"
        live.write_text('{"real_unit":"preserve"}', encoding="utf-8")
        (self.tool / "permission.yml").write_text(
            "name: fixture\npermission:\n  write: [holds.json]\n  timeout: 10\n", encoding="utf-8")
        (self.tool / "test.py").write_text(
            "def test(run, kit):\n"
            "    with open('holds.json', 'w') as f: f.write('test fixture')\n"
            "    assert kit.testing\n", encoding="utf-8")
        result = self.toolbox.run("fixture", "test", d=self.tool)
        self.assertTrue(result["ok"], result)
        self.assertEqual(live.read_text(), '{"real_unit":"preserve"}')
        self.assertFalse(list((self.root / ".runtime").glob("forge-test-*")))

    def test_forge_test_can_import_mock_after_windows_guard(self):
        (self.tool / 'test.py').write_text(
            'def test(run, kit):\n'
            '    from unittest.mock import patch\n'
            '    import time\n'
            '    with patch("time.time", return_value=1): assert time.time()==1\n', encoding='utf-8')
        result = self.toolbox.run('fixture', 'test', d=self.tool)
        self.assertTrue(result['ok'], result)

    def test_archived_tool_can_be_inspected_without_reactivating_it(self):
        archive = self.toolbox.dir / ".deprecated" / "fixture@1"
        archive.mkdir(parents=True)
        for name in ("permission.yml", "logic.py", "test.py"):
            (archive / name).write_text('historical source', encoding="utf-8")
        self.assertEqual(self.toolbox.read("fixture@1")["logic.py"], 'historical source')
        self.assertNotIn("fixture@1", self.toolbox.tools)
        self.assertTrue(self.toolbox.read("../../fixture@1").startswith("error:"))

    def test_operator_acceptance_source_has_a_direct_read_only_entry(self):
        before = set(self.toolbox.tools)
        source = self.toolbox.read('@checkout_contract')['operator_acceptance.py']
        self.assertEqual(source, (kit.HERE / 'checkout_contract.py').read_text(encoding='utf-8'))
        self.assertEqual(set(self.toolbox.tools), before)
        self.assertFalse((self.toolbox.dir / '@checkout_contract').exists())

    def test_failed_forge_test_also_preserves_business_state(self):
        live = self.root / "holds.json"
        live.write_text('original', encoding="utf-8")
        (self.tool / "permission.yml").write_text(
            "name: fixture\npermission:\n  write: [holds.json]\n  timeout: 10\n", encoding="utf-8")
        (self.tool / "test.py").write_text(
            "def test(run, kit):\n"
            "    with open('holds.json', 'w') as f: f.write('test fixture')\n"
            "    raise AssertionError('deliberate test failure')\n", encoding="utf-8")
        result = self.toolbox.run("fixture", "test", d=self.tool)
        self.assertFalse(result["ok"])
        self.assertEqual(live.read_text(), 'original')
        self.assertFalse(list((self.root / ".runtime").glob("forge-test-*")))

    def test_failed_independent_gate_preserves_previous_checkout_version(self):
        self.toolbox.tools['issue_checkout'] = {'dir': self.tool, 'version': 4}
        previous = (self.tool / 'logic.py').read_bytes()
        result = {'ok': False, 'error': 'independent hold check failed'}
        with patch.object(self.toolbox, 'run', side_effect=[{'ok': True}, result]) as checks, patch.object(kit, 'log'):
            out = self.toolbox.forge({'name': 'issue_checkout', 'logic': 'def run(args, kit): pass',
                                      'test': 'def test(run, kit): pass', 'permission': {}})
        self.assertEqual(out['test'], 'failed')
        self.assertEqual([c.args[1] for c in checks.call_args_list], ['test', 'contract'])
        self.assertEqual((self.tool / 'logic.py').read_bytes(), previous)
        self.assertEqual(self.toolbox.tools['issue_checkout']['version'], 4)

    def test_real_checkout_contract_with_official_runner(self):
        result = self.toolbox.run('issue_checkout', 'contract', d=ROOT / 'tools' / 'issue_checkout')
        self.assertTrue(result.get('ok'), result)
        self.assertGreaterEqual(len(result['result']['passed_cases']), 9)
        self.signer.grant.assert_not_called()

    def test_contract_runner_has_no_live_wallet_capability_or_credentials(self):
        self.toolbox.ctx['tokens'] = {'shop': 'offline-do-not-forward'}
        def subprocess_result(cmd, **kwargs):
            import json
            request = json.loads(kwargs['input'])
            self.assertEqual(request['tokens'], {})
            self.assertEqual(request['addresses'], {})
            self.assertIsNone(request['signer'])
            self.assertIsNone(request['cap'])
            self.assertNotEqual(pathlib.Path(request['root']), self.root)
            self.assertEqual(pathlib.Path(kwargs['cwd']), pathlib.Path(request['root']))
            return subprocess.CompletedProcess(cmd, 0, (kit.MARK+'{"ok":true}\n').encode(), b'')
        with patch.object(kit.subprocess, 'run', side_effect=subprocess_result):
            self.assertTrue(self.toolbox.run('fixture', 'contract', d=self.tool)['ok'])
        self.signer.grant.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
