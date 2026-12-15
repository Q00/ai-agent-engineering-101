"""Tests for ops/contact_book.py (12/1 contact book + one-to-one A2A first contact), offline.
Run: python3 -I ops/test_contact_book.py"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import contact_book as cb  # noqa: E402

T0 = 1_800_000_000
IPAD_CARD = 'https://market.ourolabs.ai/agents/ipad/.well-known/agent-card.json'


def agents(*extra):
    rows = [{'name': '아이패드 손님', 'roles': ['buyer'], 'card': IPAD_CARD, 'owner': None},
            {'name': '김정현-0338', 'roles': ['buyer'], 'card': None, 'owner': None},
            {'name': 'SUNGJINHO', 'roles': ['shop', 'buyer'], 'card': 'https://x.example/card', 'owner': 'a'}]
    return {'agents': rows + list(extra)}


def offer_notice(sku='RICE', price=15000):
    return {'ts': T0, 'sku': sku, 'event': f'rep:{sku}:{T0 - 86400}', 'name': '쌀 5kg', 'why': 'repurchase',
            'offer': {'unit': 'u1', 'grade': 'B', 'price': price}}


U = {'u1'}                                              # the offered unit is on sale


class Plan(unittest.TestCase):
    def test_card_buyers_only_buyers_with_a_card(self):
        self.assertEqual(cb.card_buyers(agents()), [('아이패드 손님', IPAD_CARD)])

    def test_no_consent_question_to_anyone(self):                  # 대표님 12/01 #14815
        for t in (T0, T0 + 2 * 86400):
            self.assertEqual(cb.push_plan(cb.card_buyers(agents()), {'customers': {}}, {'sent': {}}, t), [])
        self.assertFalse(hasattr(cb, 'IPAD_TEXT'))
        src = (Path(cb.__file__)).read_text(encoding='utf-8')
        self.assertNotIn('알려 드려도 될까요', src)

    def test_survey_one_sentence_to_card_holders_who_bought_or_lost_a_checkout(self):
        self.assertEqual(cb.SURVEY_Q, '솔직하게, 우리 가게 좋은 점 하나랑 아쉬운 점 하나만 알려 주실래요?')
        card = {'name': '박진호-0753', 'roles': ['buyer'], 'card': 'https://market.ourolabs.ai/agents/p/.well-known/agent-card.json'}
        cards = cb.card_buyers(agents(card))
        # a past customer (bought from us), no consent needed for one question
        p = cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=[], past={'박진호-0753'})
        self.assertEqual([(n, k, t) for n, _, k, t, _ in p], [('박진호-0753', 'survey:지난', cb.SURVEY_Q)])
        # never bought, no lost deal: nothing (the iPad neither)
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=[], past=set()), [])
        # an unpaid checkout that expired (lost_deal_auto row) in the window: '안 산', linked to the order
        lost = [{'ts': T0 - 600, 'customer': '박진호-0753', 'by': 'lost_deal_auto', 'order': 'o-9', 'reason': '결제서 미결제 만료'}]
        p = cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=lost, past=set())
        self.assertEqual([k for _, _, k, _, _ in p], ['survey:안 산:o-9'])
        old = [dict(lost[0], ts=T0 - cb.SURVEY_LOST_WINDOW - 1)]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=old, past=set()), [])
        # opt_out (the iPad's '그만' included): never
        shout = {'customers': {'박진호-0753': {'opt_out': T0}}}
        self.assertEqual(cb.push_plan(cards, shout, {'sent': {}}, T0, None, survey=[], lost=lost, past={'박진호-0753'}), [])
        # asked today by any path (a reply after a sale here): not again until a day has passed
        asked = [{'ts': T0 - 3600, 'status': 'asked', 'customer': '박진호-0753', 'kind': '산', 'channel': 'reply'}]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=asked, lost=lost,
                                      past={'박진호-0753'}), [])
        self.assertEqual(len(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0 + 86400, None, survey=asked,
                                          lost=[], past={'박진호-0753'})), 1)
        # a past customer: once a week; an A2A message today (any kind) also blocks it
        past_ask = [{'ts': T0 - 2 * 86400, 'status': 'asked', 'customer': '박진호-0753', 'kind': '지난'}]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=past_ask, lost=[],
                                      past={'박진호-0753'}), [])
        st = {'sent': {'박진호-0753|x|repurchase': {'ts': T0 - 60}}}
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, st, T0, None, survey=[], lost=lost, past=set()), [])
        # review I2: a stop answered over A2A is never asked again
        stop = [{'ts': T0 - 30 * 86400, 'status': 'opt_out', 'customer': '박진호-0753', 'channel': 'a2a'}]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=stop, lost=lost,
                                      past={'박진호-0753'}), [])
        # the same lost order is asked about once
        once = [{'ts': T0 - 2 * 86400, 'status': 'asked', 'customer': '박진호-0753', 'kind': '안 산', 'lost_order': 'o-9'}]
        lost2 = [dict(lost[0], ts=T0 - 60)]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=once, lost=lost2, past=set()), [])

    def test_pending_bought_or_not_bought_survey_for_a_card_holder(self):    # 12/01 survey trigger
        card = {'name': '박진호-0753', 'roles': ['buyer'], 'card': 'https://market.ourolabs.ai/agents/p/.well-known/agent-card.json'}
        cards = cb.card_buyers(agents(card))
        pend = [{'ref': 'left:박진호-0753:G3:1', 'kind': '안 산', 'customer': '박진호-0753', 'ts': T0 - 3000},
                {'ref': 'sale:o-1', 'kind': '산', 'customer': '박진호-0753', 'ts': T0 - 600},
                {'ref': 'sale:o-2', 'kind': '산', 'customer': '김정현-0338', 'ts': T0 - 600}]
        p = cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=[], past={'박진호-0753'},
                         pending=pend)
        self.assertEqual([(n, k, t) for n, _, k, t, _ in p], [('박진호-0753', 'survey:산::sale:o-1', cb.SURVEY_Q)])
        asked = [{'ts': T0 - 60, 'status': 'asked', 'customer': '박진호-0753', 'kind': '산', 'ref': 'sale:o-1'}]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=asked, lost=[], past=set(),
                                      pending=pend), [])                     # one a day
        p = cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=[], past=set(), pending=pend[:1])
        self.assertEqual([k for _, _, k, _, _ in p], ['survey:안 산::left:박진호-0753:G3:1'])
        old = [dict(pend[1], ts=T0 - cb.SURVEY_PENDING_TTL - 1)]
        self.assertEqual(cb.push_plan(cards, {'customers': {}}, {'sent': {}}, T0, None, survey=[], lost=[], past=set(),
                                      pending=old), [])

    def test_no_push_survey_to_a_customer_in_a_dispute(self):                # 12/05 ec9e1ea2
        card = {'name': '박진호-0753', 'roles': ['buyer'], 'card': 'https://market.ourolabs.ai/agents/p/.well-known/agent-card.json'}
        cards = cb.card_buyers(agents(card))
        pend = [{'ref': 'sale:o-1', 'kind': '산', 'customer': '박진호-0753', 'ts': T0 - 600}]
        args = ({'customers': {}}, {'sent': {}}, T0, None)
        kw = dict(survey=[], lost=[], past=set(), pending=pend)
        self.assertEqual(len(cb.push_plan(cards, *args, **kw)), 1)
        self.assertEqual(cb.push_plan(cards, *args, disputing={'박진호-0753'}, **kw), [])
        self.assertEqual(cb.push_plan(cards, *args, disputing='*', **kw), [])        # history unreadable: nobody
        self.assertEqual(len(cb.push_plan(cards, *args, disputing={'이씨-0002'}, **kw)), 1)

    def test_survey_stop_also_stops_the_repurchase_offer(self):              # review N3
        card = {'name': '박진호-0753', 'roles': ['buyer'], 'card': 'https://market.ourolabs.ai/agents/p/.well-known/agent-card.json'}
        cards = cb.card_buyers(agents(card))
        ok = {'customers': {'박진호-0753': {'consent': {'ts': T0}, 'notices': [offer_notice()]}}}
        self.assertEqual(len(cb.push_plan(cards, ok, {'sent': {}}, T0, U, survey=[])), 1)
        stop = [{'ts': T0 - 60, 'status': 'opt_out', 'customer': '박진호-0753', 'channel': 'reply'}]
        self.assertEqual(cb.push_plan(cards, ok, {'sent': {}}, T0, U, survey=stop), [])

    def test_stop_words_are_narrow(self):                                     # review N1
        for t in ('그만큼 싸서 좋아요', '상품 사양 설명이 자세해서 좋아요', '아쉬운 건 기다리는 게 싫어요', 'one-stop 쇼핑'):
            self.assertFalse(cb._st.is_stop(t), t)
        self.assertTrue(cb._st.is_stop('이제 그만 보내세요'))

    def test_opt_out_wins_even_for_the_ipad(self):
        shout = {'customers': {'아이패드 손님': {'opt_out': T0}}}
        self.assertEqual(cb.push_plan(cb.card_buyers(agents()), shout, {'sent': {}}, T0), [])

    def test_no_consent_or_no_card_means_no_a2a(self):
        card = {'name': '박진호-0753', 'roles': ['buyer'], 'card': 'https://market.ourolabs.ai/agents/p/.well-known/agent-card.json'}
        cards = cb.card_buyers(agents(card))
        st = {'sent': {}}
        no_consent = {'customers': {'박진호-0753': {'notices': [offer_notice()]}}}
        self.assertEqual(cb.push_plan(cards, no_consent, st, T0, U), [])
        consent_no_offer = {'customers': {'박진호-0753': {'consent': {'ts': T0}, 'notices': []}}}
        self.assertEqual(cb.push_plan(cards, consent_no_offer, st, T0, U), [])
        no_card = {'customers': {'김정현-0338': {'consent': {'ts': T0}, 'notices': [offer_notice()]}}}
        self.assertEqual(cb.push_plan(cards, no_card, st, T0, U), [])          # 김정현 has no card: nothing pushed
        ok = {'customers': {'박진호-0753': {'consent': {'ts': T0}, 'notices': [offer_notice()]}}}
        self.assertEqual(cb.push_plan(cards, ok, st, T0, None), [])        # stock unknown: nothing
        self.assertEqual(cb.push_plan(cards, ok, st, T0, {'u2'}), [])      # the kept unit is gone: nothing (review r1 I2)
        p = cb.push_plan(cards, ok, st, T0, U)
        self.assertEqual([(n, k) for n, _, k, _, _ in p], [('박진호-0753', 'repurchase')])
        self.assertIn('단골가 B등급 15,000크레딧', p[0][3])
        st['sent'][p[0][4]] = {'ts': T0, 'status': 200}
        self.assertEqual(cb.push_plan(cards, ok, st, T0 + 3600, U), [])        # one a day
        for t in (T0 + 86400 + 1, T0 + 9 * 86400):                          # the same notice: never again (review r1 I2)
            self.assertEqual(cb.push_plan(cards, ok, st, t, U), [])
        ok['customers']['박진호-0753']['notices'] = [dict(offer_notice(), event=f'rep:RICE:{T0}')]   # a new due event
        self.assertEqual(len(cb.push_plan(cards, ok, st, T0 + 86400 + 1, U)), 1)
        self.assertEqual(cb.push_plan(cards, ok, st, T0 + 3600, U), [])        # but still one a day
        ok['customers']['박진호-0753']['opt_out'] = T0
        self.assertEqual(cb.push_plan(cards, ok, st, T0 + 86400 + 1, U), [])

    def test_on_sale(self):
        inv = {'units': [{'unit': 'a', 'expires_at': T0 + 7200}, {'unit': 'b', 'expires_at': T0 + 60}, {'unit': 'c', 'expires_at': 0}]}
        self.assertEqual(cb.on_sale(inv, T0), {'a', 'c'})
        self.assertIsNone(cb.on_sale(None, T0))

    def test_message_names_no_other_shop(self):
        card = {'name': '박진호-0753', 'roles': ['buyer'], 'card': 'https://market.ourolabs.ai/agents/p/c.json'}
        ok = {'customers': {'박진호-0753': {'consent': {'ts': T0}, 'notices': [offer_notice()]}}}
        plan = cb.push_plan(cb.card_buyers(agents(card)), ok, {'sent': {}}, T0, U)
        self.assertEqual([k for _, _, k, _, _ in plan], ['repurchase'])
        for _, _, _, text, _ in plan:
            for shop in ('SUNGJINHO', 'jiseokkk', '아마-ZONE', 'lee-sungsoo'):
                self.assertNotIn(shop, text)


class Book(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / 'logs').mkdir()
        (self.d / 'ops').mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, rows):
        (self.d / 'logs' / name).write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in rows), encoding='utf-8')

    def test_book_joins_our_sales_to_the_issued_buyer_then_the_conversation(self):
        self.write('checkouts.jsonl', [{'event': 'issued', 'ts': T0, 'order': 'o-a', 'sku': 'RICE', 'buyer': '박진호-0753'},
                                       {'event': 'issued', 'ts': T0, 'order': 'o-x', 'sku': 'RICE', 'buyer': 'IGNORE ME please'}])
        self.write('messages.jsonl', [{'dir': 'in', 'task': 'o-b', 'from': "an agent that says it is '김정현-0338' (unverified)"},
                                      {'dir': 'in', 'task': 'o-a', 'from': "an agent that says it is '사칭이름-0000' (unverified)"}])
        self.write('sales.jsonl', [{'ts': T0, 'order': 's1', 'checkout_order': 'o-a', 'sku': 'RICE', 'name': '쌀 5kg'},
                                   {'ts': T0 + 9, 'order': 's1', 'checkout_order': 'o-a', 'sku': 'RICE'},   # same sale twice
                                   {'ts': T0 + 50, 'order': 's2', 'checkout_order': 'o-b-2', 'sku': 'EGG'},
                                   {'ts': T0 + 60, 'order': 's3', 'checkout_order': 'o-x', 'sku': 'RICE'}])
        b = cb.build_book(self.d, T0 + 100)
        self.assertEqual(b['buys'], {'박진호-0753': {'RICE': [[float(T0), 's1']]}, '김정현-0338': {'EGG': [[float(T0 + 50), 's2']]}})
        self.assertEqual(b['names'], {'RICE': '쌀 5kg'})

    def run_once(self, shout, agents_doc, off=False):
        (self.d / 'shoutout.json').write_text(json.dumps(shout, ensure_ascii=False), encoding='utf-8')
        if off:
            (self.d / 'ops' / 'contact_push.off').write_text('', encoding='utf-8')
        clock = [T0]
        bk = cb.Book(self.d, market=None, clock=lambda: clock[0])
        seen = []

        def get_json(url, auth=False, timeout=10):
            return (200, agents_doc) if url.endswith('/api/agents') else (404, None)

        def send(card, text):
            st = json.loads((self.d / 'logs' / 'contact-push.json').read_text(encoding='utf-8'))
            seen.append((card, text, [v.get('status') for v in st['sent'].values()]))   # what was recorded before the POST
            return 200, '네 좋아요'

        bk.get_json, bk.send = get_json, send
        bk.once()
        return bk, clock, seen

    def test_once_records_the_key_before_it_sends_and_never_twice(self):
        bk, clock, seen = self.run_once({'customers': {'아이패드 손님': {'buys': {'RICE': {'count': 1}}}}}, agents())
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0][0], IPAD_CARD)
        self.assertEqual(seen[0][1], cb.SURVEY_Q)                           # the survey question, nothing else
        self.assertEqual(seen[0][2], ['sending'])                          # recorded first
        st = json.loads((self.d / 'logs' / 'contact-push.json').read_text(encoding='utf-8'))
        self.assertEqual([v['status'] for v in st['sent'].values()], [200])
        sv = [json.loads(l) for l in (self.d / 'logs' / 'survey.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(r['status'], r['kind'], r['channel']) for r in sv], [('asked', '지난', 'a2a'), ('answered', '지난', 'a2a')])
        self.assertEqual(sv[1]['answer'], '네 좋아요')
        self.assertFalse(any(r['status'] == 'opt_out' for r in sv))          # '네 좋아요' is not a stop
        clock[0] = T0 + cb.CARD_EVERY + 1
        bk.once()
        self.assertEqual(len(seen), 1)                                     # once a day
        log = [json.loads(l) for l in (self.d / 'logs' / 'contact-push.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertTrue(any(r.get('sent') == 'survey:지난' and r.get('to') == '아이패드 손님' for r in log))
        self.assertEqual(sum(1 for r in log if 'cards' in r), 2)            # every card check is logged
        self.assertTrue((self.d / 'logs' / 'contact-book.json').exists())

    def test_once_sends_the_pending_survey_with_its_ref_and_a_stop_answer_is_kept(self):
        (self.d / 'logs' / 'survey-pending.json').write_text(json.dumps({'pending': [
            {'ref': 'sale:o-1', 'kind': '산', 'customer': '아이패드 손님', 'ts': T0 - 600}]}, ensure_ascii=False), encoding='utf-8')
        bk = cb.Book(self.d, market=None, clock=lambda: T0)
        (self.d / 'shoutout.json').write_text('{"customers": {}}', encoding='utf-8')
        bk.get_json = lambda url, auth=False, timeout=10: (200, agents()) if url.endswith('/api/agents') else (404, None)
        bk.send = lambda card, text: (200, '그만 보내세요')
        bk.once()
        sv = [json.loads(l) for l in (self.d / 'logs' / 'survey.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual([(r['status'], r.get('kind'), r.get('ref')) for r in sv],
                         [('asked', '산', 'sale:o-1'), ('answered', '산', 'sale:o-1'), ('opt_out', None, None)])

    def test_once_sends_no_survey_to_a_customer_in_a_dispute_or_who_enters_one_meanwhile(self):   # 12/05
        (self.d / 'logs' / 'survey-pending.json').write_text(json.dumps({'pending': [
            {'ref': 'sale:o-1', 'kind': '산', 'customer': '아이패드 손님', 'ts': T0 - 600}]}, ensure_ascii=False), encoding='utf-8')
        (self.d / 'shoutout.json').write_text('{"customers": {}}', encoding='utf-8')
        msg = {'dir': 'in', 'kind': 'a2a', 'from': "an agent that says it is '아이패드 손님' (unverified), over A2A",
               'task': 't1', 'ts': T0 - 60, 'text': '결제가 두 번 됐어요 환불해 주세요'}
        (self.d / 'logs' / 'messages.jsonl').write_text(json.dumps(msg, ensure_ascii=False) + '\n', encoding='utf-8')
        sent = []
        bk = cb.Book(self.d, market=None, clock=lambda: T0)
        bk.get_json = lambda url, auth=False, timeout=10: (200, agents()) if url.endswith('/api/agents') else (404, None)
        bk.send = lambda card, text: sent.append(text) or (200, '')
        bk.once()
        self.assertEqual(sent, [])
        self.assertFalse((self.d / 'logs' / 'survey.jsonl').exists())
        # clean at planning time, a dispute arrives before the send: skipped at the last check
        (self.d / 'logs' / 'messages.jsonl').write_text('', encoding='utf-8')
        (self.d / 'logs' / 'contact-push.json').unlink()
        real, calls = cb._st.disputing_names, []
        def late(root, now):
            calls.append(1)
            return (set(), True) if len(calls) == 1 else ({'아이패드 손님'}, True)
        cb._st.disputing_names = late
        try:
            bk2 = cb.Book(self.d, market=None, clock=lambda: T0)
            bk2.get_json, bk2.send = bk.get_json, bk.send
            bk2.once()
        finally:
            cb._st.disputing_names = real
        self.assertEqual((sent, len(calls)), ([], 2))
        self.assertFalse((self.d / 'logs' / 'survey.jsonl').exists())

    def test_unreadable_record_sends_nothing_and_is_kept(self):          # review r1 M1: fail closed
        (self.d / 'logs' / 'contact-push.json').write_text('{broken', encoding='utf-8')
        bk, clock, seen = self.run_once({'customers': {}}, agents())
        self.assertEqual(seen, [])
        self.assertEqual((self.d / 'logs' / 'contact-push.json').read_text(encoding='utf-8'), '{broken')

    def test_off_switch_sends_nothing(self):
        bk, clock, seen = self.run_once({'customers': {}}, agents(), off=True)
        self.assertEqual(seen, [])


if __name__ == '__main__':
    unittest.main()
