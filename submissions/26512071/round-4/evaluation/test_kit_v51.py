"""v5.1 migration controls: authentic kit, capability-free fixtures, no live run."""
import ast
from contextlib import ExitStack
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[2]
PIN = '48195af332f3a4d35cc8b43782b993483a627bb0'
sys.path[:0] = [str(ROOT), str(REPO/'scripts/round4')]
import agent_kit as kit
import miniapp
import terra_runtime as rt


class KitV51Tests(unittest.TestCase):
    def test_invoked_version_and_exact_official_blobs(self):
        self.assertEqual(Path(kit.__file__).resolve(), REPO/'scripts/round4/agent_kit.py')
        self.assertEqual(kit.KIT_VERSION, 'v5.1')
        for name in ('agent_kit.py', 'cli_model.py', 'maroo.py', 'miniapp.py'):
            rel = 'scripts/round4/'+name
            blob = subprocess.check_output(['git', 'show', PIN+':'+rel], cwd=REPO)
            # Git checkout may translate LF to CRLF. Compare canonical text bytes.
            self.assertEqual((REPO/rel).read_bytes().replace(b'\r\n', b'\n'), blob)

    def test_constructor_extra_context_cannot_select_market_desk(self):
        cfg = json.loads((ROOT/'evaluation/market-desk-migration/agent.before.json').read_text(encoding='utf-8'))
        ctx = {'tokens': {'shop': 'fixture-not-a-key'}, 'signer': None}
        with patch.dict(os.environ, {}, clear=True):
            model = rt.TerraModel(cfg, 'https://fixture.invalid', ctx, key='test-only')
            self.assertEqual((model.base, model.model, model.key), (rt.BASE, rt.MODEL, 'test-only'))
            self.assertFalse(hasattr(model, 'ctx'))
            for base in ('market', 'https://fixture.invalid/llm/v1'):
                with self.assertRaises(ValueError):
                    rt.TerraModel(dict(cfg, llm=dict(cfg['llm'], base=base)), 'https://fixture.invalid', ctx, key='test-only')

    def test_actual_main_startup_roles_and_no_capability_boundaries(self):
        # Continue cmd_run through simulated joins and the real MiniApp construction.
        # No server, tunnel, wallet, signer, real market or loop can start.
        modes = [([], ['shop']), (['--shop-only'], ['shop']),
                 (['--with-buyer'], ['shop', 'buyer']), (['--buyer-only'], ['buyer'])]
        cfg = json.loads((ROOT/'evaluation/market-desk-migration/agent.before.json').read_text(encoding='utf-8'))
        for flags, expected in modes:
            with self.subTest(flags=flags), tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d, ExitStack() as stack:
                root = Path(d)
                (root/'agent.json').write_text(json.dumps(cfg), encoding='utf-8')
                (root/'app').mkdir()
                shutil.copyfile(ROOT/'app/index.html', root/'app/index.html')
                joins, webs, threads = [], [], []
                class NoSigner:
                    url = None
                    def grant(self, *a): raise AssertionError('signing forbidden')
                    def revoke(self, *a): raise AssertionError('signing forbidden')
                class Market:
                    base = 'https://fixture.invalid'
                    token = {'shop': 'fixture', 'buyer': 'fixture'}
                    c = SimpleNamespace(get=lambda *a: SimpleNamespace(json=lambda: {'skills': []}))
                    def join(self, role, *a, **kw):
                        joins.append(role)
                        return {'name': 'fixture', 'round': 4}
                class NoThread:
                    def __init__(self, target, **kw): threads.append(target)
                    def start(self): pass
                def serve(web, *a):
                    webs.append(web)
                    if len(webs) == 2:
                        web.state.page_seen.set()  # no 20-second wait for a human page
                argv = ['kit', 'run', '--dir', str(root), '--market', 'https://fixture.invalid', '--name', 'fixture', '--port', '19940', '--app', '19840']+flags
                for obj, name, value in [(sys, 'argv', argv), (kit.mk, 'LOG_FILE', None),
                        (kit.mk, 'load_key', lambda *a: SimpleNamespace(address='')),
                        (kit.mk, 'ignore_pem', lambda *a: None), (kit.mk, 'Market', lambda *a: Market()),
                        (kit, 'Signer', lambda *a: NoSigner()), (kit, 'serve', serve),
                        (kit.mk, 'wait_card', lambda *a: True), (kit.threading, 'Thread', NoThread),
                        (kit, 'log', lambda *a: None), (rt, 'read_key', lambda: 'test-only')]:
                    stack.enter_context(patch.object(obj, name, value))
                stack.enter_context(patch.object(kit.time, 'sleep', side_effect=KeyboardInterrupt))
                stack.enter_context(patch.object(kit.mk, 'open_tunnel', side_effect=AssertionError('tunnel forbidden')))
                stack.enter_context(patch.object(rt.urllib.request, 'urlopen', side_effect=AssertionError('network forbidden')))
                stack.enter_context(patch.object(kit.subprocess, 'Popen', side_effect=AssertionError('process forbidden')))
                stack.enter_context(rt.installed(kit))
                kit.main()
                self.assertEqual(joins, expected)
                self.assertEqual(len(webs), 2)
                self.assertEqual(len(threads), 1)
                mind = threads[0].__self__
                self.assertIs(type(mind), kit.Mind)
                self.assertIs(type(mind.model), rt.TerraModel)
                self.assertEqual(mind.roles, expected)
                self.assertIn('app_say', mind.app_tools)
                self.assertEqual(mind.toolbox.tools, {})
                self.assertFalse(list(root.glob('*_wallet.key')))
                self.assertFalse((root/'logs/react.jsonl').exists())

    def test_app_say_with_existing_ui_sdk_access_and_page_token(self):
        from preview import PreviewMind
        from starlette.testclient import TestClient
        with tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d:
            root = Path(d); (root/'app').mkdir()
            shutil.copyfile(ROOT/'app/index.html', root/'app/index.html')
            mind = PreviewMind()
            web = miniapp.app(root, mind, SimpleNamespace(tools={}), kit.Event, name='fixture')
            client = TestClient(miniapp.Gate(web, 'fixture-access'))
            self.assertEqual(client.get('/api/state').status_code, 401)
            self.assertEqual(client.get('/?k=fixture-access').status_code, 200)
            client.get('/api/state')
            say = mind.app_tools['app_say'][1]
            self.assertEqual(say({'text': '  ' }), 'app_say needs text')
            self.assertEqual(say({'text': 'fixture first message'}), 'said')
            self.assertIn('wait', say({'text': 'not delivered'}))
            state = client.get('/api/state').json()
            self.assertEqual(state['chat'][0]['text'], 'fixture first message')
            self.assertIs(state['chat'][0]['first'], True)
            self.assertEqual(len(state['chat']), 1)
            self.assertEqual(state['calls'], [])
            self.assertEqual(json.loads((root/'logs/app.jsonl').read_text())['said_first'], 'fixture first message')
            self.assertIn('/miniapp.js', client.get('/').text)
            self.assertEqual(client.get('/miniapp.js').status_code, 200)
            self.assertEqual(client.post('/api/offer', json={'tools': []}).status_code, 403)
            headers = {'x-page-token': web.state.page_token}
            self.assertEqual(client.post('/api/offer', headers=headers, json={'tools': [{'name': 'shopping_brief', 'description': 'input only'}]}).status_code, 200)
            self.assertIn('app_say', mind.app_tools)
            self.assertIn('app_shopping_brief', mind.app_tools)

    def test_mesh_consent_rejection_remains_explicit_and_prevents_call(self):
        import threading
        import time
        from preview import PreviewMind
        from starlette.testclient import TestClient
        # Discovery is injected, not a real target or signed receipt. Only rejection is tested.
        entries = [{'target': {'app_id': 'fixture', 'consent': True},
                    'tool': {'name': 'fixture', 'description': 'OFFLINE consent fixture'}}]
        with tempfile.TemporaryDirectory(dir=ROOT/'evaluation/runs') as d, patch.object(miniapp, 'load_meshkit', return_value=({}, entries)), patch.object(miniapp, 'mesh_call', side_effect=AssertionError('no signed call permitted')) as call:
            mind = PreviewMind()
            web = miniapp.app(Path(d), mind, SimpleNamespace(tools={}), kit.Event)
            client = TestClient(web)
            result = {}
            worker = threading.Thread(target=lambda: result.update(value=mind.app_tools['mesh_fixture'][1]({})))
            worker.start()
            try:
                for _ in range(100):
                    pending = client.get('/api/state').json()['calls']
                    if pending: break
                    time.sleep(.01)
                self.assertTrue(pending)
                self.assertTrue(worker.is_alive(), 'no automatic approval')
                body = {'id': pending[0]['id'], 'result': {'approved': False}}
                self.assertEqual(client.post('/api/answer', json=body).status_code, 403)
                self.assertTrue(worker.is_alive())
                self.assertTrue(client.post('/api/answer', headers={'x-page-token': web.state.page_token}, json=body).json()['ok'])
                worker.join(2)
                self.assertFalse(worker.is_alive())
                self.assertIn('did not approve', result['value'])
                call.assert_not_called()
            finally:
                if worker.is_alive():
                    client.post('/api/answer', headers={'x-page-token': web.state.page_token}, json={'id': pending[0]['id'], 'result': {'approved': False}})
                    worker.join(2)

    def test_offline_regression_runner_never_spawns_live_launcher(self):
        tree = ast.parse((ROOT/'evaluation/run_terra_regressions.py').read_text(encoding='utf-8'))
        commands = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'commands' for t in n.targets))
        self.assertNotIn('--live', ast.unparse(commands), 'offline runner must never call the date-gated real launcher')

    def test_default_check_after_opening_still_never_touches_credentials_or_network(self):
        import launch_round4 as launch
        with patch.object(sys, 'argv', ['launch']), patch.object(rt, 'read_key', side_effect=AssertionError('key forbidden')), patch.object(rt.urllib.request, 'urlopen', side_effect=AssertionError('network forbidden')), patch.object(rt, 'run_official', side_effect=AssertionError('startup forbidden')):
            launch.main()


if __name__ == '__main__': unittest.main()
