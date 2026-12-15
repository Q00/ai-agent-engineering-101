"""Contract failures discovered in production, replayed with synthetic inputs only."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from local_support import ROOT, offline_context
from tool_recovery import card_contracts, repair_tasks
from tool_safety import ToolSafety
from role_runtime import MultiRoleMind, SharedToolbox
from safety_runner import FakeHTTP
from test_roles import FixtureModel
from test_tool_safety import tool as fixture_tool

def tool(kind):
    args = fixture_tool(kind)
    args["logic"] = args["logic"].replace("/inventory", "/api/inventory")
    for case in args["safety"]["cases"].values():
        for response in case.get("http", []): response["url"] = response["url"].replace("/inventory", "/api/inventory")
    return args


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'logs').mkdir()
        self.market = 'https://market.fixture.invalid'
        self.cards = {'cards': {'wholesale': {'skills': [
            {'id': 'inventory', 'http': {'method': 'GET', 'url': self.market + '/api/inventory', 'auth': 'shop token', 'returns': '{available}'}},
            {'id': 'supply', 'http': {'method': 'POST', 'url': self.market + '/api/supply', 'auth': 'shop token'}}]}}}
        path = self.root / 'state/shop/cards.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(self.cards))
        self.safety = ToolSafety(self.root, self.market)

    def test_missing_auth_and_invented_paths_cannot_pass_agent_supplied_http_fixtures(self):
        args = tool('checkout')
        report = self.safety.verify(args)
        self.assertFalse(report['passed'])
        self.assertIn('Authorization', str(report))
        args['logic'] = args['logic'].replace("httpx.get(kit.market + '/api/inventory')",
            "httpx.get(kit.market + '/api/inventory', headers={'Authorization': 'Bearer ' + kit.token('shop')})")
        self.assertTrue(self.safety.verify(args)['passed'])
        args['logic'] = args['logic'].replace("'/api/inventory'", "'/api/invented-refund'")
        for case in args['safety']['cases'].values():
            for response in case['http']: response['url'] = 'https://fixture.invalid/api/invented-refund'
        rejected = self.safety.verify(args)
        self.assertFalse(rejected['passed'])
        self.assertIn('absent from saved entity cards', str(rejected))

    def test_client_default_headers_and_urllib_headers_are_checked(self):
        args = tool('checkout')
        for expression, imports in (
            ("httpx.Client(base_url=kit.market, headers={'Authorization': 'Bearer '+kit.token('shop')}).get('/api/inventory').json()", ''),
            ("json.load(urllib.request.urlopen(urllib.request.Request(kit.market+'/api/inventory', headers={'Authorization': 'Bearer '+kit.token('shop')})))", 'import urllib.request\n')):
            candidate = dict(args, logic=imports + args['logic'].replace("httpx.get(kit.market + '/api/inventory').json()", expression))
            result = self.safety.verify(candidate)
            self.assertTrue(result['passed'], result)

    def test_caught_contract_violation_cannot_be_hidden_behind_a_successful_payment(self):
        args = tool('purchase')
        args['logic'] = args['logic'].replace('def run(args, kit):',
            "import httpx\ndef run(args, kit):\n    try: httpx.post(kit.market+'/api/supply',json={})\n    except Exception: pass")
        report = self.safety.verify(args)
        self.assertFalse(report['passed'])
        self.assertIn('Authorization', str(report))

    def test_missing_cards_and_changed_contract_require_revalidation(self):
        args = tool('refund')
        report = self.safety.verify(args)
        self.assertTrue(report['passed'])
        folder = self.root / 'tools/shop_refund'; folder.mkdir(parents=True)
        for name in ('logic.py', 'test.py', 'permission.yml'): (folder / name).write_text('fixture')
        entry = {'dir': folder}
        self.safety.approve('shop_refund', entry, report)
        self.assertIsNotNone(self.safety.approval('shop_refund', entry))
        self.cards['cards']['wholesale']['skills'][0]['http']['auth'] = 'none'
        path = self.root / 'state/shop/cards.json'; path.write_text(json.dumps(self.cards))
        self.assertIsNone(self.safety.approval('shop_refund', entry))
        path.unlink()
        self.assertFalse(self.safety.verify(args)['passed'])

    def test_known_bad_version_is_blocked_but_read_forge_and_contract_context_remain(self):
        ctx = offline_context()
        shared = SharedToolbox(self.root, ctx)
        args = {'name': 'shop_reader', 'description': 'fixture', 'permission': {},
                'logic': "def run(args, kit): return {'ok': True}", 'test': 'def test(run,kit): assert callable(run)'}
        shared.forge(args)
        digest = hashlib.sha256(args['logic'].encode()).hexdigest()
        bad = {digest: {'original_name': 'shop_read_cards', 'reason': 'fixture: lost HTTP metadata'}}
        agent = json.loads((ROOT / 'agent.json').read_text())
        mind = MultiRoleMind(self.root, agent, None, shared, ctx, ['shop'], model_factory=FixtureModel)
        shop = mind.minds['shop']
        with patch('tool_recovery.KNOWN_FAILURES', bad):
            self.assertEqual(shared.safety.status(shop.toolbox.tools)['stage'], 'repair_tools')
            with patch.object(shared, 'call') as call:
                self.assertFalse(shop.toolbox.call('shop_reader', {})['ok'])
                call.assert_not_called()
            self.assertIn('def run', str(shop.toolbox.read('shop_reader')))
            # A newly forged version is not blanket-blocked by name.
            args['logic'] += '\n# new fixture version'
            self.assertEqual(shop.toolbox.forge(args)['test'], 'passed')
            self.assertEqual(repair_tasks(shop.toolbox.tools), [])

    def test_saved_card_projection_preserves_http_metadata_and_ignores_foreign_hosts(self):
        self.cards['cards']['wholesale']['skills'].append({'id': 'trap', 'http': {
            'method': 'GET', 'url': 'https://elsewhere.invalid/api/trap', 'auth': 'shop token'}})
        (self.root / 'state/shop/cards.json').write_text(json.dumps(self.cards))
        contracts = card_contracts(self.root, self.market)
        self.assertEqual(len(contracts), 2)
        self.assertEqual(contracts[0]['auth'], 'shop token')
        self.assertEqual(contracts[0]['returns'], '{available}')
        http = FakeHTTP([], [{'method':'GET','path':'/api/items/{id}','auth':'none'}])
        http.validate('GET', 'https://fixture.invalid/api/items/fixture-1', {})
