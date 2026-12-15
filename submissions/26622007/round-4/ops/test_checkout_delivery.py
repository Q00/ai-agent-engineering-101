"""Tests for ops/checkout_delivery.compose: every signed checkout must sit inside the first VISIBLE characters,
because the customer tool reads only agent_says = said[:2000] (Q00/agent-market house/customer.py).
Run: python3 -I ops/test_checkout_delivery.py  (from the round-4 folder)"""
import base64
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checkout_delivery as cd  # noqa: E402

NOW = 1_800_000_000.0


def jwt(i, n=865):                                  # longest seen in prod react.jsonl (11/27): 865
    head = 'eyJhbGciOiJFZERTQSJ9.'
    sig = '.' + 's' * 86
    return head + (f'p{i}' + 'x' * n)[:n - len(head) - len(sig)] + sig


def co(i, note=True):
    o = f'task-{i}' if i < 5 else f'226232fb-b05d-461a-86d2-83ef28a510f{i}-2'   # prod order ids: <uuid>-N
    return cd.Checkout(o, jwt(i), NOW - 10, (f'등급 근거 ({o}, u-abcdef{i}): ' + 'n' * 520) if note else '')


PROSE = '두부 1모 C등급 3,200원입니다. 기한은 약 20시간 남았습니다. ' * 40


class Compose(unittest.TestCase):
    def test_ungraded_food_reply_states_signed_claim_and_keeps_prose(self):
        # 11/27 22:22~00:10 (check-0010): replies without any grade drew 5/28 "등급 null·안내 없음" refusals (0 paid)
        # against 6/118 while the reply still said the grade. The market certificate leaves food grade empty, so the
        # reply says the grade the shop signed (claim) and why the certificate is empty, and keeps the shop's prose.
        for claim, price, g, wrapper in (('B', 9837, None, 'cert'), ('A', 9800, False, 'data'), ('B', 4441, '', 'cert')):
            with self.subTest(claim=claim, price=price):
                unit = 'u-e1fa9c84e002'
                cert = {'kind': 'food', 'unit': unit, 'grade': g, 'expires_at': NOW + 3600}
                payload = {'item': 'food-test', 'unit': unit, 'price': price, 'claim': claim, 'cert': {wrapper: cert}}
                encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
                token = f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln'
                c = cd.Checkout('task-1', token, NOW - 10, f'가게가 밝힌 등급은 {claim}등급입니다.',
                                'u-aabbccddeeff', int(NOW + 120))
                prose = '김치는 대복배추김치3kg 1개가 더 있어요.'
                text, attached = cd.compose(prose, [c], set(), NOW, agent='nocha12',
                                            item_names={'food-test': '두부 1모'}, continuation=True)
                self.assertIn(token, text[:cd.VISIBLE])
                self.assertIn(HINT, text)
                self.assertIn(unit, text)
                self.assertIn(f'{price:,}크레딧', text)
                self.assertIn('소비기한 01/15 18:00 KST까지', text)
                self.assertIn('이 대화에서', text)
                self.assertIn('두부 1모', text)
                self.assertIn('u-aabbccddeeff의 예약은 01/15 17:02 KST까지', text)
                self.assertIn(f'{claim}등급(가게 서명)', text[:cd.VISIBLE])
                self.assertIn(cd.CERT_GRADE_LINE, text[:cd.VISIBLE])
                self.assertIn(prose, text[:cd.VISIBLE])
                self.assertLess(text.index(f'{price:,}크레딧'), text.index(prose))   # signed terms lead the prose
                self.assertNotIn('가게가 밝힌 등급은', text)                          # the long grade note stays out
                self.assertEqual(1, text.count(cd.CERT_GRADE_LINE))
                self.assertEqual(1, text.count(cd.FOLLOWUP))
                result = {}
                cd.attach_data(result, attached, now=NOW)
                fields = result['artifacts'][0]['parts'][0]['data']
                self.assertEqual(claim, fields['claim'])
                self.assertEqual(token, fields['checkout_jwt'])
                self.assertEqual(price, fields['price'])
                self.assertEqual('01/15 18:00 KST', fields['until'])

    def test_ungraded_food_without_valid_claim_says_no_grade(self):
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'grade': None, 'expires_at': NOW + 3600}
        for claim in (None, 'Z', 7):
            with self.subTest(claim=claim):
                payload = {'unit': unit, 'price': 4441, 'cert': {'cert': cert}}
                if claim is not None:
                    payload['claim'] = claim
                encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
                c = cd.Checkout('task-1', f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln', NOW - 10)
                text, _ = cd.compose('', [c], set(), NOW)
                self.assertNotIn('등급(가게 서명)', text)
                self.assertNotIn(cd.CERT_GRADE_LINE, text)
                self.assertIn('4,441크레딧', text)

    def test_cert_of_another_unit_gets_no_cert_line(self):         # review M3: _ungraded_food returns {}
        cert = {'kind': 'food', 'unit': 'u-000000000000', 'grade': None, 'expires_at': NOW + 3600}
        payload = {'unit': 'u-e1fa9c84e002', 'price': 4441, 'claim': 'B', 'cert': {'cert': cert}}
        encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        c = cd.Checkout('task-1', f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln', NOW - 10)
        text, _ = cd.compose('', [c], set(), NOW)
        self.assertIn('B등급(가게 서명)', text)
        self.assertNotIn(cd.CERT_GRADE_LINE, text)

    def test_long_prose_never_drops_signed_terms_or_buy_line(self):
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'grade': None, 'expires_at': NOW + 3600}
        payload = {'unit': unit, 'price': 4441, 'claim': 'B', 'cert': {'cert': cert}}
        encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        c = cd.Checkout('task-1', f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln', NOW - 10)
        text, _ = cd.compose(PROSE, [c], set(), NOW, agent='nocha12')
        self.assertLessEqual(len(text), cd.REPLY_MAX)
        for s in (HINT, 'B등급(가게 서명)', '4,441크레딧', '소비기한 01/15 18:00 KST까지', cd.CERT_GRADE_LINE):
            self.assertIn(s, text[:cd.VISIBLE])

    def test_long_checkout_keeps_terms_in_customer_data(self):
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'expires_at': NOW + 3600, 'grade': None}
        payload = {'unit': unit, 'price': 4441, 'claim': 'B', 'cert': {'cert': cert, 'signature': 'x' * 1200}}
        encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        token = f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln'
        c = cd.Checkout('task-1', token, NOW - 10, 'B등급입니다.')
        reply, attached = cd.compose('B등급입니다.', [c], set(), NOW, agent='nocha12')
        self.assertIn(token, reply[:cd.VISIBLE])
        self.assertIn('B등급(가게 서명)', reply[:cd.VISIBLE])
        result = {}
        cd.attach_data(result, attached, now=NOW)
        data = result['artifacts'][0]['parts'][0]['data']
        self.assertEqual((data['price'], data['until'], data['checkout_jwt']), (4441, '01/15 18:00 KST', token))

    def test_closed_checkout_does_not_invite_followup_in_same_task(self):
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'grade': None}
        payload = {'unit': unit, 'price': 4441, 'claim': 'B', 'cert': {'cert': cert}}
        encoded = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip('=')
        c = cd.Checkout('task-1', f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln', NOW - 10)
        text, attached = cd.compose('B등급', [c, co(2)], {'task-2'}, NOW)
        result = {'status': {'state': 'TASK_STATE_COMPLETED'}}
        cd.attach_data(result, attached, {'task-2'}, now=NOW)
        self.assertNotIn(cd.FOLLOWUP, text)
        self.assertNotIn('next_message', result['artifacts'][0]['parts'][0]['data'])

    def check_visible(self, text, cs):
        seen = cd.tokens(text[:cd.VISIBLE])
        for c in cs:
            self.assertIn(c.token, seen, c.order)
            self.assertIn(f'checkout_jwt ({c.order}): {c.token}', text[:cd.VISIBLE])

    def test_two_checkouts_raise_one_a_reply(self):             # operator 11/27: one checkout a reply
        with self.assertRaises(ValueError) as e:
            cd.compose(PROSE, [co(1), co(2)], set(), NOW)
        msg = str(e.exception)
        self.assertIn('1장만', msg)
        self.assertIn('checkout_cancel', msg)
        self.assertIn('input_required', msg)
        self.assertIn("['task-1']", msg)                   # keeps the latest (review 2 I1), names the one to drop
        self.assertIn('결제서를 새로 만들지 말고', msg)      # review 2 I2: resend with the cancel list only

    def test_one_checkout_token_first_then_prose_then_note(self):
        c = co(1)
        text, _ = cd.compose('두부 1모 3,200원입니다.', [c], set(), NOW)
        self.assertTrue(text.startswith(f'checkout_jwt (task-1): {c.token}'), text[:60])
        self.assertLess(text.index('두부 1모'), text.index('등급 근거'))
        self.assertLessEqual(len(text), cd.VISIBLE)        # short reply: the grade line is visible too

    def test_long_prose_note_dropped_before_prose_cut_below_limit(self):
        text, _ = cd.compose(PROSE * 3, [co(1)], set(), NOW)
        self.assertLessEqual(len(text), cd.REPLY_MAX)
        self.check_visible(text, [co(1)])

    def test_three_raise_and_name_both_extra(self):
        with self.assertRaises(ValueError) as e:
            cd.compose('x', [co(1), co(2), co(3)], set(), NOW)
        self.assertIn("['task-1', 'task-2']", str(e.exception))

    def test_partial_cancel_example_is_the_whole_list(self):   # review 3 I1: checkout_cancel is replaced each reply
        cs = [co(1), co(2), co(3)]
        with self.assertRaises(ValueError) as e:
            cd.compose('x', cs, {'task-1'}, NOW)
        self.assertIn("['task-1', 'task-2']", str(e.exception))
        self.assertIn('전체 목록', str(e.exception))
        text, attached = cd.compose('x', cs, {'task-1', 'task-2'}, NOW)   # following the example converges at once
        self.assertEqual([c.order for c in attached], ['task-3'])

    def test_cancel_down_to_one_works(self):
        cs = [co(1), co(2), co(3)]
        text, attached = cd.compose(PROSE, cs, {'task-2', 'task-3'}, NOW)
        self.assertEqual({c.order for c in attached}, {'task-1'})
        self.check_visible(text, cs[:1])
        self.assertNotIn(cs[1].token, text)
        self.assertNotIn(cs[2].token, text)
        self.assertIn('두부 1모', text)                    # prose still follows

    def test_one_line_longer_than_window_raises(self):
        c = cd.Checkout('task-1', jwt(1, 2100), NOW - 10, '')
        with self.assertRaises(ValueError) as e:
            cd.compose('x', [c], set(), NOW)
        self.assertIn('checkout_cancel', str(e.exception))

    def test_expired_or_cancelled_never_sent(self):
        old = cd.Checkout('task-9', jwt(9), NOW - cd.HOLD_SECONDS - 1, '')
        text, attached = cd.compose('hi ' + jwt(7), [old], set(), NOW)
        self.assertEqual(attached, ())
        self.assertEqual(cd.tokens(text), set())          # no token at all, not even one the model wrote

    def test_model_written_tokens_and_labels_stripped(self):
        c = co(1)
        text, _ = cd.compose(f'checkout_jwt (fake): {jwt(5)}\n결제서 드립니다', [c], set(), NOW)
        self.assertEqual(cd.tokens(text), {c.token})
        self.assertEqual(text.count('checkout_jwt'), 1)

    def test_prod_sized_checkout_fits(self):
        cs = [co(5)]
        text, attached = cd.compose(PROSE, cs, set(), NOW)
        self.assertEqual(len(attached), 1)
        self.check_visible(text, cs)

    def test_notes_dropped_prose_kept_when_both_do_not_fit(self):
        prose = '가' * (cd.REPLY_MAX - 1200)
        text, _ = cd.compose(prose, [co(1)], set(), NOW)
        self.assertNotIn('등급 근거', text)
        self.assertIn(prose[:500], text)
        self.assertLessEqual(len(text), cd.REPLY_MAX)

    def test_no_checkout_plain_reply(self):
        text, attached = cd.compose(PROSE * 3, [], set(), NOW)
        self.assertEqual(attached, ())
        self.assertEqual(len(text), cd.REPLY_MAX)

HINT = ('결제는 buy에 agent: nocha12만 넣으세요. checkout_jwt 칸은 비워 두세요(옮겨 적으면 한 글자만 달라도 "가게 지갑 서명이 아니다"로 '
        '거절됩니다)')   # check-1510 §6-1, fixed text


class BuyHint(unittest.TestCase):
    """11/27 12:47-14:59: 7 customers copied the ~850-character token into buy and were refused ("not signed by this
    shop's wallet"); buy({agent}) alone pays the data part. Every reply carrying a checkout says so in one line."""

    def test_checkout_reply_says_buy_with_agent_only(self):
        c = co(1)
        text, attached = cd.compose('두부 1모 3,200원입니다.', [c], set(), NOW, agent='nocha12')
        self.assertEqual(attached, (c,))
        self.assertTrue(text.startswith(f'checkout_jwt (task-1): {c.token}\n\n{HINT}\n\n'), text[-200:])
        self.assertEqual(text.count(HINT), 1)
        self.assertIn(HINT, text[:cd.VISIBLE])
        self.assertEqual(cd.tokens(text), {c.token})           # the hint adds no token
        line = [ln for ln in text.splitlines() if 'buy' in ln]
        self.assertEqual(line, [HINT])
        self.assertNotIn('eyJ', HINT)

    def test_only_the_hint_line_is_added(self):
        c = co(1)
        old, _ = cd.compose('두부 1모 3,200원입니다.', [c], set(), NOW)
        new, _ = cd.compose('두부 1모 3,200원입니다.', [c], set(), NOW, agent='nocha12')
        self.assertEqual(new.replace(HINT + '\n\n', '', 1), old)

    def test_agent_name_is_the_one_passed(self):
        text, _ = cd.compose('x', [co(1)], set(), NOW, agent='shop-7')
        self.assertIn('결제는 buy에 agent: shop-7만 넣으세요.', text)
        self.assertNotIn('nocha12', text)

    def test_no_name_or_bad_name_no_hint(self):
        for agent in (None, '', 'a b', 'x' * 65, 'eyJabc'):
            text, _ = cd.compose('x', [co(1)], set(), NOW, agent=agent)
            self.assertNotIn('buy에', text, agent)

    def test_plain_reply_no_hint(self):
        text, _ = cd.compose('네 알겠습니다.', [], set(), NOW, agent='nocha12')
        self.assertEqual(text, '네 알겠습니다.')

    def test_near_the_window_the_hint_gives_way_to_prose(self):
        c = co(1)
        head = f'checkout_jwt (task-1): {c.token}'
        signed = '계란 20구 B등급 9,837크레딧, 11/29 16:33까지입니다.'
        prose = '가' * (cd.VISIBLE - len(head) - 2 - len(signed) - 10) + signed    # fits without the hint, not with it
        text, _ = cd.compose(prose, [c], set(), NOW, agent='nocha12')
        self.assertIn(signed, text[:cd.VISIBLE])                # the signed price and until stay in view
        self.assertIn(head, text[:cd.VISIBLE])
        self.assertNotIn(HINT, text)
        short, _ = cd.compose(signed, [c], set(), NOW, agent='nocha12')
        self.assertIn(HINT, short[:cd.VISIBLE])
        self.assertIn(signed, short[:cd.VISIBLE])

    def test_long_reply_stays_under_the_cap(self):
        text, _ = cd.compose(PROSE * 3, [co(1)], set(), NOW, agent='nocha12')
        self.assertLessEqual(len(text), cd.REPLY_MAX)
        self.assertIn(f'checkout_jwt (task-1): {co(1).token}', text[:cd.VISIBLE])

    def test_grade_note_still_follows_and_reply_fits_window(self):
        ev = {'unit': 'u-1867f653e4ad', 'claim': 'B', 'supplied_at': NOW - 3600, 'expires_at': NOW + 50 * 3600}
        c = cd.Checkout('task-1', jwt(1), NOW - 10, cd.grade_note('task-1', ev, NOW))
        text, _ = cd.compose('두부 1모 3,200원입니다.', [c], set(), NOW, agent='nocha12')
        self.assertLess(text.index(HINT), text.index('두부 1모'))
        self.assertLess(text.index('두부 1모'), text.index('등급 근거'))
        self.assertLessEqual(len(text), cd.VISIBLE)


class GradeNote(unittest.TestCase):
    EV = {'unit': 'u-1867f653e4ad', 'claim': 'B', 'supplied_at': NOW - 3600, 'expires_at': NOW + 50 * 3600}

    def test_short_plain_no_null(self):                  # operator 11/27: was about 550 characters opening with null
        note = cd.grade_note('226232fb-b05d-461a-86d2-83ef28a510ff-2', self.EV, NOW)
        self.assertTrue(note.startswith('등급 근거: 시장 규칙상 식품 등급은 남은 소비기한입니다.'), note)
        self.assertNotIn('null', note)
        self.assertLessEqual(len(note), 150)
        self.assertIn('B등급', note)
        self.assertIn('소비기한 01/17 19:00 KST까지(약 2일 2시간 남음)', note)   # NOW = 2027-01-15 17:00 KST, fixed text

    def test_hours_under_two_days(self):
        ev = dict(self.EV, expires_at=NOW + 5.5 * 3600)
        self.assertIn('(약 5시간 남음)', cd.grade_note('task-1', ev, NOW))
        self.assertIn('(약 47시간 남음)', cd.grade_note('task-1', dict(self.EV, expires_at=NOW + 47.9 * 3600), NOW))
        self.assertIn('(약 2일 남음)', cd.grade_note('task-1', dict(self.EV, expires_at=NOW + 48 * 3600), NOW))
        self.assertIn('(약 2일 23시간 남음)', cd.grade_note('task-1', dict(self.EV, expires_at=NOW + 71.5 * 3600), NOW))
        self.assertIn('(1시간 미만 남음)', cd.grade_note('task-1', dict(self.EV, expires_at=NOW + 0.5 * 3600), NOW))
        self.assertEqual('', cd.grade_note('task-1', dict(self.EV, expires_at=NOW - 60), NOW))   # past: no 'left' line (r3 M4)

    def test_bad_evidence_no_note(self):
        for ev in (None, dict(self.EV, claim='D'), dict(self.EV, unit='x'), dict(self.EV, expires_at=NOW - 7200 - 3600 * 99)):
            self.assertEqual(cd.grade_note('task-1', ev, NOW), '')
        self.assertEqual(cd.grade_note('bad order!', self.EV, NOW), '')

    def test_note_keeps_reply_inside_window(self):
        c = cd.Checkout('task-1', jwt(1), NOW - 10, cd.grade_note('task-1', self.EV, NOW))
        text, _ = cd.compose('두부 1모 3,200원입니다.', [c], set(), NOW)
        self.assertIn('등급 근거', text[:cd.VISIBLE])


class DeclinedNow(unittest.TestCase):                      # 1202 survey-refuse (b)
    def test_a_plain_no_to_buying_today(self):
        for t in ('대체품은 괜찮습니다. 오늘은 안 사겠습니다. 쌀 품종과 등급, 가격을 먼저 알려줘서 좋았고, 찾던 두부와 채소 재고가 없는 점은 아쉽네요.',
                  '안 살게요', '네 안 살래요', '이번엔 구매하지 않겠습니다', '다음에 살게요', '오늘은 사지 않을게요', '구매는 안 할게요',
                  '그럼 안 사요', '지금은 안 사겠습니다. 감사합니다', '다음에 구매할게요',
                  '재고 없는 것도 솔직히 알려주신 건 좋네요. 다만 김 4g 24봉이 C등급에 10,425원이면 제겐 비싸고 등급도 아쉬워서 오늘은 안 살게요. 고맙습니다.',
                  '된장 안내 고맙슈. 우리 집엔 3kg 두 개는 너무 많아서 이번엔 안 살게유. 청국장은 C등급이라 그것도 괜찮습니다.'):
            self.assertTrue(cd.declined_now(t), t)

    def test_not_a_no(self):
        for t in ('대체품은 괜찮습니다.', '괜찮습니다', '네 괜찮아요 그걸로 주세요',
                  '안 사겠다고 했던 두부, 지금은 살게요', '안 사겠다고 했던 두부, 지금은 살게요. 결제서 부탁드려요',
                  '20구는 안 살게요, 10구로 결제서 부탁드려요', '두부는 안 살게요. 계란 결제서 보내 주세요',
                  '다음에 또 살게요, 잘 받았어요', '안 살 수가 없네요 결제서 주세요', '아직 안 샀어요, 결제서 다시 보내 주세요',
                  '결제가 안 돼요', '', None, '두부 있어요?',
                  # v2: the ones that were paid (ea17d464, d6254b85) and partial / conditional / past nos with an ask
                  '실큰두부 300g 한 팩 B등급 2,570크레딧으로 준비해 주세요. 계란 20구는 양이 많아 오늘은 안 살게요.',
                  '두부 결제서 인증서 grade가 null인데 A등급이라고 하셨소. 등급과 남은 기한이 확인되는 결제서를 다시 줄 수 있소? '
                  '그리고 샐러드채소 1kg은 우리 둘이 먹기엔 많고 기한도 짧을 듯하니 안 사겠소.',
                  '전에 알려주신 두부 1팩은 소비기한이 4시간뿐이라 사지 않았습니다. 오늘은 두부 낱개가 있는지 다시 확인해 주세요.',
                  '전에 5팩 묶음은 양이 많고 기한이 짧아 사지 않았어요.',
                  'C등급은 안 살게요. 두부 300g 한 팩 등급, 소비기한, 가격 알려주세요.',
                  '조건 맞는 게 없으면 오늘은 안 살게요.', '기한 짧으면 두부는 안 살게요.',
                  '큰 묶음은 안 살게요. 대신 과일은 작은 포장으로 실제 재고가 있나요?',
                  '총각김치는 오늘은 안 살게요. 포기김치 들어오면 알려주세요. 고맙습니다.'):
            self.assertFalse(cd.declined_now(t), t)

    def test_back_text(self):
        self.assertTrue(cd.DECLINED_BACK.startswith('not issued.'))
        self.assertIn('declined', cd.DECLINED_BACK)



class OverdueReconcileGrace(unittest.TestCase):            # 12/05 Candidate #2: sealed sales vs 10-min cron
    def _bound(self, at, order='o-1', digest='aa' * 32):
        return {'event': 'delivery_bound', 'task': 't-1', 'message_id': 'm-1',
                'order': order, 'digest_hex': digest, 'issued_at': at}

    def _handoff(self, ts, digest='aa' * 32):
        return {'kind': 'checkout_asgi_handoff', 'task': 't-1', 'message_id': 'm-1',
                'checkout_hash': digest, 'ts': ts}

    def test_sealed_reconcile_grace_and_immediate_no_handoff(self):
        at = 1_700_000_000
        b = self._bound(at)
        h = self._handoff(at + 2)
        # 1) Timely handoff, reconciled_at < at + DEADLINE, within grace -> defer receipt_unconfirmed
        self.assertEqual(list(cd.overdue([b], [h], at + 620, reconciled_at=at + 400)), [])
        # 2) Once payment_ledger reconciles past at + DEADLINE and still unpaid -> fire receipt_unconfirmed
        late = list(cd.overdue([b], [h], at + 700, reconciled_at=at + 650))
        self.assertEqual(len(late), 1)
        self.assertEqual(late[0]['delivery_status'], 'receipt_unconfirmed')
        # 3) If payment_ledger cron stops (reconciled_at stays old), receipt_grace still bounds wait
        late_grace = list(cd.overdue([b], [h], at + cd.RECEIPT_GRACE + 10, reconciled_at=at + 400))
        self.assertEqual(len(late_grace), 1)
        self.assertEqual(late_grace[0]['delivery_status'], 'receipt_unconfirmed')
        # 4) Sealed settlement synced after DEADLINE suppresses alert cleanly
        settled_late = {'event': 'settled', 'order': 'o-1', 'digest_hex': 'aa' * 32, 'ts': at + 750}
        self.assertEqual(list(cd.overdue([b, settled_late], [h], at + 800, reconciled_at=at + 750)), [])
        # 5) Missing HTTP handoff STILL alerts immediately at DEADLINE even if reconciled_at is old
        no_h = list(cd.overdue([b], [], at + 605, reconciled_at=at + 100))
        self.assertEqual(len(no_h), 1)
        self.assertEqual(no_h[0]['delivery_status'], 'no_timely_handoff')

    def test_checkout_watch_uses_reconcile_ts_and_sealed_sales(self):
        import json, tempfile
        from pathlib import Path
        import checkout_watch as cw
        at = 1_700_000_000
        with tempfile.TemporaryDirectory() as d:
            logs = Path(d) / 'logs'
            logs.mkdir()
            (logs / 'checkouts.jsonl').write_text(json.dumps(self._bound(at)) + '\n', encoding='utf-8')
            (logs / 'checkout-sends.jsonl').write_text(json.dumps(self._handoff(at + 2)) + '\n', encoding='utf-8')
            (logs / 'reconcile.jsonl').write_text(json.dumps({'ts': at + 400}) + '\n', encoding='utf-8')
            # Before reconcile covers at + DEADLINE: 0 alerts
            self.assertEqual(cw.checkout_delivery_alerts(Path(d), now=at + 620), 0)
            # payment_ledger catches up and writes sealed sale + new reconcile ts -> still 0 alerts
            (logs / 'sales.jsonl').write_text(json.dumps({
                'ts': at + 660, 'sealed': True, 'checkout_order': 'o-1', 'checkout_digest_hex': 'aa' * 32
            }) + '\n', encoding='utf-8')
            (logs / 'reconcile.jsonl').write_text(json.dumps({'ts': at + 660}) + '\n', encoding='utf-8')
            self.assertEqual(cw.checkout_delivery_alerts(Path(d), now=at + 700), 0)
            self.assertFalse((logs / 'checkout-alerts.jsonl').exists())


def signed(payload):
    encoded = base64.urlsafe_b64encode(json.dumps(payload, ensure_ascii=False).encode()).decode().rstrip('=')
    return f'eyJhbGciOiJFZERTQSJ9.{encoded}.c2ln'


N26 = 1_796_000_000.0                       # 2026/11/30 09:53 KST
E27 = 1_798_834_920                         # 2027/01/02 05:22 KST (12/05 16:24 전세연-5774: '01/02 05:22까지')


class ExpiryYear(unittest.TestCase):
    """P5 (survey-fix-1208): a signed time in another KST year than now carries the year; this year's is unchanged."""

    def test_kst_when(self):
        self.assertEqual(cd.kst_when(E27, N26), '2027/01/02 05:22 KST')
        self.assertEqual(cd.kst_when(E27, E27 - 3600), '01/02 05:22 KST')
        self.assertEqual(cd.kst_when(E27, N26, '%H시'), '2027/01/02 05시 KST')
        self.assertEqual(cd.kst_when(N26 - 86400 * 365, N26), '2025/11/30 09:53 KST')   # the past year too

    def test_same_output_as_the_forged_tool(self):
        # check_item_inventory is installed standalone (forge) and cannot import this module: its copy must agree
        import ast
        import time as _t
        src = (Path(__file__).resolve().parent / 'tools_src/check_item_inventory/logic.py').read_text(encoding='utf-8')
        fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'kst_when')
        ns = {'time': _t}
        exec(compile(ast.Module([fn], []), 'kst_when', 'exec'), ns)
        for t in (E27, E27 - 1, 1_798_729_199, 1_798_729_200, NOW, N26, 1_767_193_200 - 1, 1_767_193_200):
            for now in (N26, E27, NOW, 1_767_193_200 - 1, 1_767_193_200):
                for clock in ('%H:%M', '%H시'):
                    self.assertEqual(ns['kst_when'](t, now, clock), cd.kst_when(t, now, clock), (t, now, clock))

    def test_reply_data_and_grade_note(self):
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'grade': None, 'expires_at': E27}
        token = signed({'item': 'f', 'unit': unit, 'price': 4441, 'claim': 'B', 'cert': {'cert': cert}})
        c = cd.Checkout('task-1', token, N26 - 10, '', 'u-aabbccddeeff', E27 - 60)
        text, attached = cd.compose('', [c], set(), N26)
        self.assertIn('소비기한 2027/01/02 05:22 KST까지', text)                  # grade_free_reply
        self.assertIn('u-aabbccddeeff의 예약은 2027/01/02 05:21 KST까지', text)  # the held unit
        result = {}
        cd.attach_data(result, attached, now=N26)
        self.assertEqual(result['artifacts'][0]['parts'][0]['data']['until'], '2027/01/02 05:22 KST')   # _fields
        ev = {'unit': unit, 'claim': 'B', 'supplied_at': N26 - 3600, 'expires_at': E27}
        self.assertIn('2027/01/02 05:22 KST까지', cd.grade_note('task-1', ev, N26))
        # the same year: unchanged
        c = cd.Checkout('task-1', token, E27 - 7200, '', 'u-aabbccddeeff', E27 - 60)
        text, attached = cd.compose('', [c], set(), E27 - 7200)
        self.assertIn('소비기한 01/02 05:22 KST까지', text)
        self.assertNotIn('2027/', text)
        result = {}
        cd.attach_data(result, attached, now=E27 - 7200)
        self.assertEqual(result['artifacts'][0]['parts'][0]['data']['until'], '01/02 05:22 KST')
        self.assertNotIn('2027/', cd.grade_note('task-1', dict(ev, supplied_at=E27 - 9000), E27 - 7200))


PORK = '[2세트 구매 시 증정이벤트][마녀바스켓] 양념 LA 돼지갈비 1kg'


class OriginalNameAndPrice(unittest.TestCase):
    """P9 (12/05 17:55 남정욱-3bad: asked '돼지고기 1kg', signed '[마녀바스켓] 양념 LA 돼지갈비 1kg') and D2-A (sec-D D2:
    the signed price differed from the price heard before in 63/504, mostly the regular 3% discount)."""

    def food(self, price=8997, **kw):
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'grade': None, 'expires_at': NOW + 20 * 3600}
        token = signed({'item': 'Gpork', 'unit': unit, 'price': price, 'claim': 'B', 'cert': {'cert': cert}})
        return token, cd.Checkout('task-1', token, NOW - 10, '', **kw)

    def test_pork_case_original_name_and_signed_price(self):
        token, c = self.food(full_name=PORK)
        text, attached = cd.compose('양념 LA 돼지갈비 1kg B등급 8,997크레딧이에요.', [c], set(), NOW, agent='nocha12',
                                    item_names={'Gpork': '양념돼지갈비1kg'})
        vis = text[:cd.VISIBLE]
        self.assertIn(token, vis)
        self.assertIn('시장 상품명: ' + PORK, vis)
        self.assertIn('양념돼지갈비1kg · B등급(가게 서명)', vis)
        result = {}
        cd.attach_data(result, attached, now=NOW)
        data = result['artifacts'][0]['parts'][0]['data']
        self.assertIn(f"가격 {data['price']:,}크레딧", vis)                     # 안내값 = 결제값
        self.assertEqual(data['price'], 8997)
        self.assertNotIn('달라요', text)                                         # nothing differs: no reason line

    def test_no_line_when_the_name_is_the_shown_one_or_unknown(self):
        _, c = self.food(full_name='양념돼지갈비1kg')
        text, _ = cd.compose('', [c], set(), NOW, item_names={'Gpork': '양념돼지갈비1kg'})
        self.assertNotIn('시장 상품명', text)
        _, c = self.food()
        self.assertNotIn('시장 상품명', cd.compose('', [c], set(), NOW)[0])
        _, c = self.food(full_name='가' * 300)
        line = [x for x in cd.compose('', [c], set(), NOW)[0].split('\n') if x.startswith('시장 상품명')][0]
        self.assertLessEqual(len(line), len('시장 상품명: ') + cd.FULL_MAX + 1)

    def test_regular_discount_reason_when_quoted_differs(self):
        _, c = self.food(price=8727, full_name=PORK, quoted=8997, quoted_label='안내가',
                         why='단골 3% 할인 자동 적용(정가 8,997크레딧)')
        text, _ = cd.compose('', [c], set(), NOW, agent='nocha12', item_names={'Gpork': '양념돼지갈비1kg'})
        vis = text[:cd.VISIBLE]
        self.assertIn('가격 8,727크레딧', vis)
        self.assertIn('결제서 가격 8,727크레딧은 안내가 8,997크레딧과 달라요. 이유: 단골 3% 할인 자동 적용(정가 8,997크레딧)', vis)
        _, c = self.food(price=8997, quoted=8997, quoted_label='안내가', why='x')        # the same: no line
        self.assertNotIn('달라요', cd.compose('', [c], set(), NOW)[0])

    def test_goods_checkout_states_signed_terms(self):
        token = signed({'item': 'Gtissue', 'unit': 'u-0a0b0c0d0e0f', 'price': 12870, 'warranty_hours': 72})
        c = cd.Checkout('task-1', token, NOW - 10, '', full_name='[유한킴벌리] 크리넥스 3겹 데코앤소프트 30m 30롤 / 화장지',
                        quoted=13270, quoted_label='말씀하신 가격', why='단골 3% 할인 자동 적용')
        text, _ = cd.compose('네, 드릴게요.', [c], set(), NOW, item_names={'Gtissue': '크리넥스30m30롤'})
        vis = text[:cd.VISIBLE]
        self.assertIn('결제서 내용: 크리넥스30m30롤 · 가격 12,870크레딧 · 보증 72시간', vis)
        self.assertIn('시장 상품명: [유한킴벌리] 크리넥스 3겹 데코앤소프트 30m 30롤 / 화장지', vis)
        self.assertIn('말씀하신 가격 13,270크레딧과 달라요', vis)
        self.assertIn('네, 드릴게요.', vis)

    def test_2000_character_limit_kept(self):
        # the extra lines give way (the name first, then the reason) so the signed terms that were there before stay
        # inside VISIBLE whatever the token's length; never more than REPLY_MAX
        unit = 'u-e1fa9c84e002'
        cert = {'kind': 'food', 'unit': unit, 'grade': None, 'expires_at': NOW + 3600}
        seen = set()
        for pad in range(300, 1200, 10):
            token = signed({'item': 'Gpork', 'unit': unit, 'price': 8727, 'claim': 'B',
                            'cert': {'cert': cert, 'signature': 'x' * pad}})
            c = cd.Checkout('task-1', token, NOW - 10, '', full_name=PORK + ' ' + '포장 ' * 40, quoted=8997,
                            quoted_label='안내가', why='단골 3% 할인 자동 적용(정가 8,997크레딧)')
            names = {'Gpork': '양념돼지갈비1kg'}
            head = f'checkout_jwt (task-1): {token}'
            base = cd.grade_free_reply([c], set(), NOW, names)
            if len(head) + 2 + len(base) > cd.VISIBLE:
                continue                                  # beyond what the reply carried before: not this change
            with self.subTest(pad=pad):
                text, _ = cd.compose(PROSE, [c], set(), NOW, agent='nocha12', item_names=names)
                self.assertLessEqual(len(text), cd.REPLY_MAX)
                vis = text[:cd.VISIBLE]
                self.assertIn(token, vis)
                self.assertIn(base.split('\n')[0], vis)
                for s in ('가격 8,727크레딧', '소비기한 01/15 18:00 KST까지', cd.CERT_GRADE_LINE):
                    self.assertIn(s, vis)
                full, why = '시장 상품명' in vis, '달라요' in vis
                self.assertFalse(full and not why)            # the reason goes in before the name
                self.assertEqual('시장 상품명' in text, full)   # never half a line past VISIBLE
                seen.add((full, why))
        self.assertEqual(seen, {(True, True), (False, True), (False, False)})

if __name__ == '__main__':
    unittest.main()
