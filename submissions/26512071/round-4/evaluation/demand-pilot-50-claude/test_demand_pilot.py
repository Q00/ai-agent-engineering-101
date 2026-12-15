"""demand_pilot wiring: inert without parent activation, pinned with it; candidate fact/bound checks."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_demand_guard import (DemandGuardTests, ROOT, LOGIC_SHA, PERM, TO, GAS_WEI, kit, gg, dg, maroo,
                               write_intent)
import demand_pilot as dp

ISSUER = b'# accepted generic issuer fixture\n'


class PilotWiringTests(DemandGuardTests.__base__):
    setUp, tearDown, kit_for = DemandGuardTests.setUp, DemandGuardTests.tearDown, DemandGuardTests.kit_for
    ready = DemandGuardTests.ready

    def activate(self, **over):
        for f in ('demand_pilot_guard.py', 'demand_pilot.py'):
            shutil.copy(ROOT/f, self.root/f)
        (self.root/'tools'/'generic_sku_checkout').mkdir(parents=True, exist_ok=True)
        (self.root/'tools'/'generic_sku_checkout'/'logic.py').write_bytes(ISSUER)
        a = dict(schema=dp.ACTIVATION_SCHEMA, mandate_id=dg.MANDATE_ID, accepted=True,
                 guard_sha256=hashlib.sha256((ROOT/'demand_pilot_guard.py').read_bytes()).hexdigest(),
                 pilot_sha256=hashlib.sha256((ROOT/'demand_pilot.py').read_bytes()).hexdigest(),
                 executor_logic_sha256=[LOGIC_SHA], init_id=self.init_id,
                 checkout_registry={'S1': dict(tool='generic_sku_checkout', price_credits=3000,
                                               logic_sha256=hashlib.sha256(ISSUER).hexdigest())})
        a.update(over)
        p = self.root/dp.ACTIVATION
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(a), encoding='utf-8')

    def make(self):
        s = dp.signer(gg.guarded_signer(kit.Signer), kit.Signer)(self.keys, self.root)
        self.addCleanup(lambda: (s.http.shutdown(), s.http.server_close()))
        return s

    def test_no_activation_is_exact_old_governance(self):
        s = self.make()
        self.assertEqual(type(s).__name__, 'GasGuardedSigner')
        self.assertEqual(dp.active_note(self.root), '')
        cap = s.grant(dg.TOOL, PERM, 10)
        write_intent(self.root, 'S1', 100)
        with self.assertRaises(gg.GuardRejected):
            s.do(dict(cap=cap, op='pay', role='shop', to=TO, wei=10**17, data='0xab'))
        self.assertEqual(self.rpc.raws, [])

    def test_malformed_or_stale_activation_is_inert(self):
        for over in (dict(accepted=False), dict(guard_sha256='0' * 64), dict(executor_logic_sha256=[]),
                     dict(mandate_id='kimchi-one-unit-20261125-v1'), dict(init_id='f' * 32),
                     dict(checkout_registry={'S1': dict(tool='x', price_credits=True, logic_sha256='0' * 64)})):
            with self.subTest(over=over):
                self.activate(**over)
                self.assertIsNone(dp.load_activation(self.root))

    def test_activated_end_to_end_buy_for_registered_sku_only(self):
        self.activate()
        s = self.make()
        self.assertEqual(type(s).__name__, 'DemandGuardedSigner')
        self.assertIn('demand-led-small-lot-50-v1', dp.active_note(self.root))
        k = lambda: forge_kit(s)
        write_intent(self.root, 'S2', 100)
        with self.assertRaises(Exception) as e:
            k().pay(TO, 10**17, '0xab', role='shop')
        self.assertIn('no accepted checkout', str(e.exception))
        write_intent(self.root, 'S1', 100)
        tx = k().pay(TO, 10**17, '0xab', role='shop')
        self.assertEqual(dg.DemandLedger(self.root).snapshot()['intents'][0]['signed_hash'], tx)

    def test_producer_consumer_activation_registry_to_candidate(self):
        self.activate()
        act = dp.load_activation(self.root)
        ok, why, f = dp.validate_candidate(dict(sku='S1', evidence_ids=['m1']), EV, CAT, quote(), act['checkout_registry'],
                                           dg.CAP_WEI, GAS_WEI, now=NOW)
        self.assertEqual((ok, why, f['sale_price']), (True, 'ok', 3000))
        self.assertTrue(dp.checkout_ready(self.root, act)('S1'))

    def test_generation_note_is_unconditional_execution_note_is_gated(self):
        self.assertIn('forge_tool', dp.GENERATION_NOTE)
        self.assertIn('FORBIDDEN', dp.GENERATION_NOTE)
        self.assertLess(len(dp.GENERATION_NOTE), 1000)
        self.assertEqual(dp.active_note(self.root), '')

    def test_issuer_hash_drift_blocks_buy(self):
        self.activate()
        (self.root/'tools'/'generic_sku_checkout'/'logic.py').write_bytes(ISSUER + b'#x\n')
        self.assertFalse(dp.checkout_ready(self.root, dp.load_activation(self.root))('S1'))


def forge_kit(s):
    import forge_runner
    return forge_runner.Kit({'signer': s.url, 'cap': s.grant(dg.TOOL, PERM, 10)}, PERM, False)


NOW = 1_800_000_000
T = dict(source='forum_buyer_post', kind='unmet_request', paid=False)
EV = [dict(T, id='m1', ts=NOW - 3600, sku='S1'), dict(T, id='old', ts=NOW - 3 * 86400, sku='S1'),
      dict(T, id='paid', ts=NOW - 60, sku='S1', paid=True), dict(T, id='f1', ts=NOW - 60, sku='F1'),
      dict(T, id='other', ts=NOW - 60, sku='ZZ'), dict(T, id='hist', ts=NOW - 60, sku='S1', kind='stockout_history')]
CAT = [dict(sku='S1', kind='goods'), dict(sku='F1', kind='food')]
REG = {k: dict(tool='generic_sku_checkout', logic_sha256='a' * 64, price_credits=3000) for k in ('S1', 'F1')}


def quote(sku='S1', goods=1000, storage=0, fees=0, kind='goods', exp=None, **over):
    q = dict(quote='q', goods=goods, storage=storage, fees=fees, total=goods + storage + fees,
             pay=dict(wei=str((goods + storage + fees) * dg.CREDIT_WEI), to=TO, data='0x'),
             units=[dict(sku=sku, kind=kind, **({} if exp is None else dict(expires_at=exp)))])
    q.update(over)
    return q


class CandidateTests(unittest.TestCase):
    def check(self, cand=None, q=None, reg=REG, remaining=dg.CAP_WEI):
        return dp.validate_candidate(cand or dict(sku='S1', evidence_ids=['m1']), EV, CAT, q or quote(), reg,
                                     remaining, GAS_WEI, now=NOW)

    def test_food_float_expiry_positive(self):
        ok, why, _ = self.check(dict(sku='F1', evidence_ids=['f1']), quote(sku='F1', kind='food', exp=NOW + 3600.5))
        self.assertEqual((ok, why), (True, 'ok'))

    def test_positive_fit(self):
        ok, why, f = self.check()
        self.assertEqual((ok, why), (True, 'ok'))
        self.assertEqual(f['seller_fee'], 240)
        self.assertEqual(f['net_after_fee_credits'], 3000 - 240 - 1000 - 1)

    def test_negatives(self):
        cases = {
            'no_fresh_actual_demand_evidence': [dict(cand=dict(sku='S1', evidence_ids=['old'])),
                                                dict(cand=dict(sku='S1', evidence_ids=['invented'])),
                                                dict(cand=dict(sku='S1', evidence_ids=[])),
                                                dict(cand=dict(sku='S1', evidence_ids=['paid'])),
                                                dict(cand=dict(sku='S1', evidence_ids=['hist'])),
                                                dict(cand=dict(sku='S1', evidence_ids=['f1']))],
            'sku_not_exactly_in_catalog': [dict(cand=dict(sku='ZZ', evidence_ids=['other']))],
            'goods_must_have_no_expiry': [dict(q=quote(exp=NOW + 999))],
            'checkout_not_ready': [dict(reg={})],
            'quote_not_all_in_consistent': [dict(q=quote(total=999)), dict(q=quote(fees=True)),
                                            dict(q=quote(pay=dict(wei=str(10**19), to=TO, data='0x')))],
            'incomplete_quote': [dict(q={'goods': 1})],
            'quote_not_exact_single_unit': [dict(q=quote(sku='F1'))],
            'food_without_finite_future_expiry': [dict(cand=dict(sku='F1', evidence_ids=['f1']), q=quote(sku='F1', kind='food', exp=True)),
                                                  dict(cand=dict(sku='F1', evidence_ids=['f1']), q=quote(sku='F1', kind='food', exp=float('inf'))),
                                                  dict(cand=dict(sku='F1', evidence_ids=['f1']),
                                                       q=quote(sku='F1', kind='food')),
                                                  dict(cand=dict(sku='F1', evidence_ids=['f1']),
                                                       q=quote(sku='F1', kind='food', exp=NOW - 1))],
            'over_remaining_all_in': [dict(remaining=1000 * dg.CREDIT_WEI)],
            'no_margin_after_seller_fee': [dict(q=quote(goods=2760))],
        }
        for reason, variants in cases.items():
            for v in variants:
                with self.subTest(reason=reason, v=v):
                    self.assertEqual(self.check(**v)[:2], (False, reason))


if __name__ == '__main__':
    unittest.main()
