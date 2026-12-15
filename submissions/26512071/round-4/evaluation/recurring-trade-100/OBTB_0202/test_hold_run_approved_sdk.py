"""HOLD run_approved end-to-end, fixture-only. Genuine 2-stage agent_kit.Model (network mocked) -> server sealed
capture -> fixed execute approval -> SAME DB batch + hold install -> nonce+lease -> q1/pay1/confirm1 q2/pay2/confirm2
through the ACTUAL imported agent_kit.Signer.do -> maroo.pay (ephemeral keys, fake RPC, fake market HTTP).
The positive installs the REAL hold_maintenance module (parent-style approval outside the fixture root, actual
agent_kit/price_snapshot objects). Negatives still use the explicitly labeled FixtureMaintenance hook. Fixture-only."""
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_decision_transport as T
import test_owner_hold as TH
import test_owner_batch as f
import decision_transport_launch as dt
import batch_capture as bc
import owner_batch as ob
import agent_kit
import maroo
import hold_maintenance as hm

SKU = 'Ge7c7a1f6'
CATALOG = b'{"catalog":[{"sku":"Ge7c7a1f6","name":"fixtureproduct","price":1000,"kind":"goods"}]}'
FIXTURE_TMP = Path(os.environ.get('TMPDIR') or (Path(__file__).parent / 'HOLD_EXECUTION_fixture_tmp'))


class FixtureMaintenance:
    """Explicit FIXTURE stand-in for the separately owned hold_maintenance hook (never a production success)."""
    fixture = True

    def __init__(self):
        self.verified_on = []

    def resolve_sdk_signer(self, signer):
        if agent_kit.Signer not in type(signer).__mro__:
            raise ValueError('not actual SDK fixture signer')
        return agent_kit.Signer

    def verify_hold_install(self, con, root):
        self.verified_on.append(ob.hold_installed(con))
        return {'verified': ob.hold_installed(con), 'signing_excluded': True, 'publication_excluded': True}


class Run(T.Base):
    def setUp(self):
        FIXTURE_TMP.mkdir(parents=True, exist_ok=True)
        old = tempfile.tempdir
        tempfile.tempdir = str(FIXTURE_TMP)
        try:
            with patch.object(T, 'CATALOG', CATALOG):
                super().setUp()
        finally:
            tempfile.tempdir = old
        t = Path(self.td.name)
        self.root = t / 'root'
        self.root.mkdir()
        self.wallet = maroo.Wallet.load(self.root / 'shop_wallet.key')          # ephemeral fixture key
        self.db = t / 'fixture.sqlite3'
        f.make_db(self.db, False).close()
        self.mkey = maroo.Wallet.generate()
        self.maint = FixtureMaintenance()
        self.calls, self.broadcasts, self.nonce = [], [], [0]
        self.rpc_fail_at = None
        for x in (patch.object(dt, 'DB_PATH', self.db), patch.object(dt, 'ROOT', self.root)):
            x.start()
            self.p.append(x)

    def capture(self):
        code, out = self.decide()
        self.assertEqual(code, 200, out)
        self.assertTrue(out['decision_available'], out)
        path = dt.CAPTURES / (out['nonce'] + '.json')
        return out['nonce'], json.loads(path.read_bytes())

    def approval(self, nonce, cap, **kw):
        a = dict(schema='decision-execute-approval-v1', execute_accepted=True, quote_accepted=True, pay_accepted=True,
                 source_manifest_sha256=dt.source_manifest_sha(), capture_sha256=bc.sha256(bc.canon(cap)),
                 server_nonce=nonce, lease_id=cap['body']['request']['lease_id'], max_units=2,
                 pay_limit_credits=100000, gas_reserve_credits=1, max_gas_wei=10**15,
                 acquisition_mode='hold_pending_registration',
                 owner_hold_amendment_sha256=bc.sha256(bc.HOLD_AMENDMENT.read_bytes()),
                 hold_owner_message_id=bc.HOLD_OWNER, hold_parent_message_id=bc.HOLD_PARENT,
                 hold_risk_acknowledged=True,
                 install_batch_amendment={'accepted': True, 'fixture': True, 'anchor': f.ANCHOR},
                 install_hold={'accepted': True, 'owner_message_id': bc.HOLD_OWNER, 'init_id': ob.ORIGINAL_INIT_ID,
                               'lifetime_wei': ob.CAP_WEI, 'source_sha256': ob.source_sha256_now()})
        a.update(kw)
        dt.EXECUTE_APPROVAL.write_text(json.dumps(a), encoding='utf-8')
        return a

    def rpc(self, method, *args, **kw):
        if method == 'eth_estimateGas':
            return hex(21000)
        if method == 'eth_getTransactionCount':
            return hex(self.nonce[0])
        if method == 'eth_gasPrice':
            return hex(10**9)
        if method == 'eth_sendRawTransaction':
            if self.rpc_fail_at == len(self.broadcasts) + 1:
                raise TimeoutError('fixture rpc timeout')
            h = '0x' + TH.keccak(bytes.fromhex(args[0][2:])).hex()
            self.broadcasts.append(h)
            self.nonce[0] += 1
            return h
        if method == 'eth_getTransactionReceipt':
            return {'status': '0x1'}
        raise AssertionError(method)

    def run_hold(self, nonce, market=None, maint='fixture', ctx_signer=None):
        market = market or TH.Market(self.now, self.mkey, cert=lambda u: TH.sign_cert(self.mkey, u, sku=SKU))
        orig_do, orig_pay, orig_revoke = agent_kit.Signer.do, maroo.pay, agent_kit.Signer.revoke
        test = self

        def do(self_, req):
            test.calls.append(('Signer.do', type(self_).__mro__[-2].__module__, orig_do.__module__,
                               orig_do.__code__.co_filename, req.get('op')))
            test.calls.append(('pay_boundary', list(market.events)))
            return orig_do(self_, req)

        def pay(*a, **k):
            test.calls.append(('maroo.pay', orig_pay.__module__, orig_pay.__code__.co_filename))
            return orig_pay(*a, **k)

        def revoke(self_, cap):
            r = orig_revoke(self_, cap)
            test.calls.append(('Signer.revoke', cap in self_.caps))
            return r

        class Client:
            def __init__(self, **kw):
                pass

            def __enter__(self):
                return market

            def __exit__(self, *a):
                return False
        ctx = {'signer': ctx_signer if ctx_signer is not None else agent_kit.Signer.__new__(agent_kit.Signer), 'market': 'https://fixture.invalid',
               'tokens': {'shop': 'fixture-only'}, 'addresses': {'shop': self.wallet.address},
               'balance_wei': lambda: 10**21}
        import httpx
        def rpc_http(url, *, json, **kw):
            # Exercise the official RPC/pay functions unchanged, through their real HTTP boundary.
            # Record maroo.pay only when its actual frame is on the SDK call stack, not in preflight.
            import sys
            frame = sys._getframe()
            in_pay = False
            while frame is not None:
                in_pay = in_pay or frame.f_code is orig_pay.__code__
                frame = frame.f_back
            if in_pay and json['method'] == 'eth_estimateGas':
                test.calls.append(('maroo.pay', orig_pay.__module__, orig_pay.__code__.co_filename))
            value = test.rpc(json['method'], *json.get('params', []))
            return httpx.Response(200, json={'jsonrpc': '2.0', 'id': json['id'], 'result': value},
                                  request=httpx.Request('POST', url))
        pm = [patch.object(maroo.httpx, 'post', rpc_http), patch.object(agent_kit, 'log', lambda *a: None),
              patch.object(agent_kit.Signer, 'do', do),
              patch.object(agent_kit.Signer, 'revoke', revoke), patch.object(httpx, 'Client', Client),
              patch.object(ob, 'hold_market_address', lambda: self.mkey.address)]
        if maint == 'fixture':
            pm.append(patch.object(dt, 'hold_maintenance', lambda: self.maint))
        for x in pm:
            x.start()
        real = None
        try:
            if maint == 'real':
                # Parent-style approval: computed by make_approval, only parent_accepted flipped, outside root.
                ap = self.root.parent / 'hold_maintenance_approval.json'
                a = hm.make_approval(self.root)
                a['parent_accepted'] = True
                ap.write_text(json.dumps(a), encoding='utf-8')
                real = hm.install(agent_kit, self.root, ap)
                self.assertTrue(real['installed'], real)
                orig_verify = hm.verify_hold_install

                def spy(con, root):
                    v = orig_verify(con, root)
                    self.real_verified.append(v)
                    return v
                pm.append(patch.object(hm, 'verify_hold_install', spy))
                pm[-1].start()
            return dt.run_approved(nonce, ctx, lambda: self.now + 1), market
        finally:
            if real and real.get('installed'):
                hm._rollback(hm._INSTALL)
                hm._INSTALL = None
            for x in reversed(pm):
                x.stop()

    def con(self):
        return sqlite3.connect(self.db)

    def count(self, table):
        con = self.con()
        try:
            names = ob._tables(con)
            return con.execute(f'select count(*) from {table}').fetchone()[0] if table in names else 0
        finally:
            con.close()


class TestPositive(Run):
    def test_two_unit_hold_actual_signer_do_and_revocation(self):
        nonce, cap = self.capture()
        self.assertEqual(cap['body']['request']['catalog_snapshot_sha256'], dt.sha256(CATALOG))
        self.approval(nonce, cap)
        self.real_verified = []
        receipts, market = self.run_hold(nonce, maint='real')
        self.assertEqual(len(receipts), 2)
        self.assertEqual([e for e in market.events], [('quote', 'q1'), ('confirm', 'q1'), ('quote', 'q2'),
                                                       ('confirm', 'q2')])
        self.assertEqual(len(self.broadcasts), 2)
        self.assertEqual([c[1] for c in self.calls if c[0] == 'pay_boundary'],
                         [[('quote', 'q1')], [('quote', 'q1'), ('confirm', 'q1'), ('quote', 'q2')]])
        self.assertEqual(len(self.sent), 2)  # actual Model.complete stage1 + stage2, not direct decision injection
        self.assertTrue(all(r['ready'] is False and r['state'] == ob.HOLD_STATE and r['certificate_verified']
                            for r in receipts), receipts)
        dos = [c for c in self.calls if c[0] == 'Signer.do']
        pays = [c for c in self.calls if c[0] == 'maroo.pay']
        self.assertEqual(len(dos), 2)
        self.assertEqual(len(pays), 2)
        kit_file = (T.KIT / 'agent_kit.py').resolve()
        self.assertTrue(all(c[2] == 'agent_kit' and Path(c[3]).resolve() == kit_file and c[4] == 'pay' for c in dos))
        self.assertTrue(all(c[1] == 'maroo' and Path(c[2]).resolve() == (T.KIT / 'maroo.py').resolve() for c in pays))
        self.assertEqual([c for c in self.calls if c[0] == 'Signer.revoke'], [('Signer.revoke', False)])
        self.assertEqual(self.maint.verified_on, [])          # fixture hook not used by the positive
        self.assertEqual(self.real_verified, [{'verified': True, 'signing_excluded': True,
                                               'publication_excluded': True}])
        self.assertIsNone(hm._INSTALL)                          # rolled back after the fixture run
        con = self.con()
        try:
            rows = con.execute('select state, ready, acquisition_mode, sku from batch_hold_receipts').fetchall()
            self.assertEqual(rows, [(ob.HOLD_STATE, 0, ob.HOLD_MODE, SKU)] * 2)
            self.assertEqual(con.execute('select init_id from authority').fetchall(), [(ob.ORIGINAL_INIT_ID,)])
            rec = json.loads(con.execute('select record from batch_hold_install').fetchone()[0])
            self.assertEqual((rec['init_id'], rec['lifetime_wei']), (ob.ORIGINAL_INIT_ID, ob.CAP_WEI))
            self.assertEqual(ob.ledger_status(con)['unresolved'], 0)
        finally:
            con.close()
        self.positive_evidence = dict(receipts=receipts, calls=self.calls, broadcasts=self.broadcasts)
        out = os.environ.get('HOLD_EXECUTION_EVIDENCE')
        if out:
            Path(out).write_text(json.dumps(self.positive_evidence, indent=1, default=str), encoding='utf-8')
        # replay of the same nonce: old replay protection still refuses (no third quote)
        with self.assertRaises(ob.Halt):
            self.run_hold(nonce, market=market, maint='real')
        self.assertEqual(market.n('quote'), 2)


class TestNegatives(Run):
    def zero(self, market=None):
        self.assertEqual((self.count('batch_units'), self.count('batch_hold_receipts'), len(self.broadcasts)),
                         (0, 0, 0))
        if market is not None:
            self.assertEqual(market.n('quote'), 0)

    def test_absent_maintenance_fails_closed_before_db(self):
        nonce, cap = self.capture()
        self.approval(nonce, cap)
        with patch.object(dt, 'HOLD_MAINTENANCE_MODULE', '__hold_fixture_absent__'), \
             patch.object(ob, 'connect') as connect, self.assertRaisesRegex(
                ob.Halt, 'hold_runtime_signing_and_publication_exclusion_not_installed'):
            self.run_hold(nonce, maint='production')
        connect.assert_not_called()

    def test_invented_sdk_namespace_is_not_actual_class(self):
        nonce, cap = self.capture()
        self.approval(nonce, cap)
        fake = type('Signer', (), {'__module__': 'agent_kit'})()
        with patch.object(ob, 'connect') as connect, self.assertRaisesRegex(ob.Halt, 'server_signer_not_sdk_signer'):
            self.run_hold(nonce, ctx_signer=fake)
        connect.assert_not_called()
        self.zero()

    def test_maintenance_false_result_stops_before_quote(self):
        nonce, cap = self.capture()
        self.approval(nonce, cap)
        market = TH.Market(self.now, self.mkey)
        with patch.object(self.maint, 'verify_hold_install', return_value={
                'verified': True, 'signing_excluded': False, 'publication_excluded': True}):
            with self.assertRaisesRegex(ob.Halt, 'hold_maintenance_install_unverified'):
                self.run_hold(nonce, market=market)
        self.zero(market)

    def test_false_approval(self):
        nonce, cap = self.capture()
        for k in ('execute_accepted', 'quote_accepted', 'pay_accepted', 'hold_risk_acknowledged'):
            with self.subTest(k=k):
                self.approval(nonce, cap, **{k: False})
                with self.assertRaises(ob.Halt):
                    self.run_hold(nonce)
                self.zero()

    def test_install_binding_wrong_init_lifetime_owner(self):
        nonce, cap = self.capture()
        good = self.approval(nonce, cap)['install_hold']
        for k, v in (('init_id', '0' * 32), ('lifetime_wei', ob.CAP_WEI + 1), ('owner_message_id', '1'),
                     ('accepted', False), ('source_sha256', {})):
            with self.subTest(k=k):
                self.approval(nonce, cap, install_hold=dict(good, **{k: v}))
                market = TH.Market(self.now, self.mkey)
                with self.assertRaisesRegex(ob.Halt, 'hold_install_binding'):
                    self.run_hold(nonce, market=market)
                self.zero(market)
                self.assertEqual(self.count('batch_hold_install'), 0)

    def test_raw_snapshot_tamper(self):
        nonce, cap = self.capture()
        self.approval(nonce, cap)
        (dt.SNAP / 'catalog_raw.json').write_bytes(CATALOG.replace(b'1000', b'1001'))
        market = TH.Market(self.now, self.mkey)
        with self.assertRaises(Exception):
            self.run_hold(nonce, market=market)
        self.zero(market)

    def reject_cert(self, cert):
        nonce, cap = self.capture()
        self.approval(nonce, cap)
        market = TH.Market(self.now, self.mkey, cert=cert)
        with self.assertRaises(ob.Halt):
            self.run_hold(nonce, market=market)
        self.assertEqual(market.n('quote'), 1)
        self.assertEqual(market.n('confirm'), 0)
        self.zero()

    def test_wrong_cert(self):
        other = maroo.Wallet.generate()
        self.reject_cert(lambda u: TH.sign_cert(other, u, sku=SKU))

    def test_wrong_grade(self):
        self.reject_cert(lambda u: TH.sign_cert(self.mkey, u, sku=SKU, grade='B'))

    def test_unknown_broadcast_blocks_rest(self):
        nonce, cap = self.capture()
        self.approval(nonce, cap)
        self.rpc_fail_at = 2
        market = TH.Market(self.now, self.mkey, cert=lambda u: TH.sign_cert(self.mkey, u, sku=SKU))
        with self.assertRaises(Exception):
            self.run_hold(nonce, market=market)
        self.assertEqual(market.n('confirm'), 1)
        self.assertEqual(self.count('batch_hold_receipts'), 1)
        con = self.con()
        try:
            self.assertGreaterEqual(ob.ledger_status(con)['unresolved'], 1)
        finally:
            con.close()


if __name__ == '__main__':
    unittest.main()
