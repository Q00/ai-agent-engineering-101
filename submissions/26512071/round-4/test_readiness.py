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
        self.assertIn('credits', cfg['goal'])
        self.assertEqual(cfg['llm']['model'], 'gpt-4.1-mini-2025-04-14')
        self.assertEqual(set(cfg['llm']), {'base', 'model', 'key_env'})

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

    def test_no_wallet_or_forged_evidence(self):
        self.assertFalse((ROOT/'shop_wallet.key').exists())
        self.assertFalse((ROOT/'buyer_wallet.key').exists())
        self.assertFalse((ROOT/'logs'/'forge.jsonl').exists())
        self.assertFalse((ROOT/'logs'/'react.jsonl').exists())
        self.assertEqual(list((ROOT/'tools').glob('*/logic.py')),[])

if __name__ == '__main__':
    unittest.main(verbosity=2)
