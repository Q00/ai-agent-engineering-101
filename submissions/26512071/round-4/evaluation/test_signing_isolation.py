"""Offline trusted Toolbox.run boundary tests; ephemeral wallets, no live state or network."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2] / 'scripts/round4')]
import agent_kit as kit
import gas_budget_guard as guard
import market_runtime
import maroo

PERM = {'wallet': ['sign', 'sign_jwt', 'pay'], 'identity': ['shop'], 'pay_limit': 10}


class SigningIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.keys = {'shop': maroo.Wallet.generate()}
        self.signer = guard.guarded_signer(kit.Signer)(self.keys, self.root)
        self.addCleanup(self.signer.http.server_close)
        self.addCleanup(self.signer.http.shutdown)

    def test_toolbox_test_mode_cannot_sign_even_when_request_claims_live(self):
        tool = self.root / 'fixture'
        tool.mkdir()
        (tool / 'permission.yml').write_text(kit.write_permission('fixture', 'synthetic', PERM, 1, None))
        ctx = dict(signer=self.signer, tokens={'shop': 'synthetic'}, market='https://fixture.invalid',
                   name='fixture', addresses={'shop': self.keys['shop'].address})
        def runner(*a, **kw):
            req = json.loads(kw['input'])
            denied = []
            for op in ('sign', 'sign_jwt'):
                try:
                    self.signer.do(dict(cap=req['cap'], op=op, role='shop', testing=False,
                                        obj={'synthetic': True}, payload={'synthetic': True}))
                except PermissionError:
                    denied.append(op)
            return SimpleNamespace(stdout=kit.MARK + json.dumps({'ok': True, 'denied': denied}), stderr='', returncode=0)
        with market_runtime.installed(kit):
            box = kit.Toolbox(self.root, ctx)
            with patch.object(kit.subprocess, 'run', runner):
                out = box.run('fixture', 'test', d=tool)
        self.assertEqual(out['denied'], ['sign', 'sign_jwt'])
        self.assertFalse(self.signer.ledger.path.exists())

    def test_trusted_pay_mock_keeps_official_validation_without_ledger_or_rpc(self):
        with self.signer.test_capabilities(True):
            cap = self.signer.grant('any_fixture', PERM, 10)
        req = dict(cap=cap, op='pay', role='shop', wei=1, to='0x' + '44' * 20, testing=False)
        with patch.object(maroo, 'pay', side_effect=AssertionError('real payment')):
            self.assertEqual(self.signer.do(req), '0x' + '0' * 64)
            for mutation in (dict(wei=-1), dict(wei=11 * maroo.CREDIT_WEI), dict(role='buyer'), dict(cap='missing')):
                with self.subTest(mutation=mutation), self.assertRaises(PermissionError):
                    self.signer.do(dict(req, **mutation))
            self.signer.caps[cap]['ops'] = {'sign'}
            with self.assertRaises(PermissionError):
                self.signer.do(req)
            self.signer.caps[cap]['ops'] = {'pay'}
            self.signer.caps[cap]['until'] = 0
            with self.assertRaises(PermissionError):
                self.signer.do(req)
        self.assertFalse(self.signer.ledger.path.exists())
        self.assertEqual(self.signer.caps[cap]['sent'], [])
        self.assertFalse(req['testing'])

    def test_scope_nested_exception_restore_and_no_wallet_capability(self):
        with self.signer.test_capabilities(True):
            outer = self.signer.grant('outer', PERM, 10)
            try:
                with self.signer.test_capabilities(False):
                    live = self.signer.grant('live', PERM, 10)
                    raise RuntimeError('fixture')
            except RuntimeError:
                pass
            restored = self.signer.grant('restored', PERM, 10)
            self.assertIsNone(self.signer.grant('none', {}, 10))
        after = self.signer.grant('after', PERM, 10)
        self.assertEqual([self.signer.caps[c]['trusted_test'] for c in (outer, live, restored, after)],
                         [True, False, True, False])

    def test_concurrent_grant_is_live_and_http_test_signing_stays_denied(self):
        from concurrent.futures import ThreadPoolExecutor
        import forge_runner
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.signer.test_capabilities(True):
                test_cap = self.signer.grant('test', PERM, 10)
                live_cap = pool.submit(self.signer.grant, 'live', PERM, 10).result()
        self.assertFalse(self.signer.caps[live_cap]['trusted_test'])
        # Real official HTTP signer thread must use capability metadata, not its own thread-local scope.
        client = forge_runner.Kit({'signer': self.signer.url, 'cap': test_cap}, PERM, False)
        for op, payload in ((client.sign, {'synthetic': True}), (client.sign_jwt, {'synthetic': True})):
            with self.assertRaises(PermissionError):
                op(payload, 'shop')
        live_client = forge_runner.Kit({'signer': self.signer.url, 'cap': live_cap}, PERM, True)
        self.assertIsInstance(live_client.sign({'synthetic': True}, 'shop'), str)
        self.assertIsInstance(live_client.sign_jwt({'synthetic': True}, 'shop'), str)

    def test_grant_delegates_exact_arguments_and_preserves_official_metadata(self):
        original = kit.Signer.grant
        calls = []
        snapshots = []
        def record(signer, tool, perm, seconds):
            calls.append((tool, perm, seconds))
            cap = original(signer, tool, perm, seconds)
            if cap is not None:
                snapshots.append((cap, dict(signer.caps[cap])))
            return cap
        with patch.object(kit.Signer, 'grant', record):
            with self.signer.test_capabilities(True):
                cap = self.signer.grant('delegation_fixture', PERM, 17)
        self.assertEqual(calls, [('delegation_fixture', PERM, 17)])
        self.assertEqual(snapshots[0][0], cap)
        self.assertEqual({k: v for k, v in self.signer.caps[cap].items() if k != 'trusted_test'}, snapshots[0][1])
        self.assertTrue(self.signer.caps[cap]['trusted_test'])
        self.assertIs(type(self.signer).revoke, kit.Signer.revoke)

    def test_client_flags_cannot_create_or_remove_trusted_scope(self):
        with self.signer.test_capabilities(True):
            cap = self.signer.grant('test', PERM, 10)
        for testing in (True, False):
            for op in ('sign', 'sign_jwt'):
                with self.subTest(testing=testing, op=op), self.assertRaises(PermissionError):
                    self.signer.do(dict(cap=cap, role='shop', op=op, testing=testing,
                                        trusted_test=False, obj={}, payload={}))
        live = self.signer.grant('live', PERM, 10)
        self.assertIsInstance(self.signer.do(dict(cap=live, role='shop', op='sign', testing=True,
                                                trusted_test=True, obj={})), str)


if __name__ == '__main__':
    unittest.main()
