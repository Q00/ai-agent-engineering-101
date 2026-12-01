"""Offline tunnel lifecycle/diagnostic regressions; no public registration."""
import asyncio
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'course_support'))
import market_kit as mk
import agent_kit as kit


class TunnelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / '.runtime', prefix='tunnel-test-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def process(self, text, code=None):
        return types.SimpleNamespace(stdout=io.StringIO(text), poll=Mock(return_value=code))

    def test_transient_failure_retries_and_preserves_both_attempts(self):
        failed = self.process('ERR temporary upstream failure\n', 1)
        live = self.process('https://offline-example.trycloudflare.com\n')
        with patch.object(mk, 'LOG_FILE', self.root/'run.log'), patch.object(mk, 'log'), \
             patch.object(mk.subprocess, 'Popen', side_effect=[failed, live]) as spawn, patch.object(mk, 'stop') as stop:
            process, url = mk.open_tunnel(9999, timeout=0.2)
        self.assertIs(process, live)
        self.assertEqual(url, 'https://offline-example.trycloudflare.com')
        stop.assert_called_once_with(failed)
        self.assertEqual(spawn.call_count, 2)
        self.assertEqual(spawn.call_args.kwargs['encoding'], 'utf-8')
        text = ''.join(p.read_text(encoding='utf-8') for p in (self.root/'setup').glob('*.log'))
        self.assertIn('temporary upstream failure', text)
        self.assertIn(url, text)

    def test_rate_limit_waits_once_then_reports_the_cause(self):
        failures = [self.process('quick tunnel provisioning failed with status 429\n', 1) for _ in range(2)]
        with patch.object(mk, 'LOG_FILE', None), patch.object(mk, 'log'), \
             patch.object(mk.subprocess, 'Popen', side_effect=failures), patch.object(mk, 'stop'), \
             patch.object(mk.time, 'sleep') as sleep:
            with self.assertRaisesRegex(RuntimeError, 'HTTP 429'):
                mk.open_tunnel(9999)
        sleep.assert_called_once_with(60)

    def test_failure_reports_actual_output_and_has_bounded_attempts(self):
        failed = self.process('ERR accountless tunnel request rejected\n', 1)
        with patch.object(mk, 'LOG_FILE', None), patch.object(mk, 'log'), \
             patch.object(mk.subprocess, 'Popen', return_value=failed) as spawn, patch.object(mk, 'stop'):
            with self.assertRaisesRegex(RuntimeError, 'accountless tunnel request rejected'):
                mk.open_tunnel(9999, attempts=1, timeout=0.2)
        self.assertEqual(spawn.call_count, 1)

    def test_exited_process_with_url_is_not_mistaken_for_live_tunnel(self):
        failed = self.process('https://dead-example.trycloudflare.com\nERR terminated\n', 1)
        with patch.object(mk, 'LOG_FILE', None), patch.object(mk, 'log'), \
             patch.object(mk.subprocess, 'Popen', return_value=failed), patch.object(mk, 'stop') as stop:
            with self.assertRaisesRegex(RuntimeError, 'terminated'):
                mk.open_tunnel(9999, attempts=1, timeout=0.2)
        stop.assert_called_once_with(failed)

    def test_interrupt_stops_only_the_started_process(self):
        live = self.process('Waiting for response\n')
        with patch.object(mk, 'LOG_FILE', None), patch.object(mk.subprocess, 'Popen', return_value=live), \
             patch.object(mk.time, 'sleep', side_effect=KeyboardInterrupt), patch.object(mk, 'stop') as stop:
            with self.assertRaises(KeyboardInterrupt):
                mk.open_tunnel(9999)
        stop.assert_called_once_with(live)

    def test_served_card_fills_empty_skills_without_changing_saved_card(self):
        path = self.root/'card.json'
        path.write_text('{"skills": []}', encoding='utf-8')
        before = path.read_bytes()
        toolbox = types.SimpleNamespace(ctx={'tokens': {}, 'addresses': {'shop': 'offline'}})
        app = kit.agent_app(self.root, 'offline-shop', None, toolbox, ['http://127.0.0.1'])
        route = next(r for r in app.routes if r.path == '/.well-known/agent-card.json')
        response = asyncio.run(route.endpoint(None))
        self.assertTrue(json.loads(response.body)['skills'])
        self.assertEqual(path.read_bytes(), before)


if __name__ == '__main__':
    unittest.main(verbosity=2)
