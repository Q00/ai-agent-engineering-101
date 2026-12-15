"""Offline contract checks: real official MiniApp ASGI, only mind is a stub."""
import json
from pathlib import Path
import re
import unittest
from starlette.testclient import TestClient
from preview import build_app, ROOT, miniapp

class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(build_app())

    def test_config(self):
        cfg = json.loads((ROOT/'agent.json').read_text(encoding='utf-8'))
        self.assertIn('tOKRW', cfg['goal'])
        self.assertEqual(cfg['bootstrap_profile'], 'strategy_bootstrap_v1.json')
        self.assertEqual(cfg['llm'], {'base': 'market'})

    def test_installable_head_and_sdk(self):
        page = self.client.get('/').text
        for fragment in ['viewport-fit=cover', 'manifest', 'theme-color', 'apple-touch-icon', '/miniapp.js', 'miniapp.offer']:
            self.assertIn(fragment, page)
        self.assertEqual(self.client.get('/miniapp.js').status_code, 200)
        self.assertEqual(self.client.get('/manifest.webmanifest').json()['display'], 'standalone')
        self.assertEqual(self.client.get('/apple-touch-icon.png').content[:8], b'\x89PNG\r\n\x1a\n')

    def test_chat_explicit_stub(self):
        result = self.client.post('/api/chat', json={'text':'안녕하세요','user':'offline-test'})
        self.assertEqual(result.status_code, 200)
        self.assertIn('미리보기',result.json()['reply'])
        self.assertEqual(len(self.client.get('/api/state').json()['chat']),2)

    def test_offer_page_token_required(self):
        self.assertEqual(self.client.post('/api/offer',json={'tools':[]}).status_code,403)
        sdk = self.client.get('/miniapp.js').text
        token = self.client.app.state.page_token
        self.assertIn(token, sdk)
        result = self.client.post('/api/offer', headers={'x-page-token':token},json={'tools':[{'name':'shopping_brief','description':'User supplied preferences only'}]})
        self.assertEqual(result.status_code,200)
        self.assertIn('app_shopping_brief',self.client.get('/api/state').json()['app_tools'])

    def test_access_gate(self):
        gated = TestClient(miniapp.Gate(build_app(), 'offline-test-code'))
        self.assertEqual(gated.get('/api/state').status_code,401)
        self.assertEqual(gated.get('/?k=offline-test-code').status_code,200)
        self.assertEqual(gated.get('/api/state').status_code,200)

    def test_page_tool_round_trip(self):
        import threading
        import time
        web = build_app()
        client = TestClient(web)
        token = web.state.page_token
        client.post('/api/offer', headers={'x-page-token': token}, json={'tools': [{'name':'shopping_brief','description':'input only'}]})
        # The official SDK's page-side work is covered by the saved browser smoke.
        # This verifies official server call/answer transport using a controlled answer.
        result = {}
        # Locate the mind via a fresh explicit construction, not private server globals.
        from preview import PreviewMind, agent_kit
        from types import SimpleNamespace
        mind = PreviewMind()
        web = miniapp.app(ROOT, mind, SimpleNamespace(tools={}), agent_kit.Event)
        client = TestClient(web)
        headers = {'x-page-token': web.state.page_token}
        client.post('/api/offer',headers=headers,json={'tools':[{'name':'shopping_brief','description':'input only'}]})
        worker = threading.Thread(target=lambda: result.update(value=mind.app_tools['app_shopping_brief'][1]({})))
        worker.start()
        for _ in range(100):
            calls = client.get('/api/state').json()['calls']
            if calls:
                break
            time.sleep(.01)
        self.assertTrue(calls)
        expected = {'budget_credits':30000,'source':'user-entered','purchase_authorized':False}
        self.assertTrue(client.post('/api/answer',headers=headers,json={'id':calls[0]['id'],'result':expected}).json()['ok'])
        worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(result['value'], expected)

    def test_no_wallet_or_forged_evidence(self):
        # The market is live now: pre-opening 'wallets/tools absent' is obsolete.
        # Preview construction must neither generate nor replace wallet files.
        from preview import PreviewMind
        paths=[ROOT/'shop_wallet.key', ROOT/'buyer_wallet.key']
        before=[(p.exists(),p.stat().st_mtime_ns if p.exists() else None) for p in paths]
        PreviewMind()
        self.assertEqual(before,[(p.exists(),p.stat().st_mtime_ns if p.exists() else None) for p in paths])

if __name__ == '__main__':
    unittest.main(verbosity=2)
