"""demand-led-small-lot-50-v1 guard: official kit.Signer -> forge_runner.Kit(testing=False) -> maroo.pay with a fake
RPC and ephemeral wallets. Nothing touches the real .kit ledgers or the network."""
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import agent_kit as kit
import forge_runner
import maroo
from eth_utils import keccak
import gas_budget_guard as gg
import demand_pilot_guard as dg

TO = '0x' + '44' * 20
GAS_EST, PRICE = 21000, 10**9
PADDED = GAS_EST * 12 // 10
GAS_WEI = PADDED * PRICE
PERM = {'wallet': ['pay'], 'identity': ['shop'], 'pay_limit': 50000}
LOGIC = b'# approved executor fixture\n'
LOGIC_SHA = hashlib.sha256(LOGIC).hexdigest()


class FakeRpc:
    def __init__(self, status='0x1', send_error=None):
        self.raws, self.status, self.send_error, self.nonce = [], status, send_error, 5

    def __call__(self, method, *params, timeout=20):
        if method == 'eth_estimateGas':
            return hex(GAS_EST)
        if method == 'eth_getTransactionCount':
            return hex(self.nonce)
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


def write_intent(root, sku, cr, qid=None, to=TO, data='0xab', exp=None, **over):
    x = dict(schema=dg.INTENT_SCHEMA, state='PAYMENT_PENDING', mandate_id=dg.MANDATE_ID, sku=sku,
             quote_id=qid or 'q-' + sku, credits=cr, wei=str(cr * dg.CREDIT_WEI), to=to, data=data,
             quote_requested_at=int(time.time()) - 5,
             quote_expires_at=int(time.time()) + 100 if exp is None else exp)
    x.update(over)
    for f in Path(root).glob(dg.INTENT_GLOB):              # executor keeps one file per SKU; earlier ones settled
        y = json.loads(f.read_text(encoding='utf-8'))
        f.write_text(json.dumps(dict(y, state='SETTLED')), encoding='utf-8')
    (Path(root)/dg.INTENT_DIR).mkdir(parents=True, exist_ok=True)
    (Path(root)/dg.INTENT_DIR/f"demand_supply_intent_{over.get('sku', sku)}.json").write_text(json.dumps(x), encoding='utf-8')


class DemandGuardTests(unittest.TestCase):
    ready = staticmethod(lambda sku: sku != 'NOCHECKOUT')

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name)
        (self.root/'tools'/dg.TOOL).mkdir(parents=True)
        (self.root/'tools'/dg.TOOL/'logic.py').write_bytes(LOGIC)
        self.keys = {'shop': maroo.Wallet.generate(), 'buyer': maroo.Wallet.generate()}
        self.init_id = dg.DemandLedger(self.root).initialize()          # explicit parent provisioning
        self.Signer = dg.demand_signer(gg.guarded_signer(kit.Signer), kit.Signer, {LOGIC_SHA}, self.ready,
                                       self.init_id)
        self.signer = self.Signer(self.keys, self.root)
        self.rpc = FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.signer.http.shutdown()
        self.signer.http.server_close()
        self.tmp.cleanup()

    def kit_for(self, tool=dg.TOOL, perm=PERM, testing=False):
        return forge_runner.Kit({'signer': self.signer.url, 'cap': self.signer.grant(tool, perm, 10)}, perm, testing)

    def buy(self, sku, credits, **kw):
        write_intent(self.root, sku, credits, **kw)
        return self.kit_for().pay(TO, credits * dg.CREDIT_WEI, kw.get('data', '0xab'), role='shop')

    def snap(self):
        return dg.DemandLedger(self.root).snapshot()

    def assert_refused(self, fn, text):
        with self.assertRaises(Exception) as e:
            fn()
        self.assertIn(text, str(e.exception))

    # --- positives
    def test_one_buy_signs_confirms_and_counts_padded_gas(self):
        tx = self.buy('SKU1', 9000)
        s = self.snap()
        self.assertEqual(tx, '0x' + keccak(self.rpc.raws[0]).hex())
        self.assertEqual(s['spent_wei'], 9000 * 10**15 + GAS_WEI)
        self.assertEqual([(i['sku'], i['status'], i['outcome']) for i in s['intents']], [('SKU1', 'signed', 'confirmed')])
        self.assertEqual(s['intents'][0]['signed_hash'], tx)

    def test_three_distinct_skus_then_fourth_refused(self):
        for i in range(3):
            self.buy(f'S{i}', 1000)
        self.assert_refused(lambda: self.buy('S9', 1000), 'all 3 lifetime SKU slots')
        self.assertEqual(len(self.rpc.raws), 3)

    def test_exact_cap_boundary_allowed_then_nothing_left(self):
        credits = (dg.CAP_WEI - GAS_WEI) // dg.CREDIT_WEI
        self.buy('BIG', credits)
        self.assertLessEqual(self.snap()['spent_wei'], dg.CAP_WEI)
        self.assert_refused(lambda: self.buy('SMALL', 1), 'exceeds remaining')

    def test_trusted_test_and_testing_flag_admit_nothing(self):
        write_intent(self.root, 'T1', 100)
        self.assertEqual(self.kit_for(testing=True).pay(TO, 100 * 10**15, '0xab', role='shop'), '0x' + '0' * 64)
        with self.signer.test_capabilities(True):
            k = self.kit_for()
        self.assertEqual(k.pay(TO, 100 * 10**15, '0xab', role='shop'), '0x' + '0' * 64)
        self.assertEqual(self.snap()['intents'], [])
        self.assertEqual(self.rpc.raws, [])

    # --- negatives: nothing signed
    def test_cap_exceeded_by_gas_upper_bound(self):
        credits = (dg.CAP_WEI - GAS_WEI) // dg.CREDIT_WEI + 1
        self.assert_refused(lambda: self.buy('OVER', credits), 'cap')
        self.assertEqual((self.rpc.raws, self.snap()['intents']), ([], []))

    def test_same_sku_and_same_quote_refused(self):
        self.buy('A', 100, qid='q1')
        self.assert_refused(lambda: self.buy('A', 100, qid='q2'), 'already used its one lifetime unit')
        self.assert_refused(lambda: self.buy('B', 100, qid='q1'), 'quote already used')
        self.assertEqual(len(self.rpc.raws), 1)

    def test_unapproved_executor_hash_refused(self):
        (self.root/'tools'/dg.TOOL/'logic.py').write_bytes(LOGIC + b'# edited\n')
        self.assert_refused(lambda: self.buy('A', 100), 'not parent-accepted')
        self.assertEqual(self.rpc.raws, [])

    def test_routing_is_by_capability_tool_not_request_json(self):
        write_intent(self.root, 'A', 100)
        k = self.kit_for(tool='forum_engagement')
        self.assert_refused(lambda: k.pay(TO, 100 * 10**15, '0xab', role='shop'), 'tool_not_allowed')
        cap = self.signer.grant('forum_engagement', PERM, 10)
        self.assert_refused(lambda: self.signer.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=10**17, data='0xab',
                                                        tool=dg.TOOL, mandate=dg.MANDATE_ID)), 'tool_not_allowed')
        self.assertEqual(self.rpc.raws, [])

    def test_buyer_role_and_bool_wei_refused(self):
        write_intent(self.root, 'A', 100)
        self.assert_refused(lambda: self.kit_for(perm=dict(PERM, identity=['buyer'])).pay(TO, 10**17, '0xab',
                                                                                         role='buyer'), 'shop wallet')
        cap = self.signer.grant(dg.TOOL, PERM, 10)
        self.assert_refused(lambda: self.signer.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=True, data='')),
                            'malformed')

    def test_changes_after_quote_admission_refused(self):
        cases = [dict(to='0x' + '55' * 20), dict(data='0xcd'), dict(wei=str(101 * 10**15)), dict(credits=True),
                 dict(quote_expires_at=int(time.time()) - 1), dict(quote_expires_at=int(time.time()) + 200),
                 dict(quote_requested_at=None), dict(quote_requested_at=int(time.time()) + 50), dict(mandate_id='kimchi-one-unit-20261125-v1'),
                 dict(state='SETTLED')]
        for over in cases:
            with self.subTest(over=over):
                write_intent(self.root, 'A', 100, **over)
                self.assert_refused(lambda: self.kit_for().pay(TO, 100 * 10**15, '0xab', role='shop'), 'Guard')
        for f in self.root.glob(dg.INTENT_GLOB):
            f.unlink()
        self.assert_refused(lambda: self.kit_for().pay(TO, 100 * 10**15, '0xab', role='shop'), 'found 0')
        write_intent(self.root, 'A', 100)
        (self.root/dg.INTENT_DIR/'demand_supply_intent_B.json').write_text('{', encoding='utf-8')
        self.assert_refused(lambda: self.kit_for().pay(TO, 100 * 10**15, '0xab', role='shop'), 'unreadable')
        (self.root/dg.INTENT_DIR/'demand_supply_intent_B.json').write_text(json.dumps(json.loads(
            (self.root/dg.INTENT_DIR/'demand_supply_intent_A.json').read_text(encoding='utf-8')) | dict(sku='B', quote_id='qb')))
        self.assert_refused(lambda: self.kit_for().pay(TO, 100 * 10**15, '0xab', role='shop'), 'found 2')
        self.assertEqual((self.rpc.raws, self.snap()['intents']), ([], []))

    def test_records_only_in_dedicated_dir(self):
        write_intent(self.root, 'A', 100)
        rec = self.root/dg.INTENT_DIR/'demand_supply_intent_A.json'
        (self.root/'demand_supply_intent_A.json').write_bytes(rec.read_bytes())
        rec.unlink()
        self.assert_refused(lambda: self.kit_for().pay(TO, 100 * 10**15, '0xab', role='shop'), 'found 0')
        self.assertEqual(self.rpc.raws, [])

    def test_no_checkout_path_means_no_buy_first(self):
        self.assert_refused(lambda: self.buy('NOCHECKOUT', 100), 'no accepted checkout')
        self.assertEqual(self.rpc.raws, [])

    def test_broadcast_failure_is_unknown_forever_no_recycling(self):
        self.rpc.send_error = RuntimeError('rpc down')
        self.assert_refused(lambda: self.buy('A', 100), 'rpc down')
        self.rpc.send_error, self.rpc.nonce = None, 6
        self.assert_refused(lambda: self.buy('B', 100), 'UNKNOWN')
        s = self.snap()
        self.assertEqual((s['unresolved'], s['spent_wei']), ([1], 100 * 10**15 + GAS_WEI))

    def test_failed_receipt_is_unknown_forever(self):
        self.rpc.status = '0x0'
        self.assert_refused(lambda: self.buy('A', 100), 'failed on chain')
        self.rpc.status = '0x1'
        self.assert_refused(lambda: self.buy('B', 100), 'UNKNOWN')
        self.assertEqual(len(self.rpc.raws), 1)

    def test_ledger_rows_and_authority_immutable(self):
        self.buy('A', 100)
        con = sqlite3.connect(self.root/'.kit'/dg.DB_NAME)
        for sql in ('delete from intents', "update intents set total_wei = '0'", 'delete from outcomes',
                    "update authority set scope = 'x'", 'delete from authority',
                    "update intents set status='presign', signed_hash=null"):
            with self.subTest(sql=sql), self.assertRaises(sqlite3.DatabaseError):
                con.execute(sql)
        con.close()

    def replace_db(self, rows):
        db = self.root/'.kit'/dg.DB_NAME
        db.unlink(missing_ok=True)
        if rows is None:
            return
        con = sqlite3.connect(db)
        con.executescript(dg.SCHEMA)
        for r in rows:
            con.execute('insert into authority values (1, ?, ?, 0)', r)
        con.commit()
        con.close()

    def test_deleted_empty_or_foreign_db_holds_and_is_never_recreated(self):
        for rows, text in ((None, 'not provisioned'), ([], 'missing or foreign'),
                           ([('{"cap_wei":"999"}', self.init_id)], 'missing or foreign'),
                           ([(dg.SCOPE, 'f' * 32)], 'missing or foreign')):
            with self.subTest(rows=rows):
                self.replace_db(rows)
                self.assert_refused(lambda: self.buy('A', 100), text)
                self.assertEqual(self.rpc.raws, [])
                self.assertEqual(self.snap().get('status') if rows is None else 'n/a',
                                 'UNINITIALIZED' if rows is None else 'n/a')
                self.assertEqual((self.root/'.kit'/dg.DB_NAME).exists(), rows is not None)

    def test_marker_loss_or_reprovision_holds(self):
        self.buy('A', 100)
        (self.root/'.kit'/(dg.DB_NAME + '.init.json')).unlink()
        self.assert_refused(lambda: self.buy('B', 100), 'marker missing')
        self.assertRaises(gg.GuardRejected, dg.DemandLedger(self.root).initialize)     # remnants: never re-init
        (self.root/'.kit'/dg.DB_NAME).unlink()
        dg.DemandLedger(self.root).initialize()                    # a parent re-init gets a NEW init_id ...
        self.assert_refused(lambda: self.buy('B', 100), 'not the activated one')   # ... the activation still holds
        self.assertEqual(len(self.rpc.raws), 1)

    def test_concurrent_first_initialization_exactly_one(self):
        root = self.root/'fresh'
        root.mkdir()
        procs = [subprocess.Popen([sys.executable, __file__, 'init', str(root), '0', '0'], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, text=True) for _ in range(3)]
        outs = sorted((p.communicate(timeout=60)[0].strip().splitlines() or ['?'])[-1][:2] for p in procs)
        self.assertEqual(outs.count('OK'), 1, outs)
        self.assertIsNotNone(dg.DemandLedger(root).init_id())

    def test_old_ledgers_never_created_or_opened(self):
        self.buy('A', 100)
        self.assertEqual(sorted(p.name for p in (self.root/'.kit').iterdir()), [dg.DB_NAME, dg.DB_NAME + '.init.json'])

    def test_testing_routes_never_reach_the_key(self):
        signed = []
        real = self.keys['shop'].account
        class Spy:
            address = real.address
            def sign_transaction(self, tx):
                signed.append(tx)
                return real.sign_transaction(tx)
        self.keys['shop'].account = Spy()
        write_intent(self.root, 'T1', 100)
        for trusted, flag in ((False, True), (True, False), (True, True)):
            with self.subTest(trusted=trusted, flag=flag):
                with self.signer.test_capabilities(trusted):
                    cap = self.signer.grant(dg.TOOL, PERM, 10)
                self.assertEqual(self.signer.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=10**17, data='0xab',
                                                     testing=flag)), '0x' + '0' * 64)
        for req, text in ((dict(cap='nope'), 'no wallet capability'), (dict(role='buyer'), 'shop wallet'),
                          (dict(wei=10**30), 'pay_limit')):
            with self.subTest(req=req):
                cap = self.signer.grant(dg.TOOL, PERM, 10)
                self.assert_refused(lambda: self.signer.do(dict(dict(cap=cap, op='pay', role='shop', to=TO, wei=10**17,
                                                                     data='0xab', testing=True), **req)), text)
        cap = self.signer.grant(dg.TOOL, PERM, 10)
        self.signer.caps[cap]['until'] = 0
        self.assert_refused(lambda: self.signer.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=1, testing=True)),
                            'no wallet capability')
        self.assertEqual((signed, self.rpc.raws, self.snap()['intents']), ([], [], []))

    def test_old_routes_unchanged(self):
        self.assertTrue(self.Signer.gas_budget_guard and issubclass(self.Signer, kit.Signer))
        self.assertEqual((gg.CAP_WEI, gg.KIMCHI_CONFIG.cap_wei, gg.MANDATE_ID), (20 * 10**18, 20 * 10**18,
                                                                                  'sales-one-unit-20261124-v1'))
        self.assertRaises(gg.GuardRejected, dg.demand_signer, kit.Signer, kit.Signer, {LOGIC_SHA}, self.ready,
                          self.init_id)

    def test_two_os_processes_cannot_overspend_or_double_buy(self):
        credits = (dg.CAP_WEI - GAS_WEI) // dg.CREDIT_WEI      # each alone fits; both together cannot
        write_intent(self.root, 'RACE', credits)
        procs = [subprocess.Popen([sys.executable, __file__, 'child', str(self.root), str(credits), str(n)],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for n in (7, 8)]
        outs = [p.communicate(timeout=60) for p in procs]
        results = sorted(o[0].strip().splitlines()[-1] for o in outs)
        self.assertEqual(results[0], 'OK', outs)
        self.assertTrue(results[1].startswith('REFUSED'), outs)
        s = self.snap()
        self.assertEqual((len(s['intents']), s['intents'][0]['status']), (1, 'signed'))
        self.assertLessEqual(s['spent_wei'], dg.CAP_WEI)


def child(root, credits, nonce):
    """Separate OS process: sign directly through the ledger with its own nonce."""
    if credits == 0:
        try:
            dg.DemandLedger(root, lock_timeout=30).initialize()
            print('OK')
        except Exception as e:
            print('REFUSED', type(e).__name__, e)
        return
    w = maroo.Wallet.generate()
    tx = dict(chainId=gg.CHAIN_ID, nonce=nonce, to=TO, value=credits * dg.CREDIT_WEI, data=b'\xab', gas=PADDED,
              gasPrice=PRICE)
    try:
        dg.DemandLedger(root, lock_timeout=30).sign(w.account, tx, (TO, credits * dg.CREDIT_WEI, b'\xab'), LOGIC_SHA,
                                                    lambda s: True, [])
        print('OK')
    except (gg.GuardRejected, gg.GuardUnavailable) as e:
        print('REFUSED', e)


if __name__ == '__main__' and len(sys.argv) == 5 and sys.argv[1] in ('child', 'init'):
    child(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
elif __name__ == '__main__':
    unittest.main()
