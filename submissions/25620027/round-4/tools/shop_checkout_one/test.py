"""Synthetic checks for the three preflight failures and checkout scoping."""
from pathlib import Path
from tempfile import TemporaryDirectory
import base64
import json
import runpy
import unittest

from logic import run as candidate_run

logic = candidate_run.__globals__
MARK = logic['MARK']
FISH = 'G82c2dc86'
EGG = 'Gab7c8b3d'
CATALOG = {FISH: {'name': '자반고등어'}, EGG: {'name': '한계란 유정란 20구'}}


def ticket(sku, grade, price, unit):
    claim = {'item': sku, 'claim': grade, 'price': price, 'unit': unit}
    body = base64.urlsafe_b64encode(json.dumps(claim).encode()).decode().rstrip('=')
    return {'sku': sku, 'checkout_jwt': 'synthetic.' + body + '.synthetic'}


def result(*tickets):
    return {'reply': '견적', 'data': {'checkout_jwts': list(tickets), 'checkout_jwt': tickets[0]['checkout_jwt']}}


class CandidateTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(dir=Path("state"))
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / MARK).touch()
        self.fish = ticket(FISH, 'B', 5464, 'fish-1')
        self.egg = ticket(EGG, 'B', 8400, 'egg-1')
        self.args = {'task_id': 'task-fixture-a', 'claimed_from': 'fixture-customer',
                     'text': '고등어 결제서 주세요. 유정란 20구 B등급 8,400원 두 판, 남은 기한 48시간 이상이면 주세요.'}
        self.advance = lambda args: logic['advance'](args, self.root, 1020)
        self.narrow = lambda reply, args: logic['narrow'](reply, args, CATALOG, self.root, 1020)
        self.next = {**self.args, 'text': '다음 결제서 보내 주세요.'}

    def queue(self):
        return self.narrow(result(self.fish, self.egg), self.args)

    def test_refusal_and_information_do_not_rewrite(self):
        self.queue()
        for text in ('다음 결제서는 그냥 물어본 거예요.', '다음 품목 안 살게요.',
                     '다음 결제서로 다른 걸로 안 바꿉니다.', '나머지 결제서를 받을 수 있나요?',
                     "'다음 결제서'라고 하면 되나요?", '다음 결제서?'):
            with self.subTest(text=text):
                args = {**self.next, 'text': text}
                self.assertIs(self.advance(args), args)

    def test_same_customer_different_task(self):
        self.queue()
        for change in ({'task_id': 'task-fixture-b'}, {'claimed_from': 'someone-else'}, {'task_id': ''}):
            args = {**self.next, **change}
            self.assertIs(self.advance(args), args)

    def test_exact_grade_price_quantity_and_condition_forwarded(self):
        self.queue()
        req = self.advance(self.next)
        for text in (EGG, 'B등급', '8,400원', '두 판', '48시간 이상', '20구'):
            self.assertIn(text, req['text'])
        self.assertEqual(req[logic['NEXT_ITEM']]['quantity'], '두 판')

    def test_two_goods_joined_without_comma(self):
        rice='G08f8a849'
        catalog={**CATALOG,rice:{'name':'독도사랑 새청무 쌀 5kg'}}
        claim=logic['payload'](self.egg['checkout_jwt'])
        prefix='새청무 쌀 5kg A등급 18,200원 한 포대와 '
        item=logic['pending_item'](claim,catalog,
            prefix+'유정란 20구 B등급 8,400원 두 판, 남은 기한 48시간 이상이면 결제서 주세요.',
            {rice,EGG})
        self.assertNotIn('18,200',item['terms'])
        self.assertEqual(item['quantity'],'두 판')
        self.assertIn('48시간 이상',item['terms'])
        for egg in ('유정란 B등급 8,500원', '유정란 A등급 8,400원','유정란은 물어본 거예요'):
            self.assertIsNone(logic['pending_item'](claim,catalog,prefix+egg,{rice,EGG}))

    def test_wrong_price_or_grade_cannot_be_delivered(self):
        self.queue()
        req = self.advance(self.next)
        for wrong in (ticket(EGG, 'B', 8890, 'egg-2'), ticket(EGG, 'A', 8400, 'egg-3'), self.fish):
            self.assertEqual(self.narrow(result(wrong), req)['data'], {})
        self.assertIn(logic['NEXT_ITEM'], self.advance(self.next))
        self.assertEqual(self.narrow(result(self.egg), req)['data']['checkout_jwts'], [self.egg])
        self.assertIs(self.advance(self.next), self.next)

    def test_single_info_and_refund_keep_reply(self):
        self.queue()
        for reply in (result(self.egg), {'reply': '재고를 알려 드립니다.', 'data': {}},
                      {'reply': '환불 상태를 확인합니다.', 'data': None}):
            self.assertIs(self.narrow(reply, self.args), reply)
        self.assertIn(logic['NEXT_ITEM'], self.advance(self.next))

    def test_only_omitted_holds_for_this_task_released(self):
        holds = {'fish-1': {'task': self.args['task_id']}, 'egg-1': {'task': self.args['task_id']},
                 'egg-other': {'task': 'other'}}
        path = self.root / 'checkout-reservations.json'
        path.write_text(json.dumps(holds))
        self.assertEqual(self.queue()['data']['checkout_jwts'], [self.fish])
        self.assertEqual(set(json.loads(path.read_text())), {'fish-1', 'egg-other'})

    def test_c134_prefixed_next_request(self):
        self.queue()
        req = self.advance({**self.args, 'text': '고등어 잘 샀습니다. 다음 결제서 부탁드려요.'})
        self.assertEqual(req[logic['NEXT_ITEM']]['sku'], EGG)
        for text in ('고등어 잘 샀어요. 다음 결제서는 안 살게요.', '다음 결제서 부탁하면 언제 오나요?'):
            args = {**self.args, 'text': text}
            self.assertIs(self.advance(args), args)

    def test_c134_paid_item_signed_again_keeps_waiting_item(self):
        self.queue()
        out = self.narrow(result(self.fish, self.egg), {**self.args, 'text': '고등어 결제했어요. 유정란 20구도 주세요.'})
        self.assertEqual(out['data']['checkout_jwts'], [self.egg])
        self.assertIs(self.advance(self.next), self.next)

    def test_c134_rebuy_keeps_first_ticket(self):
        self.queue()
        out = self.narrow(result(self.fish, self.egg), {**self.args, 'text': '고등어 잘 샀어요. 고등어 하나 더, 유정란도 주세요.'})
        self.assertEqual(out['data']['checkout_jwts'], [self.fish])

    def test_c134_v3_information_rides_along_and_refund_keeps_live_choice(self):
        self.queue()
        req = self.advance({**self.args, 'text': '고등어는 결제했어요. 다음 결제서 부탁합니다. 수수료 포함 최종 금액도 알려주이소.'})
        self.assertEqual(req[logic['NEXT_ITEM']]['sku'], EGG)
        self.assertIn('최종 금액도 알려주이소', req['text'])
        args = {**self.args, 'text': '다음 결제서 부탁드려요. 결제가 실패했는지 확인해 주세요.'}
        self.assertIs(self.advance(args), args)
        out = self.narrow(result(self.fish, self.egg), {**self.args, 'text': '고등어 샀습니다. 환불해 주세요.'})
        self.assertEqual(out['data']['checkout_jwts'], [self.fish])

    def test_c134_review_refusals_and_failed_payment_keep_live_behaviour(self):
        self.queue()
        for text in ('다음 결제서는 보내 주지 마세요.', '다음 품목은 빼 주세요.', '다음 결제서는 잠시 기다려 주세요.',
                     '다음 결제서 보내 주셨나요', '다음 결제서는 확인 후에 다시 부탁드릴게요.'):
            args = {**self.args, 'text': text}
            self.assertIs(self.advance(args), args)
        out = self.narrow(result(self.fish, self.egg),
                          {**self.args, 'text': '고등어 결제했는데 서명 오류로 실패했어요. 고등어 결제서 다시 주세요.'})
        self.assertEqual(out['data']['checkout_jwts'], [self.fish])


def test(run, kit):
    assert '134' in run({},kit)['mode']
    outcome=unittest.TestResult()
    unittest.defaultTestLoader.loadTestsFromTestCase(CandidateTest).run(outcome)
    if not outcome.wasSuccessful() or outcome.testsRun!=12:
        raise AssertionError(outcome.failures+outcome.errors)
