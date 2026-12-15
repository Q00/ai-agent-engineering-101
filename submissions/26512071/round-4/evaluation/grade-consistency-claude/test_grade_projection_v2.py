"""v2: customer-visible grade truth. Asserts on the reply the customer actually receives (Desk.handle).

Parent counterexamples (parent-counterexamples.json) plus the mixed-unit swap, privacy-vs-legacy retry.
Scripted model, fixture stock, fake journal; no production token, unit, wallet, key or network.
"""
import base64
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'evaluation/ai-led-design-claude')]
import customer_desk as cd  # noqa: E402
import test_customer_desk as base  # noqa: E402

KIM, HOLDER = base.KIM, base.HOLDER
OFFERS = base.offers()
O_KIM = next(o for o in OFFERS if o['unit'] == KIM['unit'])
O_HOLDER = next(o for o in OFFERS if o['unit'] == HOLDER['unit'])


def turn(answer, facts=None, text='김치 등급이 궁금해요'):
    d = cd.Desk(base.ScriptedModel(answer), facts or (lambda: OFFERS), lambda o, a: {'reason': 'spy'},
                log=lambda s: None)
    return d.handle({'text': text, 'data': None, 'task_id': 'P', 'history': []})


class CustomerOutput(unittest.TestCase):
    def test_parent_1_false_a_with_declared_absent_a_is_not_forwarded(self):
        r = turn({'reply': '이 김치는 A등급입니다', 'offer': KIM['unit'], 'checkout': None,
                  'unavailable_grades': ['A']}, facts=lambda: [O_KIM])
        self.assertNotIn('이 김치는 A등급', r['reply'])
        self.assertIn('등급 C', r['reply'])
        self.assertIn('현재 A등급 재고는 없습니다', r['reply'])      # code-rendered, A really absent

    def test_parent_2_false_c_absence_is_not_forwarded(self):
        r = turn({'reply': 'C등급 재고는 없습니다', 'offer': KIM['unit'], 'checkout': None,
                  'unavailable_grades': ['C']}, facts=lambda: [O_KIM])
        self.assertNotIn('C등급 재고는 없습니다', r['reply'])
        self.assertNotIn('C등급 재고는 없', r['reply'])
        self.assertIn('등급 C', r['reply'])

    def test_mixed_units_swapped_grades_info_turn(self):
        r = turn({'reply': '총각김치는 A등급이고 키친타올 홀더는 C등급입니다.', 'offer': None, 'checkout': None,
                  'refs': [KIM['unit'], HOLDER['unit']]})
        self.assertNotIn('총각김치는 A등급', r['reply'])
        lines = r['reply'].splitlines()
        self.assertTrue(any('총각김치' in ln and '등급 C' in ln for ln in lines), r['reply'])
        self.assertTrue(any('홀더' in ln and '등급 A' in ln for ln in lines), r['reply'])

    def test_mixed_units_without_refs_still_gets_per_unit_facts(self):
        r = turn({'reply': '김치는 A, 홀더는 C예요.', 'offer': None, 'checkout': None})
        self.assertNotIn('김치는 A', r['reply'])
        self.assertTrue(any('총각김치' in ln and '등급 C' in ln for ln in r['reply'].splitlines()))

    def test_non_grade_reasoning_is_kept(self):
        r = turn({'reply': '배추김치는 현재 없고 무로 만든 총각김치만 있습니다. 이 김치는 A등급입니다. 필요하시면 말씀해 주세요.',
                  'offer': None, 'checkout': None}, text='배추김치 소포장 있나요?')
        self.assertIn('배추김치는 현재 없고 무로 만든 총각김치만 있습니다.', r['reply'])
        self.assertIn('필요하시면 말씀해 주세요.', r['reply'])
        self.assertNotIn('A등급입니다', r['reply'])

    def test_plain_conversation_untouched(self):
        s = '배추김치 소포장은 지금 없습니다. 총각김치 2kg은 있어요. 사지 않으셔도 괜찮습니다.'
        r = turn({'reply': s, 'offer': None, 'checkout': None})
        self.assertEqual(r['reply'], s)

    def test_lowercase_english_and_fullwidth_are_withheld(self):
        for s in ('This kimchi is grade a.', '이 김치는 Ａ등급입니다.', '이 김치는 특급입니다.'):
            r = turn({'reply': s, 'offer': KIM['unit'], 'checkout': None}, facts=lambda: [O_KIM])
            self.assertNotIn(s, r['reply'], s)
            self.assertIn('등급 C', r['reply'])

    def test_true_grade_sentence_is_still_replaced_by_code_fact(self):
        r = turn({'reply': '이 김치는 C등급입니다. 맛있어요.', 'offer': KIM['unit'], 'checkout': None})
        self.assertNotIn('이 김치는 C등급입니다', r['reply'])         # prose never licensed, even if true
        self.assertIn('맛있어요.', r['reply'])
        self.assertIn('등급 C', r['reply'])

    def test_checkout_turn_with_withheld_grade_prose_does_not_sign(self):
        calls = []
        d = cd.Desk(base.ScriptedModel({'reply': 'A등급으로 결제합니다', 'offer': None, 'checkout': KIM['unit']}),
                    lambda: OFFERS, lambda o, a: calls.append(o) or {'reason': 'spy'}, log=lambda s: None)
        r = d.handle({'text': '살게요', 'task_id': 'K', 'history': [],
                      'data': {'sku': 'G02f9f99c', 'qty': 1, 'price': 14500, 'claim': 'C', 'grade': 'C'}})
        self.assertEqual(calls, [])
        self.assertNotIn('A등급으로', r['reply'])


def mint(payload):
    h = base.b64(b'{"alg":"EIP191","typ":"JWT"}')
    return h + '.' + base.b64(json.dumps(payload, separators=(',', ':')).encode()) + '.' + base.b64(b'sig')


class Privacy(unittest.TestCase):
    def payload(self, **kw):
        p = {'id': 'kimchyoungman', 'shop': 'kimchyoungman', 'item': KIM['sku'], 'price': 14500, 'task': 'L',
             'currency': 'credits', 'unit': KIM['unit'], 'cert': KIM['cert'], 'claim': 'C', 'warranty_hours': 0}
        p.update(kw)
        return p

    def run_desk(self, journal, signer):
        d = cd.Desk(base.ScriptedModel({'reply': '결제 준비했습니다.', 'offer': None, 'checkout': KIM['unit']}),
                    lambda: [O_KIM], signer, log=lambda s: None,
                    current=lambda u: dict(KIM), record=lambda t: journal.get(t))
        return d.handle({'text': '살게요', 'task_id': 'L', 'history': [],
                         'data': {'sku': 'G02f9f99c', 'qty': 1, 'price': 14500, 'claim': 'C', 'grade': 'C'}})

    def test_fresh_mint_missing_private_is_withheld_and_kept(self):
        journal = {}

        def signer(o, a):
            p = self.payload()
            journal['L'] = {'state': 'SIGNED', 'unit': KIM['unit'], 'payload': p, 'jwt': mint(p)}
            return {'state': 'completed', 'data': {'checkout_jwt': journal['L']['jwt']}}
        r = self.run_desk(journal, signer)
        self.assertEqual(r['data'].get('checkout_withheld'), 'privacy_mismatch')
        self.assertNotIn('checkout_jwt', r['data'])
        self.assertEqual(journal['L']['state'], 'SIGNED')                 # encumbrance kept

    def test_legacy_public_retry_is_byte_identical(self):
        p = self.payload()
        jwt = mint(p)
        journal = {'L': {'state': 'SIGNED', 'unit': KIM['unit'], 'payload': p, 'jwt': jwt}}
        before = json.dumps(journal, sort_keys=True)
        r = self.run_desk(journal, lambda o, a: {'state': 'completed', 'data': {'checkout_jwt': jwt}})
        self.assertEqual(r['data'].get('checkout_jwt'), jwt)
        self.assertEqual(json.dumps(journal, sort_keys=True), before)

    def test_legacy_record_does_not_license_a_different_public_jwt(self):
        p = self.payload()
        journal = {'L': {'state': 'SIGNED', 'unit': KIM['unit'], 'payload': p, 'jwt': mint(p)}}
        q = self.payload(iat=1)

        def signer(o, a):
            journal['L'] = {'state': 'SIGNED', 'unit': KIM['unit'], 'payload': q, 'jwt': mint(q)}
            return {'state': 'completed', 'data': {'checkout_jwt': mint(q)}}
        self.assertEqual(self.run_desk(journal, signer)['data'].get('checkout_withheld'), 'privacy_mismatch')

    def test_new_private_true_delivered(self):
        journal = {}

        def signer(o, a):
            p = self.payload(private=True)
            journal['L'] = {'state': 'SIGNED', 'unit': KIM['unit'], 'payload': p, 'jwt': mint(p)}
            return {'state': 'completed', 'data': {'checkout_jwt': journal['L']['jwt']}}
        r = self.run_desk(journal, signer)
        self.assertEqual(cd.jwt_payload(r['data']['checkout_jwt'])['private'], True)


if __name__ == '__main__':
    unittest.main()
