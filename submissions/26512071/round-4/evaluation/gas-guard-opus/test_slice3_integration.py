"""Slice 3: the guard inside the official Signer -> maroo.pay path, with a fake RPC and synthetic wallets."""
import base64
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import agent_kit as kit
import forge_runner
import maroo
import market_kit as mk
from eth_account import Account
from eth_utils import keccak

TO = '0x' + '44' * 20
CAP = 20 * 10**18
GAS_EST, PRICE = 21000, 10**9
PADDED = GAS_EST * 12 // 10
PERM = {'wallet': ['pay', 'sign', 'sign_jwt'], 'identity': ['shop'], 'pay_limit': 20000}


class FakeRpc:
    def __init__(self, status='0x1', send_error=None):
        self.calls, self.raws, self.status, self.send_error = [], [], status, send_error

    def __call__(self, method, *params, timeout=20):
        self.calls.append(method)
        if method == 'eth_estimateGas':
            return hex(GAS_EST)
        if method == 'eth_getTransactionCount':
            return '0x5'
        if method == 'eth_gasPrice':
            return hex(PRICE)
        if method == 'eth_sendRawTransaction':
            if self.send_error:
                raise self.send_error
            raw = bytes.fromhex(params[0][2:])
            self.raws.append(raw)
            return '0x' + keccak(raw).hex()
        if method == 'eth_getTransactionReceipt':
            return {'status': self.status}
        raise AssertionError(method)


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        import gas_budget_guard as g
        self.g = g
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root/'.kit').mkdir()
        self.keys = {'shop': maroo.Wallet.generate(), 'buyer': maroo.Wallet.generate()}
        self.Signer = g.guarded_signer(kit.Signer)
        self.signer = self.Signer(self.keys, self.root)
        self.rpc = FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.signer.http.shutdown()
        self.signer.http.server_close()
        self.tmp.cleanup()

    def kit_for(self, tool='safe_supply_one', perm=PERM, testing=False):
        cap = self.signer.grant(tool, perm, 10)
        return forge_runner.Kit({'signer': self.signer.url, 'cap': cap}, perm, testing), cap

    def intents(self):
        p = self.root/'.kit'/'gas_budget_guard.sqlite3'
        if not p.exists():
            return []
        con = sqlite3.connect(p)
        try:
            return con.execute('select status, signed_hash, total_wei from intents').fetchall()
        except sqlite3.OperationalError:
            return []
        finally:
            con.close()

    def test_subclass_of_official_signer(self):
        self.assertTrue(issubclass(self.Signer, kit.Signer))
        # Trusted test-capability tagging now wraps, rather than replaces, the
        # official grant contract. Check actual delegation and official fields.
        original_grant = kit.Signer.grant
        calls = []
        def recorded_grant(instance, tool, perm, seconds):
            calls.append((instance, tool, perm, seconds))
            return original_grant(instance, tool, perm, seconds)
        with patch.object(kit.Signer, 'grant', recorded_grant):
            live_cap = self.signer.grant('delegation-live', PERM, 10)
            with self.signer.test_capabilities(True):
                test_cap = self.signer.grant('delegation-test', PERM, 10)
        self.assertEqual(len(calls), 2)
        for index, (cap, tool, is_test) in enumerate(((live_cap, 'delegation-live', False), (test_cap, 'delegation-test', True))):
            self.assertEqual(calls[index], (self.signer, tool, PERM, 10))
            self.assertIs(calls[index][2], PERM)
            record = self.signer.caps[cap]
            self.assertEqual(record['tool'], tool)
            self.assertEqual(record['ops'], set(PERM['wallet']))
            self.assertEqual(record['roles'], set(PERM['identity']))
            self.assertEqual(record['pay_limit'], PERM['pay_limit'])
            self.assertGreater(record['until'], __import__('time').time())
            self.assertEqual(record['sent'], [])
            self.assertEqual(record['trusted_test'], is_test)
        self.assertNotEqual(live_cap, test_cap)
        self.assertIs(self.Signer.revoke, kit.Signer.revoke)

    def test_exact_cap_pay_through_standard_kit_pay_and_official_maroo_pay(self):
        k, cap = self.kit_for()
        wei = CAP - PADDED * PRICE
        original_pay, original_account = maroo.pay, self.keys['shop'].account
        tx_hash = k.pay(TO, wei, '0xbeef', role='shop')
        self.assertEqual(len(self.rpc.raws), 1)
        raw = self.rpc.raws[0]
        self.assertEqual(tx_hash, '0x' + keccak(raw).hex())
        self.assertEqual(Account.recover_transaction(raw), self.keys['shop'].address)
        self.assertEqual(self.intents(), [('signed', tx_hash, str(CAP))])
        self.assertEqual(self.signer.revoke(cap), [{'to': TO, 'wei': wei, 'tx_hash': tx_hash}])
        self.assertIs(maroo.pay, original_pay)                       # no global monkeypatching
        self.assertIs(self.keys['shop'].account, original_account)
        self.assertEqual(self.rpc.calls.count('eth_sendRawTransaction'), 1)

    def test_one_wei_over_cap_after_gas_padding_never_signs(self):
        k, _ = self.kit_for()
        with self.assertRaises(PermissionError) as caught:
            k.pay(TO, CAP - PADDED * PRICE + 1, '', role='shop')
        self.assertIn('cap', str(caught.exception))
        self.assertEqual(self.rpc.raws, [])
        self.assertEqual(self.intents(), [])

    def test_other_pay_paths_rejected_before_any_rpc(self):
        for tool, perm, role in (('shop_inquiry', PERM, 'shop'),
                                 ('safe_supply_one', dict(PERM, identity=['shop', 'buyer']), 'buyer')):
            with self.subTest(tool=tool, role=role):
                k, _ = self.kit_for(tool, perm)
                with self.assertRaises(PermissionError):
                    k.pay(TO, 1, '', role=role)
        self.assertEqual(self.rpc.calls, [])
        self.assertEqual(self.intents(), [])

    def test_sandbox_test_pay_still_official_and_consumes_nothing(self):
        k, _ = self.kit_for(testing=True)
        self.assertEqual(k.pay(TO, 1, '', role='shop'), '0x' + '0' * 64)
        self.assertEqual(self.rpc.calls, [])
        self.assertEqual(self.intents(), [])

    def test_sign_and_jwt_unaffected(self):
        k, _ = self.kit_for()
        obj = {'a': 1, 'b': '한'}
        shop = self.keys['shop']
        self.assertEqual(k.sign(obj, 'shop'), base64.b64encode(shop.sign(mk.canon(obj))).decode())
        self.assertEqual(k.sign_jwt({'sub': 'x'}, 'shop'), mk.jwt_sign(shop, {'sub': 'x'}))
        self.assertEqual(self.intents(), [])

    def test_second_pay_rejected_after_success_revert_or_broadcast_failure(self):
        for rpc in (FakeRpc(), FakeRpc(status='0x0'), FakeRpc(send_error=RuntimeError('rpc down'))):
            with self.subTest(status=rpc.status, err=rpc.send_error), tempfile.TemporaryDirectory() as d:
                signer = self.Signer(self.keys, Path(d))
                try:
                    with patch.object(maroo, 'rpc', rpc):
                        perm = PERM
                        cap = signer.grant('safe_supply_one', perm, 10)
                        req = dict(cap=cap, op='pay', role='shop', to=TO, wei=1, data='')
                        try:
                            signer.do(req)
                        except Exception:
                            pass
                        sends = rpc.calls.count('eth_sendRawTransaction')
                        with self.assertRaises(PermissionError):
                            signer.do(dict(req, cap=signer.grant('safe_supply_one', perm, 10)))
                        self.assertEqual(rpc.calls.count('eth_sendRawTransaction'), sends)
                        self.assertLessEqual(sends, 1)
                finally:
                    signer.http.shutdown()
                    signer.http.server_close()

    def test_runtime_installs_and_restores_guarded_signer(self):
        import market_runtime as rt
        original = kit.Signer
        with rt.installed(kit):
            self.assertTrue(issubclass(kit.Signer, original))
            self.assertTrue(getattr(kit.Signer, 'gas_budget_guard', False))
        self.assertIs(kit.Signer, original)
        self.assertIn('kit.pay', self.g.GUARD_NOTE)
        self.assertIn(self.g.MANDATE_ID, self.g.GUARD_NOTE)
        self.assertIn('not', self.g.GUARD_NOTE)


if __name__ == '__main__':
    unittest.main()
