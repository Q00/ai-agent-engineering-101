"""python3 -I ops/test_multi_checkout_guard.py: regression & TDD tests for W-20261205-0905
(prevent overwriting an open unpaid checkout of another SKU in the same A2A task)."""
import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
R4 = HERE.parent
KIT_DIR = R4.parents[2] / 'scripts' / 'round4'
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / 'tools_src' / 'private_checkout'))
sys.path.insert(0, str(KIT_DIR))

import logic as pc  # noqa: E402
import agent_kit_records as rec  # noqa: E402


class FakeKit:
    testing = True

    def __init__(self, name='nocha12', shop='0x' + '1' * 40):
        self.name = name
        self.shop_url = 'https://shop.example'
        self._shop = shop

    def address(self, role):
        return self._shop

    def sign_jwt(self, payload, role):
        body = json.dumps(payload, sort_keys=True, separators=(',', ':'))
        sig = hashlib.sha256(body.encode()).hexdigest()[:32]
        return 'hdr.' + body.encode().hex()[:40] + '.' + sig


def make_unit(uid, sku, grade='B', cost=2000, name='상품'):
    return {
        'unit': uid, 'sku': sku, 'name': name, 'kind': 'food',
        'cost': cost, 'grade': grade, 'expires_at': None,
        'cert': {'unit': uid, 'grade': grade},
    }


class MultiCheckoutGuardLogicTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        os.makedirs('logs', exist_ok=True)
        self.kit = FakeKit()
        self.shop = self.kit.address('shop')
        self.u1 = make_unit('u-111111111111', 'G11111111', 'B', 3000, '계란 20구')
        self.u1b = make_unit('u-111111111112', 'G11111111', 'B', 3000, '계란 20구')
        self.u1c = make_unit('u-111111111113', 'G11111111', 'C', 2000, '계란 20구')
        self.u2 = make_unit('u-222222222222', 'G22222222', 'C', 1800, '취나물')
        self.inv = {'wallet': self.shop, 'units': [self.u1, self.u1b, self.u1c, self.u2]}

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def _base(self, **kw):
        d = {
            'op': 'create', 'unit': self.u1['unit'], 'price': 4500, 'task': 't-multi',
            'warranty_hours': 0, 'claim': 'B', 'order': 't-multi', 'inquiry_task': 't-multi',
            '_inventory': self.inv, '_registered': self.shop,
        }
        d.update(kw)
        return d

    def _rows(self):
        p = Path('logs/checkouts.test.jsonl')
        if not p.exists():
            return []
        return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]

    def test_blocks_second_sku_while_first_unpaid_in_same_task(self):
        r1 = pc.run(self._base(), self.kit)
        self.assertTrue(r1['ok'], r1)
        before = self._rows()
        r2 = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-2'), self.kit)
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertNotIn('checkout_jwt', r2)
        oc = r2.get('open_checkout')
        self.assertIsInstance(oc, dict, r2)
        self.assertEqual(oc.get('order'), 't-multi')
        self.assertEqual(oc.get('sku'), 'G11111111')
        self.assertEqual(oc.get('unit'), self.u1['unit'])
        self.assertEqual(oc.get('price'), 4500)
        self.assertEqual(len(self._rows()), len(before), 'no new checkout row on refusal')

    def test_allows_second_sku_once_first_unit_sold(self):
        r1 = pc.run(self._base(), self.kit)
        self.assertTrue(r1['ok'], r1)
        inv_after = {'wallet': self.shop, 'units': [self.u1b, self.u1c, self.u2]}
        r2 = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-2',
                               _inventory=inv_after), self.kit)
        self.assertTrue(r2['ok'], r2)
        self.assertEqual(r2['payload']['item'], 'G22222222')

    def test_allows_second_sku_when_first_is_dead_or_waived(self):
        for ev_name, extra in (
            ('delivery_waived', {}),
            ('delivery_overdue', {}),
            ('settled', {'settlement_bound': True, 'tx_hash': '0x' + 'a' * 64}),
            ('delivery_bound', {'can_attach_at_issue_return': False}),
        ):
            with self.subTest(event=ev_name):
                open('logs/checkouts.test.jsonl', 'w', encoding='utf-8').close()
                task = 't-dead-' + ev_name
                r1 = pc.run(self._base(task=task, inquiry_task=task, order=task), self.kit)
                self.assertTrue(r1['ok'], r1)
                hx, _ = pc.digest(r1['checkout_jwt'])
                with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
                    row = {'event': ev_name, 'order': task, 'digest_hex': hx, 'ts': int(time.time())}
                    row.update(extra)
                    f.write(json.dumps(row) + '\n')
                r2 = pc.run(self._base(task=task, inquiry_task=task, unit=self.u2['unit'],
                                       claim='C', price=3000, order=task + '-2'), self.kit)
                self.assertTrue(r2['ok'], r2)
                # clean up r2 so subtests stay independent
                hx2, _ = pc.digest(r2['checkout_jwt'])
                with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'event': 'settled', 'order': task + '-2', 'digest_hex': hx2, 'tx_hash': '0x' + 'b' * 64, 'settlement_bound': True,
                                        'ts': int(time.time())}) + '\n')

    def test_allows_second_sku_after_hold_expires(self):
        old_ts = int(time.time()) - pc.HOLD - 5
        with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({
                'event': 'issued', 'ts': old_ts, 'order': 't-exp', 'unit': self.u1['unit'],
                'sku': 'G11111111', 'price': 4500, 'grade': 'B', 'warranty_hours': 0,
                'digest_hex': 'a' * 64, 'holder': 't-exp',
            }) + '\n')
        r2 = pc.run(self._base(task='t-exp', inquiry_task='t-exp', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-exp-2'), self.kit)
        self.assertTrue(r2['ok'], r2)

    def test_does_not_block_other_task(self):
        r1 = pc.run(self._base(task='t-a', inquiry_task='t-a', order='t-a'), self.kit)
        self.assertTrue(r1['ok'], r1)
        r2 = pc.run(self._base(task='t-b', inquiry_task='t-b', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-b'), self.kit)
        self.assertTrue(r2['ok'], r2)

    def test_does_not_block_same_sku_reissue_or_switch(self):
        r1 = pc.run(self._base(task='t-same', inquiry_task='t-same', order='t-same'), self.kit)
        self.assertTrue(r1['ok'], r1)
        # Same unit reissue
        r_re = pc.run(self._base(task='t-same', inquiry_task='t-same', order='t-same-2'), self.kit)
        self.assertTrue(r_re['ok'], r_re)
        # Same SKU, different unit (expiry switch / duplicate_of)
        r_u2 = pc.run(self._base(task='t-same', inquiry_task='t-same', unit=self.u1b['unit'], order='t-same-3'), self.kit)
        self.assertTrue(r_u2['ok'], r_u2)
        # Same SKU, grade change B -> C
        r_gc = pc.run(self._base(task='t-same', inquiry_task='t-same', unit=self.u1c['unit'],
                                 claim='C', price=3200, order='t-same-4'), self.kit)
        self.assertTrue(r_gc['ok'], r_gc)

    def test_replace_unpaid_succeeds_when_unpaid_and_releases_hold(self):
        r1 = pc.run(self._base(task='t-rep', inquiry_task='t-rep', order='t-rep'), self.kit)
        self.assertTrue(r1['ok'], r1)
        # Before replacement, another customer cannot take u1 directly (u1 is held)
        other_inv = {'wallet': self.shop, 'units': [self.u1, self.u2]}
        held = pc.run(self._base(task='t-other', inquiry_task='t-other', order='t-other',
                                 _inventory=other_inv), self.kit)
        self.assertFalse(held['ok'])
        self.assertEqual(held.get('code'), 'unit_held', held)
        # Now customer declines u1 and asks for u2 -> replace_unpaid=True
        r2 = pc.run(self._base(task='t-rep', inquiry_task='t-rep', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-rep-2', replace_unpaid=True,
                               _chain_paid=[]), self.kit)
        self.assertTrue(r2['ok'], r2)
        rows = self._rows()
        replaced_rows = [x for x in rows if x.get('event') == 'replaced' and x.get('order') == 't-rep']
        self.assertEqual(len(replaced_rows), 1, rows)
        self.assertEqual(replaced_rows[0].get('replaced_by'), 't-rep-2')
        # u1 hold should now be released for other customers
        other_ok = pc.run(self._base(task='t-other', inquiry_task='t-other', order='t-other-2',
                                     _inventory=other_inv), self.kit)
        self.assertTrue(other_ok['ok'], other_ok)

    def test_replace_unpaid_refused_if_first_paid_on_chain(self):
        r1 = pc.run(self._base(task='t-paid', inquiry_task='t-paid', order='t-paid'), self.kit)
        self.assertTrue(r1['ok'], r1)
        hx1, _ = pc.digest(r1['checkout_jwt'])
        tx = '0x' + 'a' * 64
        r2 = pc.run(self._base(task='t-paid', inquiry_task='t-paid', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-paid-2', replace_unpaid=True,
                               _chain_paid=[{'ok': True, 'input': hx1, 'tx': tx}]), self.kit)
        # survey-fix-1208 P1: a paid (tx confirmed) earlier SKU no longer blocks; it is never replaced either
        self.assertTrue(r2['ok'], r2)
        rows = self._rows()
        self.assertFalse(any(x.get('event') == 'replaced' for x in rows), rows)
        self.assertTrue(any(x.get('event') == 'issued' and x.get('order') == 't-paid-2' for x in rows), rows)

    def test_replace_unpaid_fail_closed_when_chain_unavailable(self):
        r1 = pc.run(self._base(task='t-rpc', inquiry_task='t-rpc', order='t-rpc'), self.kit)
        self.assertTrue(r1['ok'], r1)
        r2 = pc.run(self._base(task='t-rpc', inquiry_task='t-rpc', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-rpc-2', replace_unpaid=True,
                               _chain_paid=None), self.kit)
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertEqual(r2.get('chain_read'), 'unavailable', r2)
        rows = self._rows()
        self.assertFalse(any(x.get('event') == 'replaced' for x in rows), rows)

    def test_same_turn_blocks_even_with_replace_unpaid(self):
        r1 = pc.run(self._base(task='t-turn', inquiry_task='t-turn', order='t-turn'), self.kit)
        self.assertTrue(r1['ok'], r1)
        hx1, _ = pc.digest(r1['checkout_jwt'])
        r2 = pc.run(self._base(task='t-turn', inquiry_task='t-turn', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-turn-2', replace_unpaid=True,
                               same_turn_digests=[hx1], _chain_paid=[]), self.kit)
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertTrue(r2.get('same_turn'), r2)
        self.assertFalse(any(x.get('event') == 'replaced' for x in self._rows()))

    def test_replace_unpaid_validation(self):
        r_bad = pc.run(self._base(replace_unpaid='true'), self.kit)
        self.assertFalse(r_bad['ok'], r_bad)
        r_both = pc.run(self._base(resend=True, replace_unpaid=True), self.kit)
        self.assertFalse(r_both['ok'], r_both)


    def test_failed_replacement_preserves_original_hold_and_guard(self):
        # [I1] If replacement checkout is delivery_waived, original u1 remains held & open
        r1 = pc.run(self._base(), self.kit)
        self.assertTrue(r1['ok'], r1)
        r2 = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-2',
                               replace_unpaid=True), self.kit)
        self.assertTrue(r2['ok'], r2)
        hx2, _ = pc.digest(r2['checkout_jwt'])
        with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'event': 'delivery_waived', 'order': 't-multi-2', 'digest_hex': hx2,
                                'ts': int(time.time())}) + '\n')
        held = pc.run(self._base(order='t-other-1', inquiry_task='t-other', task='t-other', _inventory={'wallet': self.shop, 'units': [self.u1, self.u2]}), self.kit)
        self.assertFalse(held['ok'])
        self.assertEqual(held.get('code'), 'unit_held', held)
        blk = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-3'), self.kit)
        self.assertFalse(blk['ok'])
        self.assertEqual(blk.get('code'), 'unpaid_checkout_open', blk)

    def test_local_paid_or_sealed_evidence_without_replace_unpaid(self):
        # [I2] Local paid_seen returns paid=True even when replace_unpaid omitted; sealed sale stops blocking
        r1 = pc.run(self._base(), self.kit)
        self.assertTrue(r1['ok'], r1)
        hx1, _ = pc.digest(r1['checkout_jwt'])
        with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'event': 'paid_seen', 'order': 't-multi-1', 'unit': self.u1['unit'],
                                'digest_hex': hx1, 'tx_hash': '0x' + 'ab' * 32, 'ts': int(time.time())}) + '\n')
        # survey-fix-1208 P1: local paid_seen with its tx now lets item 2 through (it used to block until settled)
        r_paid = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-2'), self.kit)
        self.assertTrue(r_paid['ok'], r_paid)
        # Once sealed in sales, item 2 is allowed even if inv lags
        r_ok = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-2b',
                                 _sales=[{'sealed': True, 'checkout_digest_hex': hx1}]), self.kit)
        self.assertTrue(r_ok['ok'], r_ok)

    def test_default_block_detects_on_chain_payment_without_local_log(self):
        # [Codex I1] Even when replace_unpaid is omitted and no local paid_seen exists, on-chain payment returns paid=True
        r1 = pc.run(self._base(task='t-def-paid', inquiry_task='t-def-paid', order='t-def-paid'), self.kit)
        self.assertTrue(r1['ok'], r1)
        hx1, _ = pc.digest(r1['checkout_jwt'])
        tx = '0x' + 'c' * 64
        r_ok = pc.run(self._base(task='t-def-paid', inquiry_task='t-def-paid', unit=self.u2['unit'],
                                 claim='C', price=3000, order='t-def-paid-2',
                                 _chain_paid=[{'ok': True, 'input': hx1, 'tx': tx}]), self.kit)
        self.assertTrue(r_ok['ok'], r_ok)        # survey-fix-1208 P1: paid on chain (tx) -> item 2 issued
        # a paid one whose settle was refused (refund owed) still blocks, and the wrapper still says paid
        orig_pi = pc.payment_info
        try:
            pc.payment_info = lambda *a, **kw: {
                'checkouts': [{'order': 't-def-paid', 'unit': self.u1['unit'], 'digest_hex': hx1, 'paid': True,
                               'tx_hash': tx, 'settle_pending': False, 'refund_owed': True,
                               'refund_tx_hashes': [tx], 'payment_unattributed': False}],
                'chain_read': 'ok', 'market_read': 'no_buyer', 'open_market_orders': []}
            r2 = pc.run(self._base(task='t-def-paid', inquiry_task='t-def-paid', unit=self.u2['unit'],
                                   claim='C', price=3000, order='t-def-paid-3'), self.kit)
        finally:
            pc.payment_info = orig_pi
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertTrue(r2.get('paid'), r2)
        self.assertEqual(r2.get('tx_hash'), tx)
        wrapped = rec.held_result(r2)
        self.assertIsNotNone(wrapped)
        self.assertTrue(wrapped.get('paid'), wrapped)
        self.assertIn(rec.PAY_LINE, wrapped['error'])
        self.assertNotIn('아직 결제 완료되지 않은', wrapped['error'])
        self.assertNotIn('replace_unpaid', wrapped['error'])

    def test_default_block_fail_closed_when_chain_unavailable(self):
        # [Codex I1] When replace_unpaid is omitted and chain is unavailable, do not tell buyer it is unpaid
        r1 = pc.run(self._base(task='t-def-rpc', inquiry_task='t-def-rpc', order='t-def-rpc'), self.kit)
        self.assertTrue(r1['ok'], r1)
        r2 = pc.run(self._base(task='t-def-rpc', inquiry_task='t-def-rpc', unit=self.u2['unit'],
                               claim='C', price=3000, order='t-def-rpc-2', _chain_paid=None), self.kit)
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertEqual(r2.get('chain_read'), 'unavailable', r2)
        wrapped = rec.held_result(r2)
        self.assertIsNotNone(wrapped)
        self.assertEqual(wrapped.get('chain_read'), 'unavailable')
        self.assertNotIn('아직 결제 완료되지 않은', wrapped['error'])
        self.assertNotIn('replace_unpaid', wrapped['error'])

    def test_default_block_fail_closed_when_chain_partial(self):
        # [Codex I1] When replace_unpaid is omitted and chain_read is partial, do not describe checkout as unpaid
        r1 = pc.run(self._base(task='t-def-part', inquiry_task='t-def-part', order='t-def-part'), self.kit)
        self.assertTrue(r1['ok'], r1)
        orig_pi = pc.payment_info
        try:
            pc.payment_info = lambda *a, **kw: {
                'checkouts': [{'order': 't-def-part', 'unit': self.u1['unit'], 'paid': False, 'settle_pending': False}],
                'chain_read': 'partial', 'market_read': 'no_buyer', 'open_market_orders': [],
            }
            r2 = pc.run(self._base(task='t-def-part', inquiry_task='t-def-part', unit=self.u2['unit'],
                                   claim='C', price=3000, order='t-def-part-2'), self.kit)
        finally:
            pc.payment_info = orig_pi
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertEqual(r2.get('chain_read'), 'partial', r2)

    def test_replace_unpaid_rechecks_chain_after_prior_history_io(self):
        # If payment for item 1 confirms during prior-history network I/O, pre-sign recheck blocks replacement
        u2_prev = make_unit('u-222222222223', 'G22222222', 'C', 1800, '취나물')
        inv2 = {'wallet': self.shop, 'units': [self.u1, self.u1b, self.u1c, self.u2, u2_prev]}
        r_prev = pc.run(self._base(task='t-rechk', inquiry_task='t-rechk', unit=u2_prev['unit'],
                                   claim='C', price=3000, order='t-rechk-0', _inventory=inv2), self.kit)
        self.assertTrue(r_prev['ok'], r_prev)
        hx0, _ = pc.digest(r_prev['checkout_jwt'])
        with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps({'event': 'settled', 'order': 't-rechk-0', 'digest_hex': hx0, 'tx_hash': '0x' + 'c' * 64, 'settlement_bound': True,
                                'ts': int(time.time())}) + '\n')
        r1 = pc.run(self._base(task='t-rechk', inquiry_task='t-rechk', order='t-rechk-1', _inventory=inv2), self.kit)
        self.assertTrue(r1['ok'], r1)
        hx1, _ = pc.digest(r1['checkout_jwt'])
        tx = '0x' + 'd' * 64
        calls = {'n': 0}
        orig_pi = pc.payment_info
        def fake_pi(kit, args, rows, prior, now, *, local_only=False):
            calls['n'] += 1
            if calls['n'] >= 2 and any(r.get('digest_hex') == hx1 for r in prior):
                return {'checkouts': [{'order': 't-rechk-1', 'unit': self.u1['unit'], 'digest_hex': hx1,
                                       'paid': True, 'tx_hash': tx, 'settle_pending': True}],
                        'chain_read': 'ok', 'market_read': 'no_buyer', 'open_market_orders': []}
            return orig_pi(kit, args, rows, prior, now, local_only=local_only)
        try:
            pc.payment_info = fake_pi
            r2 = pc.run(self._base(task='t-rechk', inquiry_task='t-rechk', unit=self.u2['unit'],
                                   claim='C', price=3000, order='t-rechk-2', replace_unpaid=True,
                                   _inventory=inv2), self.kit)
        finally:
            pc.payment_info = orig_pi
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertTrue(r2.get('paid'), r2)
        self.assertEqual(r2.get('tx_hash'), tx)
        rows = self._rows()
        self.assertFalse(any(x.get('event') == 'replaced' for x in rows), rows)
        self.assertFalse(any(x.get('order') == 't-rechk-2' for x in rows), rows)

    def test_replace_unpaid_fail_closed_on_chain_partial(self):
        # [M2] chain_read == 'partial' refuses replacement
        r1 = pc.run(self._base(), self.kit)
        self.assertTrue(r1['ok'], r1)
        # Backdate r1 beyond PAY_SCAN_WINDOW (420s) while keeping within HOLD? Patch payment_info return directly
        orig_pi = pc.payment_info
        try:
            pc.payment_info = lambda *a, **kw: {'checkouts': [{'order': 't-multi-1', 'unit': self.u1['unit'], 'paid': False, 'settle_pending': False}], 'chain_read': 'partial', 'market_read': 'no_buyer', 'open_market_orders': []}
            r2 = pc.run(self._base(unit=self.u2['unit'], claim='C', price=3000, order='t-multi-2', replace_unpaid=True), self.kit)
        finally:
            pc.payment_info = orig_pi
        self.assertFalse(r2['ok'])
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open')
        self.assertEqual(r2.get('chain_read'), 'partial')


class PaidEarlierSkuTest(unittest.TestCase):
    """survey-fix-1208 P1+P2, the 12/07 03:11 김순임-ebef case: 독도사랑쌌5kg A 18,240 (u-0e47c06bf968) issued 03:11:01,
    paid 03:11:29 (tx 0x182857...), status paid:true settle_pending:true; then 배추김치 2kg C 5,870 (Gee21123c) was refused
    as unpaid_checkout_open and the customer left. A paid (tx confirmed) earlier SKU no longer blocks; an unpaid open
    one, a refused settle (refund owed) and an unconfirmed settle still do."""
    TASK = '99c2c9e4-33f2-470b-b800-c9a3fece1ba2'
    PAYTX = '0x182857132ee60a557149a55e271710311b115171505fb2d3a93b1228f2caf070'

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        os.makedirs('logs', exist_ok=True)
        self.kit = FakeKit()
        self.shop = self.kit.address('shop')
        self.rice = make_unit('u-0e47c06bf968', 'G08f8a849', 'A', 12000, '독도사랑쌌5kg')
        self.kimchi = make_unit('u-7c12a0b5e870', 'Gee21123c', 'C', 3500, '종가 배추김치 2kg')
        self.inv = {'wallet': self.shop, 'units': [self.rice, self.kimchi]}   # the sold rice unit not yet gone

    def tearDown(self):
        os.chdir(self.old_cwd)
        self.tmp.cleanup()

    def _args(self, unit, price, claim, order, **kw):
        d = {'op': 'create', 'unit': unit['unit'], 'price': price, 'task': self.TASK, 'warranty_hours': 0,
             'claim': claim, 'order': order, 'inquiry_task': self.TASK, 'buyer': '김순임-ebef',
             '_inventory': self.inv, '_registered': self.shop}
        d.update(kw)
        return d

    def _rice(self):
        r1 = pc.run(self._args(self.rice, 18240, 'A', self.TASK), self.kit)
        self.assertTrue(r1['ok'], r1)
        return pc.digest(r1['checkout_jwt'])[0]

    def _log(self, row):
        with open('logs/checkouts.test.jsonl', 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(row, ts=row.get('ts', int(time.time())))) + '\n')

    def _rows(self):
        p = Path('logs/checkouts.test.jsonl')
        return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()] if p.exists() else []

    def test_paid_settle_pending_rice_then_kimchi_is_issued(self):
        hx = self._rice()
        self._log({'event': 'paid_seen', 'order': self.TASK, 'unit': self.rice['unit'], 'digest_hex': hx,
                   'tx_hash': self.PAYTX})
        paid = [{'ok': True, 'input': hx, 'tx': self.PAYTX}]
        st = pc.run({'op': 'status', 'inquiry_task': self.TASK, '_inventory': self.inv, '_sales': [],
                     '_chain_paid': paid, '_ledger': []}, self.kit)['payment_info']['checkouts'][0]
        self.assertTrue(st['paid'] and st['settle_pending'] and st['tx_hash'] == self.PAYTX, st)   # the 03:11:42 state
        r2 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-2', _chain_paid=paid, _ledger=[]), self.kit)
        self.assertTrue(r2['ok'], r2)
        self.assertEqual(r2['payload']['item'], 'Gee21123c')
        self.assertEqual(r2['payload']['price'], 5870)
        self.assertFalse(any(x.get('event') == 'replaced' for x in self._rows()))      # the paid rice is never replaced
        # replace_unpaid changes nothing for a paid one: issued, rice kept
        r3 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-3', replace_unpaid=True, _chain_paid=paid,
                               same_turn_digests=[]), self.kit)
        self.assertFalse(any(x.get('event') == 'replaced' and x.get('order') == self.TASK for x in self._rows()), r3)

    def test_unpaid_open_rice_still_blocks_kimchi(self):
        self._rice()
        r2 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-2', _chain_paid=[]), self.kit)
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertNotIn('paid', r2)
        self.assertEqual(r2['open_checkout']['unit'], self.rice['unit'])

    def test_settle_posted_without_confirmed_payment_still_blocks(self):
        hx = self._rice()
        self._log({'event': 'settle_sent', 'order': self.TASK, 'digest_hex': hx, 'tx_hash': self.PAYTX})
        r2 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-2', _chain_paid=[]), self.kit)
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)

    def test_refused_settle_refund_owed_still_blocks(self):
        hx = self._rice()
        orig_pi = pc.payment_info
        try:
            pc.payment_info = lambda *a, **kw: {
                'checkouts': [{'order': self.TASK, 'unit': self.rice['unit'], 'digest_hex': hx, 'paid': True,
                               'tx_hash': self.PAYTX, 'settle_pending': False, 'refund_owed': True,
                               'refund_tx_hashes': [self.PAYTX], 'payment_unattributed': False}],
                'chain_read': 'ok', 'market_read': 'no_buyer', 'open_market_orders': []}
            r2 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-2'), self.kit)
        finally:
            pc.payment_info = orig_pi
        self.assertFalse(r2['ok'], r2)
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertTrue(r2.get('paid'), r2)

    def test_paid_without_tx_or_unattributed_still_blocks(self):
        hx = self._rice()
        for c in ({'paid': True, 'tx_hash': None, 'settle_pending': True},
                  {'paid': True, 'tx_hash': self.PAYTX, 'settle_pending': True, 'payment_unattributed': True}):
            with self.subTest(c=c):
                orig_pi = pc.payment_info
                try:
                    pc.payment_info = lambda *a, c=c, **kw: {
                        'checkouts': [dict({'order': self.TASK, 'unit': self.rice['unit'], 'digest_hex': hx,
                                            'refund_owed': False, 'refund_tx_hashes': []}, **c)],
                        'chain_read': 'ok', 'market_read': 'no_buyer', 'open_market_orders': []}
                    r2 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-2'), self.kit)
                finally:
                    pc.payment_info = orig_pi
                self.assertFalse(r2['ok'], r2)
                self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)

    def test_paid_rice_and_unpaid_other_sku_still_blocks(self):
        hx = self._rice()
        egg = make_unit('u-111111111111', 'G11111111', 'B', 3000, '계란 20구')
        inv = {'wallet': self.shop, 'units': [self.rice, self.kimchi, egg]}
        r_egg = pc.run(self._args(egg, 4500, 'B', self.TASK + '-egg', _inventory=inv,
                                  _chain_paid=[{'ok': True, 'input': hx, 'tx': self.PAYTX}]), self.kit)
        self.assertTrue(r_egg['ok'], r_egg)                     # rice paid: the egg checkout is issued
        r2 = pc.run(self._args(self.kimchi, 5870, 'C', self.TASK + '-2', _inventory=inv,
                               _chain_paid=[{'ok': True, 'input': hx, 'tx': self.PAYTX}]), self.kit)
        self.assertFalse(r2['ok'], r2)                          # the unpaid egg one still holds the slot
        self.assertEqual(r2.get('code'), 'unpaid_checkout_open', r2)
        self.assertEqual(r2['open_checkout']['unit'], egg['unit'], r2)

    def test_sealed_settle_on_ledger_clears_settle_pending_and_lookup_failure_stays_pending(self):
        hx = self._rice()
        paid = [{'ok': True, 'input': hx, 'tx': self.PAYTX}]
        now = int(time.time())
        o_row = {'kind': 'order', 'ts': now - 20, 'data': {'order': 'o-54ec9b0fe3e9', 'buyer': '김순임-ebef',
                                                         'expires': now + 580}}
        s_row = {'kind': 'settle', 'ts': now - 5, 'data': {'order': 'o-54ec9b0fe3e9', 'shop': 'https://nocha.example',
                                                         'sealed': '1bf304a9' * 8}}
        sealed = {'o-54ec9b0fe3e9': {'order': 'o-54ec9b0fe3e9', 'tx_hash': self.PAYTX, 'unit': self.rice['unit'],
                                     'amount': 18240, 'seq': 101033}}
        base = {'op': 'status', 'inquiry_task': self.TASK, '_inventory': self.inv, '_sales': [], '_chain_paid': paid}
        c = pc.run(dict(base, _ledger=[o_row, s_row], _sealed_settles=sealed), self.kit)['payment_info']['checkouts'][0]
        self.assertTrue(c['paid'] and c['settle_pending'] is False, c)
        for bad in ({'_ledger': None}, {'_ledger': [o_row, s_row], '_sealed_settles': {}},
                    {'_ledger': [o_row, s_row], '_sealed_settles': {'o-54ec9b0fe3e9': dict(sealed['o-54ec9b0fe3e9'],
                                                                                         tx_hash='0x' + '9' * 64)}}):
            with self.subTest(bad=list(bad)):
                c = pc.run(dict(base, **bad), self.kit)['payment_info']['checkouts'][0]
                self.assertTrue(c['paid'] and c['settle_pending'] is True, c)   # conservative, as before

    def test_sealed_probe_waits_for_busy_ledger_slot(self):
        import threading
        slot = threading.BoundedSemaphore(1)
        slot.acquire()
        threading.Timer(0.2, slot.release).start()
        got = pc._deadline_read(time.monotonic() + 3, lambda: 'sealed', slot=slot, wait=True)
        self.assertEqual(got, 'sealed')
        slot.acquire()
        try:
            with self.assertRaises(RuntimeError):                # without wait: refused at once, as before
                pc._deadline_read(time.monotonic() + 3, lambda: 'x', slot=slot)
            with self.assertRaises(RuntimeError):                # with wait: never past the deadline
                pc._deadline_read(time.monotonic() + 0.1, lambda: 'x', slot=slot, wait=True)
        finally:
            slot.release()


class WrapperHeldResultTest(unittest.TestCase):
    def test_held_result_formats_unpaid_checkout_open_safely(self):
        raw = {
            'ok': False,
            'code': 'unpaid_checkout_open',
            'open_checkout': {
                'order': 't-abc-1', 'sku': 'G11111111', 'unit': 'u-111111111111',
                'grade': 'B', 'price': 4500, 'age_s': 30, 'expires_in_s': 270,
            },
            'error': 'RAW_UNTRUSTED_TOOL_TEXT',
        }
        out = rec.held_result(raw)
        self.assertIsNotNone(out)
        self.assertFalse(out['ok'])
        self.assertEqual(out['code'], 'unpaid_checkout_open')
        self.assertNotIn('RAW_UNTRUSTED_TOOL_TEXT', out['error'])
        self.assertIn('t-abc-1', out['error'])
        self.assertIn('replace_unpaid', out['error'])
        self.assertEqual(out['open_checkout']['order'], 't-abc-1')

    def test_held_result_paid_variant_includes_pay_line_and_no_replace_hint(self):
        raw = {
            'ok': False, 'code': 'unpaid_checkout_open', 'paid': True,
            'tx_hash': '0x' + 'b' * 64,
            'open_checkout': {
                'order': 't-paid-1', 'sku': 'G11111111', 'unit': 'u-111111111111',
                'grade': 'B', 'price': 4500, 'age_s': 30, 'expires_in_s': 270,
            },
            'error': 'RAW_UNTRUSTED',
        }
        out = rec.held_result(raw)
        self.assertIsNotNone(out)
        self.assertTrue(out.get('paid'))
        self.assertIn(rec.PAY_LINE, out['error'])
        self.assertNotIn('replace_unpaid', out['error'])
        self.assertNotIn('RAW_UNTRUSTED', out['error'])

    def test_held_result_same_turn_variant_omits_replace_hint(self):
        raw = {
            'ok': False, 'code': 'unpaid_checkout_open', 'same_turn': True,
            'open_checkout': {
                'order': 't-turn-1', 'sku': 'G11111111', 'unit': 'u-111111111111',
                'grade': 'B', 'price': 4500, 'age_s': 2, 'expires_in_s': 298,
            },
            'error': 'RAW_UNTRUSTED',
        }
        out = rec.held_result(raw)
        self.assertIsNotNone(out)
        self.assertTrue(out.get('same_turn'))
        self.assertNotIn('replace_unpaid', out['error'])
        self.assertIn('checkout_cancel', out['error'])

    def test_held_result_chain_unavailable_variant(self):
        raw = {
            'ok': False, 'code': 'unpaid_checkout_open', 'chain_read': 'unavailable',
            'open_checkout': {
                'order': 't-rpc-1', 'sku': 'G11111111', 'unit': 'u-111111111111',
                'grade': 'B', 'price': 4500, 'age_s': 20, 'expires_in_s': 280,
            },
            'error': 'RAW_UNTRUSTED',
        }
        out = rec.held_result(raw)
        self.assertIsNotNone(out)
        self.assertEqual(out.get('chain_read'), 'unavailable')
        self.assertNotIn('replace_unpaid', out['error'])


class WrapperCallBoundaryTest(unittest.TestCase):
    """[M2] Wrapper call_one security boundary: strip spoofed multi_guard_off/same_turn_digests,
    propagate ev.checkout_issued, read ops/multi_checkout_guard.off, and validate replace_unpaid."""

    def _make_kit(self, seen):
        import types
        class _MK:
            LOG_MAX = 100
        class Mind:
            def __init__(self):
                self.inbox = []
                self.pending = {}
            def deliver(self, ev):
                self.inbox.append(ev)
                self.pending[ev.id] = ev
                return ev
            def reply(self, a):
                return 'sent'
            def step_log(self, *a, **kw):
                pass
            def run_once(self, events):
                for fn in events:
                    fn()
        class Toolbox:
            def call(self, name, args):
                seen.append((name, dict(args)))
                return {'ok': True, 'result': {'ok': False, 'code': 'unpaid_checkout_open',
                                               'open_checkout': {'order': 't-w1', 'sku': 'G1', 'unit': 'u1',
                                                                 'grade': 'B', 'price': 1000, 'age_s': 1, 'expires_in_s': 299}}}
        return types.SimpleNamespace(mk=_MK, Mind=Mind, Toolbox=Toolbox, FORMAT='', log=lambda *a, **kw: None)

    def _make_ev(self, task='t-w1', issued=()):
        import threading, types
        return types.SimpleNamespace(
            id='m-w1', kind='a2a', task=task, frm='buyer (홍길동)', text='주세요',
            data=None, done=threading.Event(),
            checkout_request=types.SimpleNamespace(open=True),
            checkout_issued=list(issued),
        )

    def _stub_a2a(self):
        import types
        saved = {k: sys.modules.get(k) for k in ('a2a', 'a2a.server', 'a2a.helpers', 'a2a.types')}
        if 'a2a' not in sys.modules:
            m_a2a = types.ModuleType('a2a')
            m_srv = types.ModuleType('a2a.server')
            m_srv.request_handlers = types.SimpleNamespace(
                DefaultRequestHandler=type('DefaultRequestHandler', (), {'on_message_send': lambda *a, **kw: None})
            )
            m_srv.tasks = types.SimpleNamespace(
                ResultAggregator=types.SimpleNamespace(consume_and_break_on_interrupt=lambda *a, **kw: None),
                TaskUpdater=type('TaskUpdater', (), {'update_status': lambda *a, **kw: None, 'complete': lambda *a, **kw: None}),
            )
            m_hlp = types.ModuleType('a2a.helpers')
            m_hlp.get_message_text = lambda m: ''
            m_hlp.new_task_from_user_message = lambda *a, **kw: None
            m_hlp.new_text_part = lambda t: t
            m_typ = types.ModuleType('a2a.types')
            m_typ.Task = type('Task', (), {})
            sys.modules['a2a'] = m_a2a
            sys.modules['a2a.server'] = m_srv
            sys.modules['a2a.helpers'] = m_hlp
            sys.modules['a2a.types'] = m_typ
        return saved

    def test_wrapper_strips_spoofed_flags_and_validates_replace_unpaid(self):
        import types
        saved = self._stub_a2a()
        try:
          with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            logs = root / 'logs'
            logs.mkdir()
            seen = []
            ak = self._make_kit(seen)
            ak.agent_app = lambda *a, **kw: None
            rec.install(ak, logs, checkout=True)
            m = ak.Mind()
            ev = self._make_ev(issued=[types.SimpleNamespace(digest='d-turn-1')])
            m.deliver(ev)
            ev.checkout_request = types.SimpleNamespace(open=True)
            ev.checkout_issued = [types.SimpleNamespace(digest='d-turn-1')]
            tb = ak.Toolbox()

            def body():
                r_bad = tb.call('private_checkout', {'op': 'create', 'reply_to': 'm-w1', 'replace_unpaid': 'true'})
                self.assertFalse(r_bad['ok'])
                self.assertIn('replace_unpaid', r_bad['error'])
                self.assertEqual(seen, [])

                r_both = tb.call('private_checkout', {'op': 'create', 'reply_to': 'm-w1', 'resend': True, 'replace_unpaid': True})
                self.assertFalse(r_both['ok'])
                self.assertIn('together', r_both['error'])
                self.assertEqual(seen, [])

                tb.call('private_checkout', {'op': 'create', 'reply_to': 'm-w1', 'unit': 'u2',
                                             'multi_guard_off': True, 'same_turn_digests': []})
                self.assertEqual(len(seen), 1)
                fwd = seen[-1][1]
                self.assertNotIn('multi_guard_off', fwd)
                self.assertEqual(fwd.get('same_turn_digests'), ['d-turn-1'])

                (root / 'ops').mkdir()
                (root / 'ops' / 'multi_checkout_guard.off').write_text('off\n', encoding='utf-8')
                tb.call('private_checkout', {'op': 'create', 'reply_to': 'm-w1', 'unit': 'u2', 'replace_unpaid': True})
                fwd2 = seen[-1][1]
                self.assertIs(fwd2.get('multi_guard_off'), True)
                self.assertIs(fwd2.get('replace_unpaid'), True)
            m.run_once([body])
        finally:
            for k, v in saved.items():
                if v is None:
                    sys.modules.pop(k, None)
                else:
                    sys.modules[k] = v


if __name__ == '__main__':
    unittest.main(verbosity=2)
