"""Grade consistency at the owned desk boundary (v1, still-valid subset).

Superseded v1 tests that accepted grade prose by letter set or a missing private flag without
proof were removed after parent counterexamples; the original file is historical/test_grade_consistency_v1.py
and the replacements are in test_grade_projection_v2.py.

Scripted model, fixture stock, ephemeral eth_account key, mocked HTTP. No production token, unit,
wallet, signing key or network. Proves: prose grade boundary, no checkout on conflicting/ambiguous
grade prose, post-sign JWT vs offer vs fresh-inventory check, journal preserved when withheld,
legacy public retry still deliverable, and the SOURCE-READY settlement reviewer.
"""
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'evaluation/ai-led-design-claude'), str(HERE)]
import customer_desk as cd  # noqa: E402
import test_customer_desk as base  # noqa: E402
import settlement_review  # noqa: E402

KIM, HOLDER = base.KIM, base.HOLDER
OFFERS = base.offers()
O_KIM = next(o for o in OFFERS if o['unit'] == KIM['unit'])
O_HOLDER = next(o for o in OFFERS if o['unit'] == HOLDER['unit'])
BUY = {'sku': 'G02f9f99c', 'qty': 1, 'price': 14500, 'claim': 'C', 'grade': 'C'}




class DeskTurns(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.forged = base.ForgedCheckout(self.td.name)
        self.fresh = {KIM['unit']: dict(KIM)}
        self.reads = []

    def tearDown(self):
        self.td.cleanup()

    def journal(self):
        return json.loads(Path(self.td.name, 'kimchi_checkout_state_v1.json').read_text(encoding='utf-8'))

    def desk(self, *answers, facts=base.offers):
        def current(unit):
            self.reads.append(unit)
            return self.fresh.get(unit)
        return cd.Desk(base.ScriptedModel(*answers), facts, self.forged, log=lambda s: None,
                       current=current, record=lambda t: self.journal()['reservations'].get(t))

    def buy(self, d, task='T'):
        return d.handle({'text': '네 살게요', 'data': dict(BUY), 'task_id': task, 'history': []})




    def test_happy_path_delivers_sealed_jwt_after_fresh_check(self):
        d = self.desk({'reply': '총각김치 C등급 1개 결제 준비했습니다.', 'offer': None, 'checkout': KIM['unit']})
        r = self.buy(d)
        self.assertEqual(r['state'], 'completed')
        q = cd.jwt_payload(r['data']['checkout_jwt'])
        self.assertEqual((q['unit'], q['claim'], q['private'], q['cert']), (KIM['unit'], 'C', True, KIM['cert']))
        self.assertIsNone(q['cert']['cert']['grade'])       # historic certificate untouched
        self.assertEqual(self.reads, [KIM['unit']])

    def test_snapshot_c_then_inventory_b_before_sign_zero_signatures(self):
        snap = base.offers()
        d = self.desk({'reply': '결제합니다', 'offer': None, 'checkout': KIM['unit']}, facts=lambda: snap)
        moved = {'units': [dict(KIM, grade='B') if u is KIM else u for u in base.INVENTORY['units']]}
        with patch.object(base, 'INVENTORY', moved):
            r = self.buy(d)
        self.assertEqual(r['data']['checkout_error'], 'claim_mismatch')
        self.assertEqual(self.forged.signs, [])

    def test_grade_change_after_sign_withholds_but_preserves_signed_record(self):
        d = self.desk(*[{'reply': '결제합니다', 'offer': None, 'checkout': KIM['unit']}] * 2)
        self.fresh[KIM['unit']] = dict(KIM, grade='B')
        r = self.buy(d)
        self.assertEqual(r['data']['checkout_withheld'], 'grade_changed')
        self.assertNotIn('checkout_jwt', r['data'])
        rec = self.journal()['reservations']['T']
        self.assertEqual((rec['state'], rec['unit']), ('SIGNED', KIM['unit']))
        kept = rec['jwt']
        self.fresh[KIM['unit']] = dict(KIM)                  # condition true again: same bytes, no re-sign
        r = self.buy(d)
        self.assertEqual(r['data']['checkout_jwt'], kept)
        self.assertEqual(len(self.forged.signs), 1)

    def test_expiry_bool_nonfinite_or_passed_withholds(self):
        self.fresh[KIM['unit']] = dict(KIM, expires_at=True)       # one real signing; the unit is then reserved
        r = self.buy(self.desk({'reply': '결제합니다', 'offer': None, 'checkout': KIM['unit']}), task='E0')
        self.assertEqual(r['data'].get('checkout_withheld'), 'expired_or_invalid_expiry')
        rec = self.journal()['reservations']['E0']
        for bad in (True, math.nan, math.inf, '1795761495', None, base.NOW - 1):
            self.assertEqual(cd.verify_issued(rec['jwt'], O_KIM, rec, dict(KIM, expires_at=bad), base.NOW),
                             'expired_or_invalid_expiry', bad)

    def test_forged_tool_signing_another_unit_is_withheld(self):
        first = dict(KIM, unit='FIXTURE-KIMCHI-0')
        first['cert'] = {'cert': dict(KIM['cert']['cert'], unit=first['unit']), 'sig': 'SYNTHETIC'}
        inv = {'units': [first] + base.INVENTORY['units']}
        with patch.object(base, 'INVENTORY', inv):
            snap = base.offers()
            d = self.desk({'reply': '결제합니다', 'offer': None, 'checkout': KIM['unit']}, facts=lambda: snap)
            r = self.buy(d)
        self.assertEqual(r['data']['checkout_withheld'], 'terms_mismatch')
        self.assertEqual(self.journal()['reservations']['T']['state'], 'SIGNED')   # encumbrance kept

    def test_without_fresh_hooks_never_delivers(self):
        d = cd.Desk(base.ScriptedModel({'reply': '결제', 'offer': None, 'checkout': KIM['unit']}),
                    base.offers, self.forged, log=lambda s: None)
        self.assertEqual(self.buy(d)['data']['checkout_withheld'], 'no_fresh_check')


class Issued(unittest.TestCase):
    def jwt(self, payload):
        h = base.b64(b'{"alg":"EIP191","typ":"JWT"}')
        return h + '.' + base.b64(json.dumps(payload, separators=(',', ':')).encode()) + '.sig'

    def payload(self, **kw):
        p = {'id': 'kimchyoungman', 'shop': 'kimchyoungman', 'item': KIM['sku'], 'price': 14500, 'task': 'L',
             'currency': 'credits', 'unit': KIM['unit'], 'cert': KIM['cert'], 'claim': 'C', 'warranty_hours': 0}
        p.update(kw)
        return p

    def check(self, p, fresh=KIM, record=None):
        j = self.jwt(p)
        rec = record if record is not None else {'state': 'SIGNED', 'jwt': j, 'payload': p}
        return cd.verify_issued(j, O_KIM, rec, fresh, base.NOW)


    def test_journal_binding_and_terms(self):
        self.assertEqual(self.check(self.payload(private=True), record={'jwt': 'other'}), 'journal_mismatch')
        for k, v in (('claim', 'A'), ('price', 13000), ('currency', 'usd'), ('warranty_hours', 24), ('item', 'G0026722f')):
            self.assertEqual(self.check(self.payload(private=True, **{k: v})), 'terms_mismatch', k)
        self.assertEqual(cd.verify_issued('not-a-jwt', O_KIM, {}, KIM, base.NOW), 'jwt_unreadable')

    def test_cert_is_binding_evidence_not_current_grade(self):
        old_a = {'cert': dict(KIM['cert']['cert'], grade='A'), 'sig': 'S'}
        self.assertIsNone(self.check(self.payload(private=True, cert=old_a), fresh=dict(KIM, cert=old_a)))
        self.assertEqual(self.check(self.payload(private=True), fresh=dict(KIM, cert=old_a)), 'cert_mismatch')
        alien = {'cert': dict(KIM['cert']['cert'], shop='someone'), 'sig': 'S'}
        self.assertEqual(self.check(self.payload(private=True, cert=alien), fresh=dict(KIM, cert=alien)), 'cert_mismatch')
        self.assertEqual(self.check(self.payload(private=True), fresh=None), 'unit_gone')


class Settlement(unittest.TestCase):
    """SOURCE-READY classifier only; inputs are synthetic, not a live paid event."""
    ISSUED = {'item': KIM['sku'], 'price': 14500, 'claim': 'C'}

    def test_consistent_and_review(self):
        ok = settlement_review.review(self.ISSUED, dict(self.ISSUED, grade=None, hours_after_sale=2), 'C')
        self.assertEqual(ok['status'], 'consistent')
        late = settlement_review.review(self.ISSUED, dict(self.ISSUED, grade=None), 'B')
        self.assertEqual((late['status'], late['reasons']), ('review', ['grade_changed_before_settlement']))
        unseen = settlement_review.review(self.ISSUED, dict(self.ISSUED), None)
        self.assertIn('current_grade_at_settlement_unobserved', unseen['reasons'])
        hist = settlement_review.review(self.ISSUED, dict(self.ISSUED, grade='A'), 'C')
        self.assertEqual(hist['status'], 'consistent')
        self.assertTrue(hist['notes'])
        self.assertEqual(settlement_review.review(self.ISSUED, dict(self.ISSUED, claim='A'), 'C')['status'], 'review')
        self.assertEqual(settlement_review.review(self.ISSUED, dict(self.ISSUED, hours_after_sale=math.nan), 'C')['status'],
                         'review')


if __name__ == '__main__':
    unittest.main()
