import argparse
from datetime import timedelta
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from claude_model import ClaudeModel, MODEL, cli_environment, parse_result
from run_agent import OPEN_AT, market_args, sync_credit_scale


class ModelTests(unittest.TestCase):
    def test_live_scale_updates_signer_and_child_processes_without_guessing(self):
        from types import SimpleNamespace
        import os
        kit = SimpleNamespace(maroo=SimpleNamespace(CREDIT_WEI=999))
        response = Mock()
        with patch('run_agent.httpx.get', return_value=response) as get, patch.dict(os.environ):
            response.json.return_value = {'credit_wei': 7}
            sync_credit_scale(kit, 'https://fixture.invalid')
            get.assert_called_once_with('https://fixture.invalid/api/chain', timeout=10)
            self.assertEqual(kit.maroo.CREDIT_WEI, 7)
            self.assertEqual(os.environ['MAROO_CREDIT_WEI'], '7')
            for invalid in (0, -1, True, '7', None):
                response.json.return_value = {'credit_wei': invalid}
                with self.assertRaises(ValueError):
                    sync_credit_scale(kit, 'https://fixture.invalid')
                self.assertEqual(kit.maroo.CREDIT_WEI, 7)

    def result(self):
        return {"type": "result", "subtype": "success", "is_error": False, "num_turns": 1,
                "permission_denials": [], "modelUsage": {MODEL: {"outputTokens": 10, "canonicalModel": MODEL}},
                "result": json.dumps({"thought": "fixture", "action": "sleep", "args": {"seconds": 30}})}

    def test_decision_and_fenced_json(self):
        result = self.result()
        self.assertEqual(json.loads(parse_result(json.dumps(result)))["action"], "sleep")

    def test_commentary_before_single_json_is_accepted_without_weakening_single_action(self):
        result = self.result()
        action = result['result']
        for text in ('Forging the tool now.\n\n' + action,
                     'Rebuilding the tool.\n\n```json\n' + action + '\n```'):
            self.assertEqual(json.loads(parse_result(json.dumps(dict(result, result=text))))['action'], 'sleep')
        for text in (action + '\n' + action, '[' + action + ']',
                     action + '\n```json\n' + action + '\n```',
                     '{"thought":"x","action":"sleep","action":"pay","args":{}}',
                     'Broken outer {"args": ' + action):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_result(json.dumps(dict(result, result=text)))

    def test_repeated_cli_failures_back_off_and_do_not_invoke_another_process_during_cooldown(self):
        with tempfile.TemporaryDirectory() as root, patch('claude_model.shutil.which', return_value='claude'):
            model = ClaudeModel({'llm': {'backend': 'claude-cli', 'model': MODEL}}, root=root)
            process = Mock(returncode=0)
            process.communicate.return_value = (json.dumps(dict(self.result(), result='invalid')), '')
            with patch('claude_model.subprocess.Popen', return_value=process) as popen:
                for _ in range(2):
                    with self.assertRaises(ValueError): model.complete([{'role':'user','content':'fixture'}])
                result = json.loads(model.complete([{'role':'user','content':'fixture'}]))
                self.assertEqual(result['action'], 'sleep')
                self.assertEqual(model.health['state'], 'backoff')
                model.complete([{'role':'user','content':'fixture'}])
                self.assertEqual(popen.call_count, 3)
                self.assertIn('Adapter feedback', process.communicate.call_args.args[0])

    def test_refusal_is_preserved_and_timeout_does_not_kill_the_agent_loop(self):
        with tempfile.TemporaryDirectory() as root, patch('claude_model.shutil.which', return_value='claude'):
            model = ClaudeModel({'llm': {'backend': 'claude-cli', 'model': MODEL}}, root=root)
            process = Mock(returncode=1)
            process.communicate.return_value = (json.dumps({'stop_reason':'refusal','is_error':True}), '')
            with patch('claude_model.subprocess.Popen', return_value=process):
                self.assertEqual(json.loads(model.complete([{'role':'user','content':'fixture'}]))['action'], 'sleep')
            self.assertEqual(model.health['reason'], 'model_refusal')
            self.assertIn('Do not bypass', model.feedback)
            model = ClaudeModel({'llm': {'backend': 'claude-cli', 'model': MODEL}}, root=root)
            process = Mock(pid=42)
            process.communicate.side_effect = [subprocess.TimeoutExpired('fixture', 1), ('', '')]
            with patch('claude_model.subprocess.Popen', return_value=process), patch('claude_model.os.killpg'):
                with self.assertRaisesRegex(ValueError, 'timeout'):
                    model.complete([{'role':'user','content':'fixture'}])
        result["result"] = "```json\n" + result["result"] + "\n```"
        self.assertEqual(json.loads(parse_result(json.dumps(result)))["action"], "sleep")

    def test_model_fallback_and_tool_use_fail_closed(self):
        for change in ({"modelUsage": {"haiku": {"outputTokens": 1}}},
                       {"permission_denials": [{"tool": "Bash"}]}, {"num_turns": 2},
                       {"is_error": True}, {"deferred_tool_use": {}},
                       {"result": '{"action":"sleep","args":[]}'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                parse_result(json.dumps(dict(self.result(), **change)))

    def test_transport_disables_cli_tools_and_api_billing(self):
        with patch("claude_model.shutil.which", return_value="/test/claude"):
            model = ClaudeModel({"llm": {"backend": "claude-cli", "model": MODEL}},
                                "https://fixture.invalid", {"tokens": {"shop": "fixture-only"}})
        command = model.command()
        self.assertEqual(command[command.index("--tools") + 1], "")
        self.assertEqual(command[command.index("--max-turns") + 1], "1")
        self.assertIn("--strict-mcp-config", command)
        self.assertNotIn("--dangerously-skip-permissions", command)
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": "test-only", "ANTHROPIC_BASE_URL": "https://invalid.example"}):
            env = cli_environment()
            self.assertNotIn("ANTHROPIC_API_KEY", env)
            self.assertNotIn("ANTHROPIC_BASE_URL", env)

    def test_market_is_gated_until_open_and_uses_only_round4(self):
        args = argparse.Namespace(name="fixture", app_tunnel=False)
        with self.assertRaisesRegex(ValueError, "opens"):
            market_args(args, OPEN_AT - timedelta(seconds=1))
        command = market_args(args, OPEN_AT)
        self.assertIn("https://market.ourolabs.ai", command)
        self.assertTrue(command[command.index("--dir") + 1].endswith("/round-4"))
        self.assertNotIn("--owner", command)
        self.assertNotIn("--with-buyer", command)
        self.assertIn("--shop-only", command)


if __name__ == "__main__":
    unittest.main()
