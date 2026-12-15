"""BUY_HOLD (hold_pending_registration) tests. Fixture-only: tmp sqlite, actual agent_kit.Signer.do -> maroo.pay with
ephemeral keys and a fake RPC, fake market HTTP, generated market cert key. No real auth, quote, network or pay."""
import base64
import json
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
KIT = ROOT.parents[2] / 'scripts/round4'
sys.path[:0] = [str(HERE), str(ROOT), str(KIT)]
import test_owner_batch as f  # noqa: E402
import owner_batch as ob  # noqa: E402
import native_transport as nt  # noqa: E402
import agent_kit  # noqa: E402
import maroo  # noqa: E402
import market_kit as mk  # noqa: E402
from eth_account import Account  # noqa: E402
from eth_utils import keccak  # noqa: E402

NOW = f.T0
SKU = 'Gnew1'


def snapshot(kind='goods', extra=()):
    return dict(collected_at=int(NOW), catalog=[dict(sku=SKU, name='fixture', category='fixture', list_price=1000,
                                                     kind=kind, shelf_hours=None), *extra])


def sign_cert(key, unit, kind='goods', expires_at=None, **over):
    c = dict(expires_at=expires_at, grade='A', kind=kind, shop=ob.CERT_SHOP, sku=SKU, supplied_at=int(NOW) - 5,
             unit=unit)
    c.update(over)
    return dict(cert=c, sig=base64.b64encode(key.sign(mk.canon(c))).decode())  # maroo.verify: std b64


class Market:
    """Fake market: /api/chain, /api/supply quote(402)/confirm, /api/inventory. Records every call."""

    def __init__(self, t, key, grade='A', kind='goods', expires_at=None, cert=None, inv_cert=None):
        self.t, self.key, self.grade, self.kind, self.exp = t, key, grade, kind, expires_at
        self.cert, self.inv_cert = cert, inv_cert          # callables (unit) -> cert wrapper override
        self.events, self.units, self.issued = [], [], {}

    class R:
        def __init__(self, s, d):
            self.status_code, self.d = s, d

        def json(self):
            return self.d

    def get(self, url, **kw):
        if url.endswith('/api/chain'):
            return self.R(200, {'credit_wei': 10**15})
        if url.endswith('/api/inventory'):
            return self.R(200, {'units': [dict(x) for x in self.units]})
        raise AssertionError(url)

    def post(self, url, json, **kw):
        assert url.endswith('/api/supply')
        if 'sku' in json:
            i = len([e for e in self.events if e[0] == 'quote']) + 1
            name = f'u-{i}'
            cert = self.cert(name) if self.cert else sign_cert(self.key, name, self.kind, self.exp)
            u = dict(sku=json['sku'], unit=name, kind=self.kind, grade=self.grade, expires_at=self.exp)
            if cert is not None:
                u['cert'] = cert
            self.issued[f'q{i}'] = u
            self.events.append(('quote', f'q{i}'))
            return self.R(402, {'quote': f'q{i}', 'total': 1000, 'goods': 1000, 'storage': 0, 'units': [u],
                                'expires_at': self.t + 90,
                                'pay': {'to': '0x' + '44' * 20, 'wei': str(10**18), 'data': '0xab'}})
        q = json['quote']
        self.events.append(('confirm', q))
        u = dict(self.issued[q])
        if self.inv_cert:
            u['cert'] = self.inv_cert(u)
        self.units.append(u)
        return self.R(200, {'ok': True})

    def n(self, kind):
        return len([e for e in self.events if e[0] == kind])


class Hold(unittest.TestCase):
    max_units = 30

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'fixture.sqlite3'
        self.con = f.make_db(self.db, False)
        ob.install(self.con, ob.ORIGINAL_INIT_ID, {'accepted': True, 'fixture': True}, NOW, anchor=f.ANCHOR)
        self.hold_proof = ob.install_hold(self.con, {'accepted': True, 'owner': ob.HOLD_OWNER_MESSAGE_ID}, NOW)
        ob.open_lease(self.con, 'L1', self.max_units, NOW, 3600)
        self.mkey = maroo.Wallet.generate()
        self.snap = snapshot()
        self.broadcasts, self.nonce = [], [0]
        cls = nt.batch_signer(agent_kit.Signer, self.db, lambda: NOW)
        s = cls.__new__(cls)
        s.keys, s.caps, s.batch_ledger = {'shop': maroo.Wallet(Account.create())}, {}, nt.BatchLedger(self.db,
                                                                                                    lambda: NOW)
        self.signer = s
        self.cap = s.grant(nt.BATCH_TOOL, {'wallet': ['pay'], 'identity': ['shop'], 'pay_limit': 100000}, 100)
        self.pay_fail = False

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def decide(self, snap=None, **kw):
        cat = ob.catalog_sha256(snap or self.snap)
        n = ob.issue_nonce(self.con, 'L1', cat, f.DEM, NOW)
        return ob.record_decision(self.con, f.decision('L1', n, catalog_snapshot_sha256=cat, **kw), NOW)

    def approval(self, did, **kw):
        a = dict(accepted=True, owner_message_id='1575912758547845241', parent_message_id='1575881874717548565',
                 approval_text='1 ㄱㄱ', clarification_option=1, acquisition_mode='hold_pending_registration',
                 provenance='parent_verified_owner_scope', decision_id=did,
                 catalog_snapshot_sha256=ob.catalog_sha256(self.snap), source_sha256=ob.source_sha256_now())
        a.update(kw)
        return a

    def kit(self, market):
        test = self

        class K:
            market = 'https://fixture.invalid'

            def token(self, role):
                return 'fixture-only'

            def address(self, role):          # AUTOBUY_RESUME_20261202: official kit API used by gas_preflight
                return test.signer.keys[role].address

            def pay(self, to, wei, data, role):
                if test.pay_fail:
                    raise TimeoutError
                return test.signer.do({'cap': test.cap, 'op': 'pay', 'role': role, 'to': to, 'wei': wei,
                                       'data': data})
        return nt.NativeKit(K(), market, lambda: NOW)

    def rpc_http(self, url, json=None, **kw):
        # AUTOBUY_RESUME_20261202: fake at the HTTP layer (like test_hold_run_approved_sdk) so the pinned official
        # maroo.pay/rpc sources stay intact for the gas preflight source pin.
        import httpx
        return httpx.Response(200, json={'jsonrpc': '2.0', 'id': json['id'], 'result': self.rpc(json['method'], *json['params'])},
                              request=httpx.Request('POST', url))

    def rpc(self, method, *args, **kw):
        if method == 'eth_estimateGas':
            return hex(21000)
        if method == 'eth_getTransactionCount':
            return hex(self.nonce[0])
        if method == 'eth_gasPrice':
            return hex(10**9)
        if method == 'eth_sendRawTransaction':
            h = '0x' + keccak(bytes.fromhex(args[0][2:])).hex()
            self.broadcasts.append(h)
            self.nonce[0] += 1
            return h
        if method == 'eth_getTransactionReceipt':
            return {'status': '0x1'}
        raise AssertionError(method)

    def run_(self, did, market=None, mode='hold_pending_registration', approval='default', snap='default',
             readiness=None):
        market = market or Market(NOW, self.mkey)
        kw = {}
        if mode is not None:
            kw['acquisition_mode'] = mode
        if mode == 'hold_pending_registration':
            kw['hold_approval'] = self.approval(did) if approval == 'default' else approval
            kw['catalog_snapshot'] = self.snap if snap == 'default' else snap
        with patch.object(maroo.httpx, 'post', self.rpc_http), patch.object(agent_kit, 'log', lambda *a: None), \
                patch.object(ob, 'hold_market_address', lambda: self.mkey.address):
            return ob.run_batch(self.con, self.kit(market), did, gas_reserve_credits=1, max_gas_wei=10**15,
                                fresh_budget=lambda: {'fresh': True, 'remaining_wei': ob.CAP_WEI},
                                readiness=readiness, clock=lambda: NOW, **kw), market

    def count(self, t):
        return self.con.execute(f'select count(*) from {t}').fetchone()[0]

    def assert_zero(self, market, quotes=False):
        if quotes:
            self.assertEqual(market.n('quote'), 0)
        self.assertEqual((self.count('batch_units'), self.count('batch_tx_intents'), len(self.broadcasts),
                          self.count('batch_hold_receipts')), (0, 0, 0, 0))

    def halts(self, did, msg, **kw):
        market = kw.pop('market', None) or Market(NOW, self.mkey)
        with self.assertRaises(ob.Halt) as cm:
            self.run_(did, market=market, **kw)
        self.assertIn(msg, str(cm.exception))
        return market


def never(*a):
    raise AssertionError('sell readiness must not be called in hold mode')


class TestAuthority(Hold):
    def test_raw_mode_without_approval_denied_zero_quote(self):
        did = self.decide()
        m = self.halts(did, 'hold_approval:shape', approval=None)
        self.assert_zero(m, quotes=True)
        m = self.halts(did, 'acquisition_mode_unknown', mode='hold')
        self.assert_zero(m, quotes=True)

    def test_forged_fields_denied_zero_quote(self):
        did = self.decide()
        for kw, msg in [(dict(owner_message_id='1575912758547845240'), 'owner_message_id'),
                        (dict(parent_message_id='x'), 'parent_message_id'),
                        (dict(approval_text='1'), 'approval_text'),
                        (dict(clarification_option=True), 'clarification_option'),
                        (dict(accepted=1), 'accepted'),
                        (dict(provenance='raw_cli'), 'provenance'),
                        (dict(decision_id=did + 1), 'decision_id'),
                        (dict(catalog_snapshot_sha256='0' * 64), 'catalog_snapshot_sha256'),
                        (dict(source_sha256={'owner_batch.py': '0' * 64, 'native_transport.py': '0' * 64}),
                         'source_sha256')]:
            with self.subTest(kw=kw):
                m = self.halts(did, msg, approval=self.approval(did, **kw))
                self.assert_zero(m, quotes=True)
        a = self.approval(did)
        a['extra'] = True
        self.assert_zero(self.halts(did, 'hold_approval:shape', approval=a), quotes=True)

    def test_valid_source_bound_approval_holds(self):
        r, m = self.run_(self.decide(proposed_purchase_qty=1), readiness=never)
        self.assertEqual(len(r), 1)
        self.assertEqual(m.n('quote'), 1)


class TestAdmission(Hold):
    def test_catalog_mismatch_zero(self):
        did = self.decide()
        changed = dict(self.snap, collected_at=self.snap['collected_at'] + 1)
        self.assert_zero(self.halts(did, 'catalog_snapshot_sha256_mismatch', snap=changed), quotes=True)
        self.assert_zero(self.halts(did, 'catalog_snapshot_shape', snap=None), quotes=True)

    def test_unsupported_kind_and_duplicate_sku_zero(self):
        for snap, msg in [(snapshot(kind='service'), 'unsupported_kind'),
                          (snapshot(extra=[dict(sku=SKU, kind='goods')]), 'sku_occurrences:2')]:
            with self.subTest(msg=msg):
                self.snap = snap
                did = self.decide(demand_source_id='d-' + msg)
                self.assert_zero(self.halts(did, msg), quotes=True)

    def test_food_kind_admitted(self):
        self.snap = snapshot(kind='food')
        r, _ = self.run_(self.decide(proposed_purchase_qty=1), market=Market(NOW, self.mkey, kind='food',
                                                                             expires_at=NOW + 7 * 86400))
        self.assertEqual(r[0]['state'], 'held_pending_registration')


class TestCertificate(Hold):
    def test_invalid_cert_zero_intent_pay(self):
        other = maroo.Wallet.generate()
        cases = [(lambda u: {'cert': {'unit': u}, 'sig': ''}, 'cert_binding'),
                 (lambda u: sign_cert(other, u), 'cert_signature'),
                 (lambda u: dict(sign_cert(self.mkey, u), cert=dict(sign_cert(self.mkey, u)['cert'],
                                                                     supplied_at=1)), 'cert_signature'),
                 (lambda u: sign_cert(self.mkey, 'u-999'), 'cert_binding'),
                 (lambda u: sign_cert(self.mkey, u, shop='evil'), 'cert_binding'),
                 (lambda u: sign_cert(self.mkey, u, kind='food'), 'cert_binding'),
                 (lambda u: sign_cert(self.mkey, u, expires_at=NOW + 99999), 'cert_expiry_binding')]
        for i, (cert, msg) in enumerate(cases):
            with self.subTest(msg=msg, i=i):
                did = self.decide(demand_source_id=f'd{i}')
                m = self.halts(did, f'hold_quote_certificate:{msg}', market=Market(NOW, self.mkey, cert=cert))
                self.assertEqual(m.n('quote'), 1)
                self.assert_zero(m)

    def test_quote_preview_without_cert_confirmed_signed_cert_required(self):
        market = Market(NOW, self.mkey, cert=lambda u: None,
                        inv_cert=lambda u: sign_cert(self.mkey, u['unit']))
        receipts, _ = self.run_(self.decide(proposed_purchase_qty=1), market=market)
        self.assertEqual(len(receipts), 1)
        self.assertFalse(receipts[0]['ready'])
        self.assertTrue(receipts[0]['certificate_verified'])
        self.assertEqual(self.count('batch_hold_receipts'), 1)

    def test_quote_and_confirm_without_cert_unknown_not_verified_hold(self):
        market = Market(NOW, self.mkey, cert=lambda u: None)
        self.halts(self.decide(), 'confirmed_facts_mismatch_UNKNOWN', market=market)
        self.assertEqual(self.con.execute('select status from batch_outcomes').fetchall(), [('unknown',)])
        self.assertEqual(self.count('batch_hold_receipts'), 0)
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)

    def test_post_confirm_uncertified_inventory_unknown_allstop(self):
        other = maroo.Wallet.generate()
        m = Market(NOW, self.mkey, inv_cert=lambda u: sign_cert(other, u['unit']))
        did = self.decide()
        self.halts(did, 'confirmed_facts_mismatch_UNKNOWN', market=m)
        self.assertEqual(self.con.execute('select status from batch_outcomes').fetchall(), [('unknown',)])
        self.assertEqual(self.count('batch_hold_receipts'), 0)
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)
        m2 = self.halts(self.decide(demand_source_id='d2'), 'UNKNOWN/unresolved')
        self.assertEqual(m2.n('quote'), 0)


class TestGate(Hold):
    def test_grade_expiry_negative_roi_zero(self):
        cases = [(dict(customer_conditions=dict(grade='A', max_credits=None, min_life_s=None)),
                  dict(grade='B')),
                 (dict(customer_conditions=dict(grade=None, max_credits=None, min_life_s=7200)),
                  dict(expires_at=NOW + 60)),
                 (dict(resale_credits=500), {})]
        for i, (dkw, mkw) in enumerate(cases):
            with self.subTest(i=i):
                did = self.decide(demand_source_id=f'g{i}', **dkw)
                m = self.halts(did, 'quote_gate:', market=Market(NOW, self.mkey, **mkw))
                self.assert_zero(m)


class TestHoldExecution(Hold):
    def test_two_same_sku_held_real_signer_fakerpc(self):
        r, m = self.run_(self.decide(), readiness=never)
        self.assertEqual([x['unit_index'] for x in r], [1, 2])
        self.assertTrue(all(x['ready'] is False and x['state'] == 'held_pending_registration'
                            and x['certificate_verified'] is True for x in r))
        self.assertEqual([e[1] for e in m.events], ['q1', 'q1', 'q2', 'q2'])
        self.assertEqual(len(self.broadcasts), 2)
        self.assertEqual(self.broadcasts, [x['tx'] for x in r])
        rows = self.con.execute('select unit_index, state, ready, tx_hash from batch_hold_receipts order by id')
        self.assertEqual(rows.fetchall(), [(1, 'held_pending_registration', 0, r[0]['tx']),
                                           (2, 'held_pending_registration', 0, r[1]['tx'])])
        self.assertEqual(self.con.execute("select count(*) from batch_outcomes where status = 'confirmed'")
                         .fetchone()[0], 2)
        st = ob.ledger_status(self.con)
        self.assertEqual((st['unresolved'], st['committed_wei']), (0, 2 * (10**18 + 10**15)))
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("update batch_hold_receipts set ready = 1")
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("delete from batch_hold_receipts")

    def test_qty_above_20_no_arbitrary_cap(self):
        r, m = self.run_(self.decide(proposed_purchase_qty=21))
        self.assertEqual(len(r), 21)
        self.assertEqual(len(self.broadcasts), 21)
        self.assertEqual(self.count('batch_hold_receipts'), 21)

    def test_pay_unknown_allstop(self):
        self.pay_fail = True
        did = self.decide()
        m = self.halts(did, 'pay_outcome_UNKNOWN')
        self.assertEqual((m.n('quote'), m.n('confirm'), len(self.broadcasts)), (1, 0, 0))
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)
        self.pay_fail = False
        m2 = self.halts(self.decide(demand_source_id='d2'), 'UNKNOWN/unresolved')
        self.assertEqual(m2.n('quote'), 0)
        self.assertEqual(self.count('batch_hold_receipts'), 0)


class TestDefaultModeUnchanged(Hold):
    def test_sell_ready_still_strict(self):
        did = self.decide()
        m = self.halts(did, 'checkout_prepay_readiness_missing', mode=None, readiness=lambda s, x: 'unregistered')
        self.assert_zero(m, quotes=True)
        m = self.halts(did, 'readiness_callback_missing', mode=None)
        self.assert_zero(m, quotes=True)
        with self.assertRaises(ob.Halt) as cm:
            ob.run_batch(self.con, f.FakeKit(lambda: NOW), did, gas_reserve_credits=1, max_gas_wei=0,
                         fresh_budget=lambda: {}, readiness=lambda *a: True, hold_approval=self.approval(did))
        self.assertIn('hold_inputs_without_hold_mode', str(cm.exception))

    def test_hold_requires_native_kit(self):
        did = self.decide()
        with self.assertRaises(ob.Halt) as cm:
            ob.run_batch(self.con, f.FakeKit(lambda: NOW), did, gas_reserve_credits=1, max_gas_wei=0,
                         fresh_budget=lambda: {}, acquisition_mode=ob.HOLD_MODE, hold_approval=self.approval(did),
                         catalog_snapshot=self.snap)
        self.assertIn('hold_requires_native_kit', str(cm.exception))


class TestMigration(f.Base):
    def test_additive_migration_on_existing_batch_db(self):
        did = self.dec()
        self.run_(did)                                   # existing fixture route: 2 confirmed units
        names = ob._tables(self.con)
        schema0 = sorted(self.con.execute('select type, name, sql from sqlite_master'))
        rows0 = (ob._money_snapshot(self.con, names), ob._batch_snapshot(self.con, names))
        with self.assertRaises(ob.Halt):
            ob.install_hold(self.con, {'accepted': False}, self.t)
        proof = ob.install_hold(self.con, {'accepted': True}, self.t)
        self.assertEqual(proof['rows_sha256_before'], proof['rows_sha256_after'])
        self.assertEqual(rows0, (ob._money_snapshot(self.con, names), ob._batch_snapshot(self.con, names)))
        self.assertTrue(set(schema0) <= set(self.con.execute('select type, name, sql from sqlite_master')))
        self.assertTrue(ob.hold_installed(self.con))
        with self.assertRaises(ob.Halt):
            ob.install_hold(self.con, {'accepted': True}, self.t)
        with self.assertRaises(sqlite3.IntegrityError):
            self.con.execute("update batch_units set status = 'presign'")
        with self.assertRaises(sqlite3.IntegrityError):       # receipts only for confirmed signed units
            self.con.execute("insert into batch_hold_receipts(unit_id, decision_id, unit_index, sku, quote_id, "
                             "tx_hash, state, ready, acquisition_mode, facts, facts_sha256, cert, cert_sha256, "
                             "approval, approval_sha256, catalog_snapshot_sha256, recorded) values "
                             "(1, ?, 1, 'Gnew1', 'q1', 'bad', 'held_pending_registration', 0, "
                             "'hold_pending_registration', x'', '', x'', '', x'', '', '', 0)", (did,))

    def test_hold_mode_refused_without_migration(self):
        did = self.dec()
        with self.assertRaises(ob.Halt) as cm:
            ob.run_batch(self.con, type('N', (), {'native': True})(), did, gas_reserve_credits=1, max_gas_wei=0,
                         fresh_budget=lambda: {}, acquisition_mode=ob.HOLD_MODE, hold_approval={},
                         catalog_snapshot={})
        self.assertIn('hold_ledger_not_installed', str(cm.exception))


class TestParentHardening(Hold):
    def test_hold_receipt_write_failure_keeps_unknown_liability(self):
        did = self.decide()
        with patch.object(ob, '_record_hold', side_effect=sqlite3.OperationalError('disk fixture')):
            with self.assertRaises(Exception):
                self.run_(did)
        self.assertEqual(len(self.broadcasts), 1)
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)
        self.assertEqual(self.count('batch_hold_receipts'), 0)
        m = self.halts(did, 'UNKNOWN/unresolved')
        self.assertEqual(m.n('quote'), 0)

    def test_fresh_budget_rechecked_each_unit_and_bounds_held_spend(self):
        did = self.decide()
        calls = []
        def budget():
            calls.append(len(calls))
            return {'fresh': True, 'remaining_wei': ob.CAP_WEI if len(calls) == 1 else 0}
        with patch.object(maroo.httpx, 'post', self.rpc_http), patch.object(agent_kit, 'log', lambda *a: None), \
                patch.object(ob, 'hold_market_address', lambda: self.mkey.address):
            m = Market(NOW, self.mkey)
            with self.assertRaisesRegex(ob.Halt, 'insufficient_remaining_budget'):
                ob.run_batch(self.con, self.kit(m), did, gas_reserve_credits=1, max_gas_wei=10**15,
                             fresh_budget=budget, clock=lambda: NOW, acquisition_mode=ob.HOLD_MODE,
                             hold_approval=self.approval(did), catalog_snapshot=self.snap)
        self.assertEqual(len(calls), 2)
        self.assertEqual((self.count('batch_hold_receipts'), len(self.broadcasts)), (1, 1))
        self.assertEqual(ob.ledger_status(self.con)['committed_wei'], 10**18 + 10**15)
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 0)
        self.assertIsNone(self.con.execute('select customer_explicit_qty from batch_decisions').fetchone()[0])

    def test_confirmed_food_life_is_rechecked_at_confirmation_time(self):
        self.snap = snapshot(kind='food')
        did = self.decide(proposed_purchase_qty=1,
                          customer_conditions=dict(grade='A', max_credits=None, min_life_s=60))
        now = [NOW]
        m = Market(NOW, self.mkey, kind='food', expires_at=NOW + 60)
        native = self.kit(m)
        confirm = native.confirm
        def delayed_confirm(q, tx):
            facts = confirm(q, tx)
            now[0] += 1
            return facts
        native.confirm = delayed_confirm
        with patch.object(maroo.httpx, 'post', self.rpc_http), patch.object(agent_kit, 'log', lambda *a: None), \
                patch.object(ob, 'hold_market_address', lambda: self.mkey.address):
            with self.assertRaisesRegex(ob.Halt, 'confirmed_facts_mismatch_UNKNOWN'):
                ob.run_batch(self.con, native, did, gas_reserve_credits=1, max_gas_wei=10**15,
                             fresh_budget=lambda: {'fresh': True, 'remaining_wei': ob.CAP_WEI},
                             clock=lambda: now[0], acquisition_mode=ob.HOLD_MODE,
                             hold_approval=self.approval(did), catalog_snapshot=self.snap)
        self.assertEqual(ob.ledger_status(self.con)['unresolved'], 1)
        self.assertEqual(self.count('batch_hold_receipts'), 0)

    def test_unregistered_held_sku_cannot_enter_existing_publisher(self):
        import os
        import types
        new = 'Gbadc0ffe'
        activation = json.loads((ROOT / ob.CHECKOUT_ACTIVATION_REL).read_text(encoding='utf8'))
        self.assertNotIn(new, activation['checkout_registry'])
        self.assertIsNot(ob.checkout_readiness(ROOT)(new), True)
        reader = ob._load('hold_parent_price_reader', ROOT / 'price_reader.py')
        self.assertIsNone(reader.price_for(ROOT, new, legacy=None))
        publisher_path = ROOT / 'evaluation/market-pricing-claude/frozen-publisher26.py'
        publisher = ob._load('hold_parent_frozen_publisher', publisher_path)
        kit = types.SimpleNamespace(market='https://fixture.invalid', name=ob.CERT_SHOP,
                                    token=lambda role: 'fixture-only')
        unit = dict(sku=new, unit='u-held', kind='goods', grade='A', expires_at=None,
                    cert=sign_cert(self.mkey, 'u-held', sku=new))
        response = Market.R(200, {'items': [dict(sku=new, name='held not registered')]})
        old = os.getcwd()
        try:
            os.chdir(ROOT)
            with patch.object(publisher.httpx, 'get', return_value=response):
                self.assertEqual(publisher.extras(kit, {'units': [unit]}, ob.CREDIT_WEI), [])
        finally:
            os.chdir(old)

    def test_authenticated_cert_grade_mismatch_zero_intent(self):
        did = self.decide(proposed_purchase_qty=1,
                          customer_conditions=dict(grade='B', max_credits=None, min_life_s=None))
        # Authentic market signature for A must not authenticate a supplied B quote.
        m = Market(NOW, self.mkey, grade='B')
        with self.assertRaisesRegex(ob.Halt, 'cert_grade_binding'):
            self.run_(did, market=m)
        self.assert_zero(m)


if __name__ == '__main__':
    unittest.main()
