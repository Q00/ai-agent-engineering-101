"""recurring-procurement-100-v1 guard: real SDK forge_runner.Kit(testing=False) -> official kit.Signer.do -> maroo.pay
with a fake RPC and ephemeral wallets. Fixture roots live under ./fixture-runs (never the real .kit, never system temp)."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import unittest
import uuid
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT.parents[2]/'scripts/round4')]
import agent_kit as kit
import forge_runner
import maroo
from eth_utils import keccak
import gas_budget_guard as gg
import demand_pilot_guard as dg
import recurring_trade_guard as rg

TO = '0x' + '44' * 20
GAS_EST, PRICE = 21000, 10**9
PADDED = GAS_EST * 12 // 10
GAS_WEI = PADDED * PRICE
PERM = {'wallet': ['pay'], 'identity': ['shop'], 'pay_limit': 10**6}
LOGIC = b'# approved safe_restock_100 fixture\n'
LOGIC_SHA = hashlib.sha256(LOGIC).hexdigest()
A, B, C = rg.ELIGIBLE_SKUS_ORDERED
T0 = 1_800_000_000 - 1_800_000_000 % rg.REVIEW_SECONDS + 60
FIXTURES = HERE / 'fixture-runs'


class Clock:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class FakeRpc:
    def __init__(self, status='0x1', send_error=None, advance_nonce=True):
        self.raws, self.status, self.send_error, self.nonce, self.advance = [], status, send_error, 5, advance_nonce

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
            self.nonce += self.advance
            return '0x' + keccak(raw).hex()
        if method == 'eth_getTransactionReceipt':
            return {'status': self.status}
        raise AssertionError(method)


def new_root():
    root = FIXTURES / uuid.uuid4().hex
    (root / 'tools' / rg.TOOL).mkdir(parents=True)
    (root / 'tools' / rg.TOOL / 'logic.py').write_bytes(LOGIC)
    return root


def write_preintent(root, sku, seq, credits, now, qid=None, to=TO, data='0xab', prior=None, **over):
    x = dict(schema=rg.PREINTENT_SCHEMA, mandate_id=rg.MANDATE_ID, cycle_id=f'{sku}.c{seq}', sku=sku, cycle_seq=seq,
             units=1, quote_id=qid or f'q-{sku}-{seq}', credits=credits, wei=str(credits * rg.CREDIT_WEI), to=to,
             data=data, quote_requested_at=int(now) - 5, quote_expires_at=int(now) + 100,
             prior_settlement=prior if prior is not None else (None if seq == 1 else f'order-{sku}-{seq - 1}'))
    x.update(over)
    d = Path(root) / rg.PREINTENT_DIR
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"restock_intent_{x['cycle_id']}.json"
    p.write_text(json.dumps(x), encoding='utf-8')
    return p


class Base(unittest.TestCase):
    settled = None

    def setUp(self):
        self.root = new_root()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.clock = Clock()
        self.settled_calls = []
        self.keys = {'shop': maroo.Wallet.generate(), 'buyer': maroo.Wallet.generate()}
        self.init_id = rg.RecurringLedger(self.root).initialize()          # explicit parent provisioning (fixture)
        self.Signer = rg.recurring_signer(gg.guarded_signer(kit.Signer), kit.Signer, {LOGIC_SHA}, self.init_id,
                                          self.unit_settled, clock=self.clock)
        self.signer = self.Signer(self.keys, self.root)
        self.addCleanup(self.signer.http.server_close)
        self.addCleanup(self.signer.http.shutdown)
        self.rpc = FakeRpc()
        for p in (patch.object(maroo, 'rpc', self.rpc), patch.object(kit, 'log', lambda *a: None)):
            p.start()
            self.addCleanup(p.stop)

    def unit_settled(self, sku, prior_cycle_id, prior_settlement):
        self.settled_calls.append((sku, prior_cycle_id, prior_settlement))
        return prior_settlement is not None and not prior_settlement.startswith('UNSETTLED')

    def kit_for(self, tool=rg.TOOL, perm=PERM, testing=False):
        return forge_runner.Kit({'signer': self.signer.url, 'cap': self.signer.grant(tool, perm, 10)}, perm, testing)

    def buy(self, sku, seq, credits, wei=None, data='0xab', **kw):
        write_preintent(self.root, sku, seq, credits, self.clock(), data=data, **kw)
        return self.kit_for().pay(TO, credits * rg.CREDIT_WEI if wei is None else wei, data, role='shop')

    def next_review(self):
        self.clock.t += rg.REVIEW_SECONDS

    def snap(self):
        return rg.RecurringLedger(self.root).snapshot()

    def refused(self, fn, text):
        with self.assertRaises(Exception) as e:
            fn()
        self.assertIn(text, str(e.exception))


class Positives(Base):
    def test_one_cycle_signs_confirms_counts_padded_gas(self):
        tx = self.buy(A, 1, 9000)
        s = self.snap()
        self.assertEqual(tx, '0x' + keccak(self.rpc.raws[0]).hex())
        self.assertEqual(s['spent_wei'], 9000 * 10**15 + GAS_WEI)
        self.assertEqual([(i['cycle_id'], i['status'], i['outcome'], i['signed_hash']) for i in s['intents']],
                         [(f'{A}.c1', 'signed', 'confirmed', tx)])

    def test_same_sku_repeated_confirmed_cycles(self):
        for seq in (1, 2, 3):
            self.buy(A, seq, 1000)
            self.next_review()
        s = self.snap()
        self.assertEqual([(i['sku'], i['cycle_seq'], i['outcome']) for i in s['intents']],
                         [(A, 1, 'confirmed'), (A, 2, 'confirmed'), (A, 3, 'confirmed')])
        self.assertEqual(self.settled_calls, [(A, f'{A}.c1', f'order-{A}-1'), (A, f'{A}.c2', f'order-{A}-2')])
        self.assertEqual(len({r for r in self.rpc.raws}), 3)
        self.assertEqual(s['spent_wei'], 3 * (10**18 + GAS_WEI))       # resale never replenishes

    def test_exact_100_all_in_boundary_then_nothing_left(self):
        credits = (rg.CAP_WEI - GAS_WEI) // rg.CREDIT_WEI
        self.buy(A, 1, credits)
        self.assertLessEqual(self.snap()['spent_wei'], rg.CAP_WEI)
        self.next_review()
        self.refused(lambda: self.buy(B, 1, 1), 'exceeds remaining')
        self.assertEqual(len(self.rpc.raws), 1)

    def test_trusted_test_caps_and_testing_flag_never_sign(self):
        signed = []
        real = self.keys['shop'].account

        class Spy:
            address = real.address

            def sign_transaction(self, tx):
                signed.append(tx)
                return real.sign_transaction(tx)
        self.keys['shop'].account = Spy()
        write_preintent(self.root, A, 1, 100, self.clock())
        self.assertEqual(self.kit_for(testing=True).pay(TO, 10**17, '0xab', role='shop'), '0x' + '0' * 64)
        with self.signer.test_capabilities(True):
            k = self.kit_for()
        self.assertEqual(k.pay(TO, 10**17, '0xab', role='shop'), '0x' + '0' * 64)
        self.assertEqual((signed, self.rpc.raws, self.snap()['intents']), ([], [], []))


class Negatives(Base):
    def test_gas_upper_bound_pushes_over_100(self):
        credits = (rg.CAP_WEI - GAS_WEI) // rg.CREDIT_WEI + 1
        self.refused(lambda: self.buy(A, 1, credits), 'cap')
        self.assertEqual((self.rpc.raws, self.snap()['intents']), ([], []))

    def test_lifetime_cap_counts_across_cycles_after_confirmed_sales(self):
        half = (rg.CAP_WEI // 2 - GAS_WEI) // rg.CREDIT_WEI
        self.buy(A, 1, half)
        self.next_review()
        self.buy(A, 2, half)
        self.next_review()
        self.refused(lambda: self.buy(A, 3, 10), 'exceeds remaining')
        self.assertEqual(len(self.rpc.raws), 2)

    def test_same_sku_needs_prior_unit_settled_not_absent(self):
        self.buy(A, 1, 1000)
        self.next_review()
        self.refused(lambda: self.buy(A, 2, 1000, prior='UNSETTLED'), 'prior unit')
        os.remove(self.root / rg.PREINTENT_DIR / f'restock_intent_{A}.c2.json')
        self.refused(lambda: self.buy(A, 3, 1000), 'cycle_seq')            # skipping a cycle is not allowed
        os.remove(self.root / rg.PREINTENT_DIR / f'restock_intent_{A}.c3.json')
        self.refused(lambda: self.buy(A, 1, 1000, qid='q-new'), 'changed after admission')  # cannot overwrite old cycle
        self.assertEqual(len(self.rpc.raws), 1)

    def test_no_settlement_oracle_means_no_same_sku_rebuy(self):
        S = rg.recurring_signer(gg.guarded_signer(kit.Signer), kit.Signer, {LOGIC_SHA}, self.init_id, None,
                                clock=self.clock)
        s = S(self.keys, self.root)
        self.addCleanup(s.http.server_close)
        self.addCleanup(s.http.shutdown)
        self.signer = s
        self.buy(A, 1, 1000)
        self.next_review()
        self.refused(lambda: self.buy(A, 2, 1000), 'prior unit')
        os.remove(self.root / rg.PREINTENT_DIR / f'restock_intent_{A}.c2.json')
        self.next_review()
        self.buy(B, 1, 1000)                                               # different SKU first cycle still fine

    def test_one_purchase_per_review_window(self):
        self.buy(A, 1, 1000)
        self.refused(lambda: self.buy(B, 1, 1000), 'review window')
        self.next_review()
        self.buy(B, 1, 1000)

    def test_quote_and_nonce_replay_refused(self):
        self.buy(A, 1, 1000)
        self.next_review()
        self.refused(lambda: self.buy(B, 1, 1000, qid=f'q-{A}-1'), 'quote already used')
        os.remove(self.root / rg.PREINTENT_DIR / f'restock_intent_{B}.c1.json')
        self.rpc.nonce -= 1                                                 # stale nonce re-served by RPC
        self.refused(lambda: self.buy(B, 1, 1000, qid='q-fresh'), 'nonce already used')
        self.assertEqual(len(self.rpc.raws), 1)

    def test_ineligible_sku_multi_unit_and_bad_preintents(self):
        for over, text in ((dict(sku='Gdeadbeef', cycle_id='Gdeadbeef.c1'), 'not an eligible SKU'),
                           (dict(units=2), 'exactly one unit'),
                           (dict(cycle_id=f'{B}.c1'), 'cycle_id'),
                           (dict(quote_expires_at=int(self.clock()) + 200), '120 s'),
                           (dict(quote_expires_at=int(self.clock()) - 1), 'expired'),
                           (dict(mandate_id=dg.MANDATE_ID), 'not of this mandate'),
                           (dict(wei=str(999 * rg.CREDIT_WEI)), 'credits x credit_wei')):
            with self.subTest(over=over):
                for f in (self.root / rg.PREINTENT_DIR).glob('*'):
                    f.unlink()
                o = dict(over)
                write_preintent(self.root, o.pop('sku', A), 1, 1000, self.clock(), **o)
                self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), text)
        self.assertEqual((self.rpc.raws, self.snap()['intents']), ([], []))

    def test_two_pending_preintents_refused(self):
        write_preintent(self.root, B, 1, 1000, self.clock())
        self.refused(lambda: self.buy(A, 1, 1000), 'exactly one pending')

    def test_signed_payload_must_equal_request_and_preintent(self):
        for kw, text in ((dict(wei=1001 * rg.CREDIT_WEI), 'pre-cycle intent'),
                         (dict(data='0xac', ), 'pre-cycle intent')):
            with self.subTest(kw=kw):
                for f in (self.root / rg.PREINTENT_DIR).glob('*'):
                    f.unlink()
                if 'data' in kw:
                    write_preintent(self.root, A, 1, 1000, self.clock(), data='0xab')
                    self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xac', role='shop'), text)
                else:
                    self.refused(lambda: self.buy(A, 1, 1000, **kw), text)
        write_preintent(self.root, A, 1, 1000, self.clock(), to='0x' + '55' * 20)
        self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), 'pre-cycle intent')
        self.assertEqual(self.rpc.raws, [])

    def test_direct_payload_tampering_every_field(self):
        led = rg.RecurringLedger(self.root, expect_init_id=self.init_id, clock=self.clock)
        w = self.keys['shop']
        base = dict(chainId=gg.CHAIN_ID, nonce=9, to=TO, value=10**18, data=b'\xab', gas=PADDED, gasPrice=PRICE)
        expect = (TO, 10**18, b'\xab')
        write_preintent(self.root, A, 1, 1000, self.clock())
        for over, text in ((dict(chainId=1), 'wrong chain'), (dict(to='0x' + '66' * 20), 'kit.pay request'),
                           (dict(value=10**18 + 1), 'kit.pay request'), (dict(data=b'\xac'), 'kit.pay request'),
                           (dict(gas=0), 'gas'), (dict(gasPrice=-1), 'gasPrice'), (dict(nonce=True), 'nonce'),
                           (dict(extra=1), 'exactly a legacy')):
            with self.subTest(over=over):
                self.refused(lambda: led.sign(w.account, dict(base, **over), expect, LOGIC_SHA, self.unit_settled,
                                              []), text)
        self.assertEqual(self.snap()['intents'], [])

    def test_persisted_rows_immutable_every_column(self):
        self.buy(A, 1, 1000)
        con = sqlite3.connect(self.root / '.kit' / rg.DB_NAME)
        self.addCleanup(con.close)
        cols = [r[1] for r in con.execute('pragma table_info(intents)')]
        for col in cols:
            with self.subTest(col=col):
                self.assertRaises(sqlite3.IntegrityError, con.execute, f"update intents set {col} = '0' where id = 1")
        for sql in ('delete from intents', 'delete from outcomes', "update outcomes set tx_hash = '0x0'",
                    'delete from authority', "update authority set scope = 'x'"):
            with self.subTest(sql=sql):
                self.assertRaises(sqlite3.IntegrityError, con.execute, sql)

    def test_admitted_preintent_file_tamper_holds(self):
        self.buy(A, 1, 1000)
        self.next_review()
        p = self.root / rg.PREINTENT_DIR / f'restock_intent_{A}.c1.json'
        p.write_text(p.read_text(encoding='utf-8').replace(f'"quote_id": "q-{A}-1"', '"quote_id": "q-forged"'), encoding='utf-8')
        self.refused(lambda: self.buy(B, 1, 1000), 'changed after admission')
        p.unlink()
        self.refused(lambda: self.buy(C, 1, 1000), 'missing')

    def test_broadcast_failure_unknown_holds_forever(self):
        self.rpc.send_error = RuntimeError('connection reset')
        self.refused(lambda: self.buy(A, 1, 1000), 'connection reset')
        s = self.snap()
        self.assertEqual([(i['status'], i['outcome']) for i in s['intents']], [('signed', 'UNKNOWN')])
        self.assertEqual(s['spent_wei'], 10**18 + GAS_WEI)                 # never released on timeout
        self.rpc.send_error = None
        self.next_review()
        self.refused(lambda: self.buy(B, 1, 1000), 'no confirmed')
        self.next_review()
        self.clock.t += 10**6
        self.refused(lambda: self.buy(C, 1, 1000), 'no confirmed')

    def test_failed_receipt_and_unsigned_presign_hold(self):
        self.rpc.status = '0x0'
        self.refused(lambda: self.buy(A, 1, 1000), '')
        self.rpc.status = '0x1'
        self.next_review()
        self.refused(lambda: self.buy(B, 1, 1000), 'no confirmed')
        root2 = new_root()
        self.addCleanup(shutil.rmtree, root2, True)
        iid = rg.RecurringLedger(root2).initialize()
        led = rg.RecurringLedger(root2, expect_init_id=iid, clock=self.clock)

        class Boom:
            address = self.keys['shop'].address

            def sign_transaction(self, tx):
                raise RuntimeError('hsm offline')
        write_preintent(root2, A, 1, 1000, self.clock())
        tx = dict(chainId=gg.CHAIN_ID, nonce=1, to=TO, value=10**18, data=b'\xab', gas=PADDED, gasPrice=PRICE)
        self.refused(lambda: led.sign(Boom(), tx, (TO, 10**18, b'\xab'), LOGIC_SHA, None, []), 'hsm offline')
        self.assertEqual([(i['status'], i['outcome']) for i in led.snapshot()['intents']], [('presign', 'UNKNOWN')])
        self.clock.t += rg.REVIEW_SECONDS
        write_preintent(root2, B, 1, 1000, self.clock())
        tx2 = dict(tx, nonce=2)
        self.refused(lambda: led.sign(self.keys['shop'].account, tx2, (TO, 10**18, b'\xab'), LOGIC_SHA, None, []),
                     'no confirmed')

    def test_reconcile_requires_exact_signed_hash_receipt(self):
        self.rpc.send_error = RuntimeError('timeout')
        self.refused(lambda: self.buy(A, 1, 1000), 'timeout')
        h = self.snap()['intents'][0]['signed_hash']
        led = rg.RecurringLedger(self.root, expect_init_id=self.init_id)
        for rc in ({'status': '0x1', 'transactionHash': '0x' + '00' * 32}, {'status': '0x0', 'transactionHash': h},
                   {'status': 1, 'transactionHash': h}, None):
            with self.subTest(rc=rc):
                self.refused(lambda: led.reconcile_confirmed(1, rc), 'receipt')
        led.reconcile_confirmed(1, {'status': '0x1', 'transactionHash': h})
        self.assertEqual(self.snap()['intents'][0]['outcome'], 'confirmed')
        self.refused(lambda: led.reconcile_confirmed(1, {'status': '0x1', 'transactionHash': h}), 'receipt')

    def test_unapproved_logic_or_other_tool_cannot_select_100(self):
        write_preintent(self.root, A, 1, 1000, self.clock())
        (self.root / 'tools' / rg.TOOL / 'logic.py').write_bytes(LOGIC + b'# edited\n')
        self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), 'not parent-accepted')
        (self.root / 'tools' / rg.TOOL / 'logic.py').write_bytes(LOGIC)
        (self.root / 'tools' / 'other').mkdir()
        (self.root / 'tools' / 'other' / 'logic.py').write_bytes(LOGIC)
        cap = self.signer.grant('other', PERM, 10)
        for extra in ({}, {'tool': rg.TOOL, 'mandate_id': rg.MANDATE_ID, 'route': 'safe_restock_100', 'cap_wei': 10**30}):
            with self.subTest(extra=extra):
                self.refused(lambda: self.signer.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=10**18,
                                                         data='0xab', **extra)), 'gas guard')
        self.assertEqual((self.rpc.raws, self.snap()['intents']), ([], []))

    def test_buyer_role_and_bool_wei_refused(self):
        write_preintent(self.root, A, 1, 1000, self.clock())
        cap = self.signer.grant(rg.TOOL, PERM, 10)
        self.refused(lambda: self.signer.do(dict(cap=cap, op='pay', role='buyer', to=TO, wei=10**18)), 'shop wallet')
        self.refused(lambda: self.signer.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=True)), 'malformed')


class Authority(Base):
    def test_deleted_db_holds_and_reinit_is_not_the_activated_authority(self):
        db = self.root / '.kit' / rg.DB_NAME
        db.unlink()
        self.refused(lambda: self.buy(A, 1, 1000), 'not provisioned')
        self.assertFalse(db.exists())
        self.refused(lambda: rg.RecurringLedger(self.root).initialize(), 'already provisioned')   # marker remains
        rg.RecurringLedger(self.root).marker.unlink()
        rg.RecurringLedger(self.root).initialize()                         # an attacker/accident re-creates both
        self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), 'not the activated')
        self.assertEqual(self.rpc.raws, [])

    def test_missing_corrupt_or_foreign_marker_and_db_hold(self):
        m = rg.RecurringLedger(self.root).marker
        good = m.read_bytes()
        write_preintent(self.root, A, 1, 1000, self.clock())
        for bad, text in ((None, 'marker'), (b'{not json', 'marker'),
                          (json.dumps(dict(json.loads(good), scope='{}')).encode(), 'marker'),
                          (json.dumps(dict(json.loads(good), init_id='0' * 32)).encode(), 'marker')):
            with self.subTest(bad=bad):
                m.unlink(missing_ok=True)
                if bad is not None:
                    m.write_bytes(bad)
                self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), text)
        m.write_bytes(good)
        db = self.root / '.kit' / rg.DB_NAME
        dbb = db.read_bytes()
        db.write_bytes(b'garbage' * 100)
        self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), 'authority')
        db.write_bytes(dbb)
        con = sqlite3.connect(db)
        con.execute('drop trigger authority_no_update')
        con.execute("update authority set scope = 'foreign'")
        con.commit()
        con.close()
        self.refused(lambda: self.kit_for().pay(TO, 10**18, '0xab', role='shop'), 'authority')
        self.assertEqual(self.rpc.raws, [])

    def test_frozen_config_matches_owner_approval_exactly(self):
        approval = HERE / 'OWNER_APPROVAL.json'
        self.assertTrue(rg.approval_matches(approval))
        a = json.loads(approval.read_text(encoding='utf-8'))
        for k, v in (('additional_lifetime_cap_tokrw', 1000), ('resale_replenishes_budget', True),
                     ('initial_eligible_skus', [A, B, C, 'Gextra']), ('max_purchases_per_review', 2)):
            p = self.root / 'approval.json'
            p.write_text(json.dumps(dict(a, **{k: v})), encoding='utf-8')
            self.assertFalse(rg.approval_matches(p), k)
        with self.assertRaises(Exception):
            rg.CONFIG.cap_wei = 10**30
        self.assertEqual((rg.CAP_WEI, rg.TOOL, rg.DB_NAME), (100 * 10**18, 'safe_restock_100',
                                                              'recurring_trade_100_v1.sqlite3'))

    def test_factory_requires_gas_guarded_base_and_exact_pins(self):
        self.assertRaises(gg.GuardRejected, rg.recurring_signer, kit.Signer, kit.Signer, {LOGIC_SHA}, self.init_id,
                          None)
        self.assertRaises(gg.GuardRejected, rg.recurring_signer, gg.guarded_signer(kit.Signer), kit.Signer,
                          {'abc'}, self.init_id, None)
        self.assertRaises(gg.GuardRejected, rg.recurring_signer, gg.guarded_signer(kit.Signer), kit.Signer,
                          {LOGIC_SHA}, '', None)

    def test_old_50_route_still_delegated_and_old_ledger_bytes_preserved(self):
        root = new_root()
        self.addCleanup(shutil.rmtree, root, True)
        (root / 'tools' / dg.TOOL).mkdir()
        (root / 'tools' / dg.TOOL / 'logic.py').write_bytes(LOGIC)
        old_id = dg.DemandLedger(root).initialize()
        (root / '.kit' / gg.DB_NAME).write_bytes(b'old-20-ledger-fixture-bytes')
        new_id = rg.RecurringLedger(root).initialize()
        before = {p.name: p.read_bytes() for p in (root / '.kit').iterdir() if 'recurring' not in p.name}
        D = dg.demand_signer(gg.guarded_signer(kit.Signer), kit.Signer, {LOGIC_SHA}, lambda s: True, old_id)
        S = rg.recurring_signer(D, kit.Signer, {LOGIC_SHA}, new_id, self.unit_settled, clock=self.clock)
        s = S(self.keys, root)
        self.addCleanup(s.http.server_close)
        self.addCleanup(s.http.shutdown)
        self.assertTrue(S.demand_guard and S.gas_budget_guard and S.recurring_guard)
        write_preintent(root, A, 1, 1000, self.clock())
        self.signer = s
        self.kit_for().pay(TO, 10**18, '0xab', role='shop')                # new 100 route signs
        self.assertEqual(rg.RecurringLedger(root).snapshot()['intents'][0]['outcome'], 'confirmed')
        k = forge_runner.Kit({'signer': s.url, 'cap': s.grant(dg.TOOL, PERM, 10)}, PERM, False)
        self.refused(lambda: k.pay(TO, 10**18, '0xab', role='shop'), 'pending pre-payment intent')  # old route's own check
        after = {p.name: p.read_bytes() for p in (root / '.kit').iterdir() if 'recurring' not in p.name}
        self.assertEqual(before, after)
        self.assertEqual(dg.DemandLedger(root).snapshot()['intents'], [])

    def test_two_os_processes_single_fixed_ledger(self):
        credits = (rg.CAP_WEI - GAS_WEI) // rg.CREDIT_WEI      # each alone fits; both together cannot
        write_preintent(self.root, A, 1, credits, self.clock())
        procs = [subprocess.Popen([sys.executable, __file__, 'child', str(self.root), str(credits), str(n),
                                   str(self.clock())], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                 for n in (7, 8)]
        outs = [p.communicate(timeout=90) for p in procs]
        results = sorted(o[0].strip().splitlines()[-1] for o in outs)
        self.assertEqual(results[0], 'OK', outs)
        self.assertTrue(results[1].startswith('REFUSED'), outs)
        s = self.snap()
        self.assertEqual((len(s['intents']), s['intents'][0]['status']), (1, 'signed'))
        self.assertLessEqual(s['spent_wei'], rg.CAP_WEI)


def child(root, credits, nonce, now):
    w = maroo.Wallet.generate()
    tx = dict(chainId=gg.CHAIN_ID, nonce=nonce, to=TO, value=credits * rg.CREDIT_WEI, data=b'\xab', gas=PADDED,
              gasPrice=PRICE)
    led = rg.RecurringLedger(root, lock_timeout=30, clock=lambda: now)
    try:
        led.sign(w.account, tx, (TO, credits * rg.CREDIT_WEI, b'\xab'), LOGIC_SHA, None, [])
        print('OK')
    except (gg.GuardRejected, gg.GuardUnavailable) as e:
        print('REFUSED', e)


if __name__ == '__main__' and len(sys.argv) == 6 and sys.argv[1] == 'child':
    child(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), float(sys.argv[5]))
elif __name__ == '__main__':
    unittest.main()
