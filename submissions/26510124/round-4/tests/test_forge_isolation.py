"""Regress the live-state pollution observed in the deployed refund test."""
import json
from pathlib import Path
import tempfile
import unittest

from local_support import offline_context
from role_runtime import SharedToolbox
from test_tool_safety import FixtureSigner


class ForgeIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'logs').mkdir()
        ctx = offline_context()
        ctx['signer'] = self.signer = FixtureSigner()
        ctx['tokens'] = {'shop': 'MUST-NOT-REACH-TEST'}
        self.shared = SharedToolbox(self.root, ctx)

    def forge(self, logic, test, **extra):
        return self.shared.forge(dict(name='shop_fixture', description='isolation regression',
            permission={'identity': ['shop'], 'wallet': ['pay'],
                        'write': ['state/shop/refunds.json'], 'network': ['fixture.invalid']},
            logic=logic, test=test, **extra))

    def test_refund_test_cannot_modify_live_records_or_obtain_real_identity(self):
        live = self.root / 'state/shop/refunds.json'
        live.parent.mkdir(parents=True)
        live.write_text('{"real-order": "keep byte-for-byte"}\n')
        before = live.read_bytes()
        logic = '''import json
from pathlib import Path
def run(args, kit):
    assert kit.testing
    assert kit.token('shop') == 'fixture-token'
    p = Path('state/shop/refunds.json')
    assert not p.exists()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({'t': kit.pay('fake', 1, role='shop')}))
    return True
'''
        result = self.forge(logic, 'def test(run, kit): assert run({}, kit)')
        self.assertEqual(result['test'], 'passed', result)
        self.assertEqual(live.read_bytes(), before)
        self.assertEqual(self.signer.grants, 0)

    def test_http_requires_fixture_and_can_never_use_live_token(self):
        logic = "import httpx\ndef run(args, kit): return httpx.get(kit.market+'/inventory').json()"
        test = "def test(run, kit): assert run({},kit) == {'units': []}"
        self.assertEqual(self.forge(logic, test)['test'], 'failed')
        fixture = {'http': [{'method': 'GET', 'url': 'https://fixture.invalid/inventory', 'json': {'units': []}}]}
        self.assertEqual(self.forge(logic, test, fixture=fixture)['test'], 'passed')
        self.assertEqual(self.signer.grants, 0)

    def test_absolute_live_file_and_unmocked_network_are_denied(self):
        outside = self.root / 'outside'
        for statement in (f"open({str(outside)!r},'w').write('bad')",
                          "__import__('socket').create_connection(('127.0.0.1',1))"):
            result = self.forge('def run(args,kit): ' + statement,
                                'def test(run,kit): run({},kit)')
            self.assertEqual(result['test'], 'failed')
        self.assertFalse(outside.exists())


if __name__ == '__main__': unittest.main()
