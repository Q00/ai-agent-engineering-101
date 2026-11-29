"""Deployment checks use temporary files/mocks only; no SSH, services or markets."""
import hashlib
import io
import json
import os
from pathlib import Path
import tarfile
import tempfile
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

from deploy_round4 import prepare
from deploy.install_server import allowed_source, unpack, safe_path, unit_text, check_registration, ready, deploy_locked, read_owner, REMOTE
from local_support import ROOT


class DeployTests(unittest.TestCase):
    def setUp(self):
        (ROOT / '.local').mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT / '.local')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_archive_excludes_wallets_credentials_generated_tools_and_live_state(self):
        public = {'agent.json': '{}', 'card.json': '{"name":"살림채움"}',
                  'run_agent.py': '# fixture', 'vendor/SOURCE.json': '{}', 'app/app.js': '// fixture',
                  'strategy/inventory_repairs.json': '[]', 'strategy/checkout_restore.json': '{}'}
        private = ['shop_wallet.key', '.env', '.local/operations-policy.json', '.kit/app.key',
                   'logs/actual.jsonl', 'tools/shop_pay/logic.py', 'state/shop/evidence.json', 'private.json']
        for name, raw in {**public, **{p: 'PRIVATE-FIXTURE-MUST-NOT-UPLOAD' for p in private}}.items():
            path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(raw)
        run, archive, digest, _ = prepare(self.root)
        stage = self.root / 'stage'
        manifest = unpack(archive, digest, stage)
        self.assertEqual(set(manifest['files']), set(public))
        self.assertFalse(any('PRIVATE-FIXTURE' in p.read_text() for p in stage.rglob('*') if p.is_file()))
        self.assertEqual((stage / 'card.json').read_text(), public['card.json'])

    def test_source_symlinks_and_runtime_destinations_are_rejected(self):
        (self.root / 'agent.json').symlink_to(self.root / 'secret')
        (self.root / 'secret').write_text('fixture')
        with self.assertRaises(ValueError): prepare(self.root)
        for name in ('../secret', '/etc/secret', 'tools/pay.py', '.kit/app.key', '.env', 'state/shop/evidence.json'):
            self.assertFalse(allowed_source(name), name)
        with self.assertRaises(ValueError): safe_path(self.root, 'agent.json')

    def test_archive_paths_links_and_digest_tampering_are_rejected(self):
        archive = self.root / 'unsafe.tar.gz'
        for name, link in (('../outside.py', False), ('run_agent.py', True)):
            with tarfile.open(archive, 'w:gz') as bundle:
                member = tarfile.TarInfo(name)
                if link: member.type = tarfile.SYMTYPE; member.linkname = '/etc/passwd'
                bundle.addfile(member, io.BytesIO(b''))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            with self.assertRaises(ValueError): unpack(archive, digest, self.root / 'stage')
        with self.assertRaises(ValueError): unpack(archive, 'wrong', self.root / 'stage')

    def test_service_uses_release_environment_and_keeps_console_access_link_private(self):
        python = self.root / '.local/venvs/release/bin/python'
        text = unit_text(self.root, python, self.root / 'server.env', '/usr/bin:/home/fixture/.local/bin')
        self.assertIn(f'ExecStart="{python}" "{self.root}/deploy/run_service.py" --owner-file', text)
        self.assertNotIn('EnvironmentFile=', text)
        self.assertIn('run --app-tunnel', text)
        self.assertIn('KillMode=control-group', text)
        self.assertIn('/.local/service-console.log', text)
        self.assertNotIn('MARKET_OWNER=', text)
        with self.assertRaises(ValueError): unit_text(self.root, python, self.root / 'bad\npath', '/bin')

    def test_private_owner_parser_rejects_empty_duplicate_and_invalid_values(self):
        path = self.root / 'market.env'
        for raw in ('', 'MARKET_OWNER=""', "MARKET_OWNER=''", 'MARKET_OWNER= # empty',
                    'MARKET_OWNER=one\nMARKET_OWNER=two', 'MARKET_OWNER="unterminated',
                    'MARKET_OWNER="two words"'):
            path.write_text(raw)
            with self.assertRaisesRegex(ValueError, 'nonempty MARKET_OWNER'):
                read_owner(path)
        for raw in ('MARKET_OWNER="fixture-claim"', 'export MARKET_OWNER=fixture-claim',
                    "MARKET_OWNER='fixture-claim' # comment"):
            path.write_text(raw)
            self.assertEqual(read_owner(path), 'fixture-claim')

    def test_service_bootstrap_populates_child_environment_without_printing_claim(self):
        path = self.root / 'market.env'
        path.write_text('MARKET_OWNER="fixture-claim"\n')
        command = [sys.executable, str(ROOT / 'deploy/run_service.py'), '--owner-file', str(path), '--check']
        env = {k: v for k, v in os.environ.items() if k != 'MARKET_OWNER'}
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PASS: private owner loaded into child environment', result.stdout)
        self.assertNotIn('fixture-claim', result.stdout + result.stderr)
        path.write_text('MARKET_OWNER=""\n')
        result = subprocess.run(command, env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('PASS:', result.stdout)

    def test_registration_conflicts_and_missing_wallet_stop_before_join(self):
        check_registration({'round': 4, 'agents': []}, self.root, '살림채움')
        for agent in ({'owner': 'dyishappy', 'name': 'old-shop'},
                      {'owner': 'other', 'name': '살림채움'}, {'owner': 'dyishappy', 'name': '살림채움'}):
            with self.assertRaises(ValueError): check_registration({'round': 4, 'agents': [agent]}, self.root, '살림채움')
        (self.root / 'shop_wallet.key').write_text('fixture-only-not-a-key')
        check_registration({'round': 4, 'agents': [{'owner': 'dyishappy', 'name': '살림채움'}]}, self.root, '살림채움')

    def test_readiness_requires_new_registration_awake_loop_and_public_shop_only_card(self):
        log = self.root / 'logs/agent-kit.log'; log.parent.mkdir()
        text = '[market] shop joined as 살림채움 at https://fixture.invalid, round 4\n[kit] the agent is awake\n'
        log.write_text(text); offset = log.stat().st_size
        with patch('deploy.install_server.systemctl', return_value=Mock(stdout='active')):
            self.assertFalse(ready(self.root, offset, '살림채움'))
            with log.open('a') as stream: stream.write(text)
            with patch('deploy.install_server.urllib.request.urlopen', return_value=io.StringIO(json.dumps({'name': '살림채움', 'roles': ['shop']}))):
                self.assertTrue(ready(self.root, offset, '살림채움'))
            with patch('deploy.install_server.urllib.request.urlopen', return_value=io.StringIO(json.dumps({'name': '살림채움', 'roles': ['shop', 'buyer']}))):
                self.assertFalse(ready(self.root, offset, '살림채움'))

    def test_missing_server_credentials_never_stops_an_existing_service(self):
        source = self.root / 'source'; source.mkdir()
        (source / 'agent.json').write_text('{}')
        run, archive, digest, _ = prepare(source)
        home = self.root / 'home'; root = home / REMOTE
        (root / '.local/incoming' / run).mkdir(parents=True)
        with patch('deploy.install_server.Path.home', return_value=home), patch('deploy.install_server.systemctl') as ctl:
            with self.assertRaisesRegex(ValueError, 'MARKET_OWNER'):
                deploy_locked(root, archive, digest, run)
            ctl.assert_not_called()

    def test_readiness_uses_restarted_process_not_dead_first_tunnel(self):
        log = self.root / 'logs/agent-kit.log'; log.parent.mkdir()
        first = ('[kit] agent_kit v5.1\n'
                 '[market] shop joined as 살림채움 at https://dead.fixture.invalid, round 4\n')
        second = ('[kit] agent_kit v5.1\n'
                  '[market] shop joined as 살림채움 at https://live.fixture.invalid, round 4\n')
        log.write_text(first + second + '[kit] the agent is awake\n')
        def public_card(url, **kwargs):
            if url != 'https://live.fixture.invalid/.well-known/agent-card.json':
                raise OSError('dead tunnel')
            return io.StringIO(json.dumps({'name': '살림채움', 'roles': ['shop']}))
        with patch('deploy.install_server.systemctl', return_value=Mock(stdout='active')), \
             patch('deploy.install_server.urllib.request.urlopen', side_effect=public_card) as fetch:
            self.assertTrue(ready(self.root, 0, '살림채움'))
            self.assertEqual(fetch.call_count, 1)
            # An old awake marker must not certify a new, still-starting process.
            log.write_text(first + '[kit] the agent is awake\n' + second)
            fetch.reset_mock()
            self.assertFalse(ready(self.root, 0, '살림채움'))
            fetch.assert_not_called()
            log.write_text(first + '[kit] the agent is awake\n[kit] agent_kit v5.1\n')
            self.assertFalse(ready(self.root, 0, '살림채움'))
