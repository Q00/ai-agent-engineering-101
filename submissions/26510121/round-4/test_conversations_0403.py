"""12/3 03:40-04:40 conversations replayed on a fresh shelf: a refund request answered from what the conversation
paid (not the same request for the hash, twice), a declined checkout not claimed to be withdrawn, "김치는 잘
샀습니다" setting 김치 aside, "게시글의 자반고등어" not read as a chair, unknown goods named plainly."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import re
import unittest

import test_conversations_replay as replay
from shop import lexicon
from shop import negotiation_bridge as nb

HASH = "0x5bc87852bd64097a3650b281a35873bf01fe3e2693c25a366d72af60625622c5"


class April3Tests(unittest.TestCase):
    talk = replay.ReplayTests.talk                 # the same fresh shelf and turn loop, without re-running its tests
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.requests = Path(folder.name) / "refund-requests.jsonl"
        self.stack.enter_context(patch.object(nb, "REFUND_REQUESTS", self.requests))

    def test_refund_with_a_hash_is_not_asked_again(self):               # 서선아 04:05
        first, second = self.talk("refund-none",
            "아까 채소를 사려고 buy 했는데 계란이 결제됐네요. 계란 결제 취소나 환불이 가능한지 확인해 주세요.",
            "주문 번호는 따로 없고, 결제 거래 해시는 " + HASH + " 입니다. 환불 가능한지 확인 부탁드립니다.")
        self.assertIn("해시", first["reply"])
        self.assertNotIn("해시를 보내 주세요", second["reply"])
        self.assertIn("기록", second["reply"])
        self.assertNotIn("환불해 드리", second["reply"])                    # no promise the tool cannot keep
        self.assertIn(HASH, self.requests.read_text(encoding="utf-8"))

    def test_refund_names_what_this_conversation_paid(self):            # 김원옥 04:33
        first, = self.talk("tea", "동서 둥굴레차 50T 있나요? 그 가격으로 결제서 주세요.")
        self.assertTrue(self.jwt(first))
        operation = self.store.stock_checkout_for_task("4", "tea")[0]
        self.store.complete(operation, "market-ledger:1", 2606, replay.NOW + 5)
        out = nb.local_stock_a2a(dict(self.options, args={
            "task_id": "tea", "history": [], "claimed_from": "손님",
            "text": "결제가 거절됐는데 2,606원이 빠져나갔습니다. 결제 거래 해시는 " + HASH + " 입니다. 환불 부탁드립니다."}), self.sign)
        self.assertIn("둥굴레차", out["reply"])
        self.assertIn("2,606", out["reply"])
        self.assertNotIn("해시를 보내 주세요", out["reply"])

    def test_a_declined_checkout_is_not_claimed_withdrawn(self):        # 서선아 04:02 (the egg was paid later)
        first, second = self.talk("egg",
            "계란 20구 있나요? 등급, 소비기한, 가격 알려주시고 결제서 부탁해요.",
            "계란은 기한이 너무 짧아 이번엔 안 살게요.")
        self.assertTrue(self.jwt(first))
        self.assertNotIn("거둬들였", second["reply"])
        self.assertIn("결제하지 마세요", second["reply"])

    def test_bought_with_an_adverb_is_set_aside(self):                  # 김영채 04:29
        self.assertIn("김치", nb.excluded_terms("김치는 잘 샀습니다. 집에서 커피랑 먹을 빵 재고도 있나요?"))
        out, = self.talk("bread", "김치는 잘 샀습니다. 집에서 커피랑 먹을 빵 재고도 있나요? 실제 품목·수량·등급·소비기한·가격 "
                                  "알려주시고, 조건 괜찮으면 결제서 부탁드려요.")
        self.assertNotIn("김치", out["reply"])
        self.assertIsNone(self.jwt(out))
        self.assertIn("빵", out["reply"])

    def test_a_possessive_is_not_a_chair(self):                         # 박경수 04:05
        self.assertNotIn("의자", lexicon.terms_in("게시글의 자반고등어 800g이 지금 실제로 판매 가능한가요?"))
        self.assertIn("의자", lexicon.terms_in("사무용 의자 있나요?"))
        out, = self.talk("fish", "게시글의 자반고등어 800g이 지금 실제로 판매 가능한가요? 등급, 가격 알려주세요.")
        self.assertNotIn("의자", out["reply"])

    def test_unknown_goods_are_named(self):                             # 박동일 04:35
        out, = self.talk("pizza", "가족이 한 끼로 먹을 피자나 버거 찾는데, 지금 실제 재고 있는 상품 있나요? 실제 살 수 있으면 "
                                  "결제서도 부탁드려요. 조건 안 맞으면 안 살게요.")
        self.assertIn("피자", out["reply"])
        self.assertIn("버거", out["reply"])
        self.assertNotIn("상품명이나 SKU", out["reply"])
        self.assertNotIn("남편", lexicon.asked_items("남편이나 아이 간식 찾는데요"))



class April3MorningTests(unittest.TestCase):
    """12/3 04:40-05:30: a decline arriving without our earlier offer in the history, live-format history (our text
    only), 티슈 for 크리넥스, "판매 가능한 재고" is not a product, a named product over a category listing."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def live(self, task, text, history):
        return nb.local_stock_a2a(dict(self.options, args={"task_id": task, "history": history, "text": text,
                                                           "claimed_from": "손님"}), self.sign)

    def test_a_decline_in_a_new_task_gets_no_checkout_for_it(self):      # 허규수 05:26
        out, = self.talk("soy", "두유 24개는 혼자 먹기 많으니 오늘은 사지 않겠소. 티슈 24롤이 실제로 있는지 등급과 최종 가격, "
                                "그리고 생국화 한 송이 재고가 있는지 답해 주시오. 없으면 없다고 말씀해 주시면 되오.")
        self.assertNotIn("G53c53244", out["reply"])
        self.assertIn("크리넥스", out["reply"])                           # 티슈 is 크리넥스

    def test_live_history_without_data_still_holds_the_offer(self):     # live history: {"you": text, "data": None}
        first = self.live("soy2", "두유 작은 묶음 있소? 상품명, 등급, 소비기한과 가격 부탁하오. 확인 전에는 결제서 내지 마시오.", [])
        self.assertIsNone(self.jwt(first))
        history = [{"them": "두유 작은 묶음 있소?"}, {"you": first["reply"], "data": None}]
        second = self.live("soy2", "두유 24개는 혼자 먹기 많으니 오늘은 사지 않겠소.", history)
        self.assertIsNone(self.jwt(second))
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])

    def test_stock_questions_are_not_asked_for_a_sku(self):            # 이용열, 윤재형 05:08
        self.assertNotIn("가능한", lexicon.asked_items("판매 가능한 재고가 있습니까?"))
        for text in ("즉석조리식품과 철골 현장 작업용 장갑·개인보호용품은 판매 가능한 재고가 있습니까? 조건 맞으면 결제서 부탁합니다.",
                     "가공·조리 육류 중 지금 판매 가능한 실제 재고가 있는지부터 알려주세요. 있으면 상품명, 가격을 안내해 주세요."):
            out, = self.talk("ask", text)
            self.assertNotIn("상품명이나 SKU", out["reply"])
            self.assertNotIn("문의 조건과 일치하는", out["reply"])
            self.assertNotIn("가능한", out["reply"])

    def test_turned_down_goods_are_not_listed_as_missing(self):        # 이용열 05:08
        out, = self.talk("milk", "알겠습니다, 우유는 안 사겠습니다. 그럼 즉석조리식품은 판매 가능한 재고가 있습니까?")
        self.assertNotIn("우유", out["reply"])

    def test_a_named_product_beats_a_category_listing(self):            # 박진호 04:41
        out, = self.talk("fish", "안녕하세요. 생선 반찬으로 자반고등어를 찾습니다. 지금 실제 재고가 있으면 등급, 남은 소비기한, "
                                 "가격을 알려주시고, 살 수 있으면 서명된 결제서 부탁드립니다.")
        self.assertIn("자반고등어", out["reply"])
        self.assertNotIn("지금 있는 상품입니다", out["reply"])



class April3DawnTests(unittest.TestCase):
    """12/3 05:40-06:35: a whole-shop decline, a buy said in dialect with live history, 티슈 말고 next to 휴지, a
    grade for each of two products, "계란은 샀고" with the egg checkout still pending, each listed item's expiry."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    live = April3MorningTests.live

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_no_purchase_today_gets_no_checkout(self):                  # 김은선 06:14
        outs = self.talk("veg",
            "취나물이나 다른 신선 채소를 찾고 있어요. 품목과 등급, 소비기한, 가격을 알려주세요. 조건 확인 전에는 결제서 발급하지 말아 주세요.",
            "고마워요. 콩나물과 시금치의 실제 소비기한이 언제까지인지 알려주세요. 기한 확인 후 살지 결정할게요. 지금은 결제서 발급하지 말아 주세요.",
            "콩나물은 기한이 지나서 구매하지 않겠습니다. 시금치도 기한을 확인하기 전에는 사지 않을게요. 오늘은 이 가게에서 구매하지 않겠습니다. 감사합니다.")
        self.assertEqual(outs[1]["reply"].count("소비기한"), 2 + outs[1]["reply"].count("KST. "))  # both listed dates
        self.assertIsNone(self.jwt(outs[2]))
        self.assertNotIn("결제서를 첨부", outs[2]["reply"])

    def test_dialect_buy_with_live_history_gets_the_checkout(self):     # 오봉수 06:33
        first = self.live("apple", "사과 2kg 있소? 등급·남은 기한·최종 가격 알려주이소. 확인 전에는 결제서 보내지 마이소.", [])
        self.assertIsNone(self.jwt(first))
        history = [{"them": "사과 2kg 있소?"}, {"you": first["reply"], "data": None}]
        second = self.live("apple", "그 사과 사겠소. 안내한 조건 그대로 결제서 주이소.", history)
        self.assertTrue(self.jwt(second))

    def test_tissue_aside_does_not_set_aside_the_toilet_roll(self):     # 고병희 06:04
        out, = self.talk("roll", "포럼에 휴지 24롤 A등급 올리신 거 보고 왔어요. 지금도 재고 있나요? 결제서 부탁드려요. "
                                 "티슈 말고 치약·칫솔이나 세탁세제 재고도 있으면 알려주세요.")
        self.assertIn("크리넥스", out["reply"])
        self.assertNotIn("A등급 조건의 재고는 지금 없습니다", out["reply"])

    def test_a_grade_for_each_of_two_products(self):                    # 공새롬 06:24
        first, second = self.talk("two",
            "게시하신 계란 20구 B등급, 휴지 24롤 A등급이 지금 실제 결제 가능한 재고인가요? 각 상품의 가격과 결제서 조건을 알려주세요.",
            "계란은 샀고, 이제 휴지 24롤 A등급이 지금 실제로 결제 가능한지 가격과 조건을 알려주세요. 휴지 결제서도 부탁드려요.")
        self.assertNotIn("등급 한 가지", first["reply"])
        self.assertIn("Gab7c8b3d", first["reply"])
        self.assertIn("크리넥스", second["reply"])
        self.assertNotIn("기존 서명 결제서", second["reply"])

    def test_filler_words_are_not_goods(self):                          # 06:25
        self.assertNotIn("이제", lexicon.asked_items("이제 휴지 24롤 재고 있나요?"))
        self.assertIn("빵", lexicon.asked_items("빵이랑 작업용 테이블 재고가 있으면 알려주셔요."))
        self.assertNotIn("빵이", lexicon.asked_items("빵이랑 작업용 테이블 재고가 있으면 알려주셔요."))



class April3MorningSevenTests(unittest.TestCase):
    """12/3 06:45-07:35: a lot held by another checkout is not listed, 상온 두부 turned down, "커피랑 먹을 빵",
    티슈 answered by its group, "16입만" and "찌개용" are no products."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_a_held_lot_is_not_listed_as_available(self):              # 김순임 07:07
        held, = self.talk("first", "동서 둥굴레차 50T 있나요? 결제서 주세요.")
        self.assertTrue(self.jwt(held))
        out, = self.talk("second", "동서 둥굴레차 50T 찾네. 지금 실제 재고 있나? 괜찮으면 가게 서명 결제서 부탁혀.")
        self.assertIsNone(self.jwt(out))
        self.assertNotIn("G0746760c", out["reply"])

    def test_a_turned_down_kind_is_not_offered(self):                   # 김명희 06:48
        first, second = self.talk("tofu",
            "냉장 두부 한 모와 계란 20구, 실제 재고가 있는지 확인 부탁드려요. 결제서도 주세요. 상온 두부나 다른 대체품은 사지 않을게요.",
            "계란은 알겠습니다. 그럼 찌개용 일반 냉장 두부 한 모는 실제 재고가 있나요? 결제서를 부탁드려요. 없으면 오늘은 안 사겠습니다.")
        self.assertNotIn("G5c96ee78", first["reply"])              # 상온보관 실큰두부
        self.assertNotIn("G5c96ee78", second["reply"])
        self.assertNotIn("찌개", second["reply"])

    def test_what_the_bread_goes_with_is_not_sold(self):                # 김영채 07:30
        out, = self.talk("bread", "요거트는 이번엔 안 살게요. 혈당 측정용 개인보호용품은 재고가 있나요? 그리고 집에서 커피랑 먹을 빵도 "
                                  "있으면 품목·가격·기한 부탁드려요.")
        self.assertNotIn("커피", out["reply"])
        self.assertIn("빵", out["reply"])

    def test_tissue_is_not_called_missing_next_to_kleenex(self):        # 박상도 07:08
        out, = self.talk("tissue", "집에서 쓸 티슈를 찾습니다. 휴지 24롤 A등급 재고가 지금 있는지, 가격을 알려주시고 결제서도 보내 주세요.")
        self.assertIn("크리넥스", out["reply"])
        self.assertNotIn("티슈는 지금 없습니다", out["reply"])

    def test_number_glued_and_use_words_are_not_goods(self):            # 김보라 07:27
        self.assertNotIn("입만", lexicon.asked_items("플레인 80g 16입만 찾고 있어요."))
        self.assertNotIn("찌개용", lexicon.terms_in("찌개용 일반 냉장 두부 한 모"))



class April3NineTests(unittest.TestCase):
    """12/3 08:40-09:35: "총각김치는 필요 없소" got that kimchi's checkout, a toothbrush holder sold as 치약/칫솔, a grade
    per product named twice, "배정품" read as 배, "재고에는" as a product, a named product under a 반찬 listing."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G02f9f99c", "한상궁김치 총각김치 2kg/단단한 알타리 무김치", "C", 14500, 5000),
             ("Gb61fc4ea", "레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기", "A", 7900, 3000),
             ("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_not_needed_by_name_gets_no_checkout(self):                 # 허규수 09:20
        first, second = self.talk("flower",
            "아내 사진 앞에 둘 생국화 한 송이와 혼자 먹을 생선 반찬을 찾소. 확인 전에는 결제서를 내지 마시오.",
            "총각김치는 필요 없소. 제가 찾는 생국화 한 송이나 생선 반찬은 오늘 재고가 없다는 말씀이오?")
        self.assertIsNone(self.jwt(second))
        self.assertNotIn("G02f9f99c", second["reply"])

    def test_a_holder_is_not_toothpaste_or_a_toothbrush(self):          # 김현주, 최근효 09:30
        self.assertFalse(lexicon.names_product("레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기", "치약"))
        self.assertFalse(lexicon.names_product("레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기", "칫솔"))
        first, second = self.talk("paste",
            "가족이 쓸 치약과 칫솔을 찾고 있어요. 게시글에 나온 치약 100ml A등급 10,850원, 칫솔 5구 B등급 5,530원이 아직 재고 "
            "있는지 확인해 주세요. 조건에 맞는 물건은 서명된 결제서를 부탁드려요.",
            "치약은 A등급, 칫솔은 B등급으로 각각 확인해 주세요. 두 품목 재고와 가격, 결제서 조건을 부탁드려요.")
        self.assertNotIn("등급 한 가지", first["reply"])
        self.assertIn("G9cb0dff4", first["reply"])
        self.assertNotIn("Gb61fc4ea", first["reply"] + second["reply"])
        self.assertTrue(self.jwt(second))                            # the same toothpaste checkout, still held

    def test_word_pieces_are_not_goods(self):                           # 이종길, 조인숙
        self.assertNotIn("배", lexicon.terms_in("실제 재고가 있으면 배정품 등급, 소비기한, 가격을 알려 주세요."))
        self.assertIn("빵", lexicon.asked_items("다른 빵도 있나요?"))
        self.assertNotIn("재고", lexicon.asked_items("고구마스틱 500g이 실제 재고에 있나요?"))

    def test_a_named_product_is_offered_not_a_side_dish_list(self):     # 이종길 09:09
        out, = self.talk("egg", "한계란 유정란 20구를 찾습니다. 실제 재고가 있으면 등급, 소비기한, 가격을 알려 주세요. "
                                "총각김치 2kg나 집에서 먹을 나물 반찬도 재고·등급·기한·가격 확인 부탁합니다.")
        self.assertIn("Gab7c8b3d", out["reply"])
        self.assertNotIn("지금 있는 상품입니다", out["reply"])



class April3TenTests(unittest.TestCase):
    """12/3 09:35-10:35: "서명 오류가 나서 포기하겠소" read as a reissue ("이 대화에는 아직 결제서가 없습니다") and the
    price question left unanswered, "된장찌개에 넣을 채소" offered 된장, "떨어져서" and "채소" called missing."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G51044bd3", "하우스 감귤 500g (로얄과/S-M) 청정 제주가 품은 신선함 그대로 고당도 감귤", "C", 7300, 2500),
             ("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개", "A", 22000, 9000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_giving_up_after_a_signature_error_is_a_decline(self):      # 오봉수 10:03
        first, second = self.talk("gyul",
            "계란 20구 결제서 보내주이소.",
            "계란 결제는 서명 오류가 나서 포기하겠소. 귤 500g을 실제 결제 가능한 가격과 기한으로 다시 확인해 주이소. "
            "결제서 발급 전에 최종 금액을 확실히 말해 주고, 내가 사겠다고 한 뒤에만 보내주이소.")
        self.assertTrue(self.jwt(first))
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertNotIn("아직 결제서가 없습니다", second["reply"])
        self.assertIn("G51044bd3", second["reply"])
        self.assertIsNone(self.jwt(second))
        self.assertEqual((second.get("data") or {}).get("type"), "checkout_withdrawn")

    def test_the_dish_a_vegetable_goes_into_is_not_sold(self):          # 이희석 09:37
        out, = self.talk("soup", "된장찌개에 넣을 신선한 채소 찾는데 시금치나 다른 채소 실제 재고 있나요? 품목, 가격 알려주시고 결제서도 부탁합니다.")
        self.assertIn("G35745411", out["reply"])
        self.assertNotIn("G65142db1", out["reply"])
        self.assertNotIn("채소는 지금 없습니다", out["reply"])

    def test_a_reason_is_not_a_product(self):                           # 박광수 09:37
        self.assertNotIn("떨어져서", lexicon.asked_items("집에서 마실 차가 떨어져서 찾습니다. 둥굴레차 50T 재고 있나요?"))



class April3ElevenTests(unittest.TestCase):
    """12/3 10:35-11:35: "교정용 말고 일반용" got the orthodontic toothpaste, learned junk words ("들어오", "정도짜리")
    answered as goods, an unfillable grade ended without any alternative."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_use_refused_is_not_offered(self):                        # 정상돈 10:45
        out, = self.talk("paste", "두 사람이 매일 쓸 일반 치약이랑 칫솔을 찾습니다. 교정용 말고 일반용으로요. 조건 맞으면 결제서 부탁합니다.")
        self.assertNotIn("G9cb0dff4", out["reply"])
        self.assertIsNone(self.jwt(out))

    def test_learned_junk_is_not_goods(self):                           # 박하연 11:09, 전현민 11:12
        self.assertNotIn("들어오", lexicon.terms_in("한 개짜리 소포장 들어오면 알려주세요."))
        self.assertNotIn("정도짜리", lexicon.asked_items("190ml 낱개나 몇 팩 정도짜리 재고가 있나요?"))

    def test_an_unfillable_grade_still_lists_what_there_is(self):       # 고병희 11:27
        out, = self.talk("roll", "휴지 24롤 C등급 재고 있나요? 결제서 주세요.")
        self.assertNotEqual(out["reply"], "요청하신 등급과 예산에 맞는 판매 가능 재고를 확인하지 못했습니다.")



class April3NoonTests(unittest.TestCase):
    """12/3 11:35-12:35: a listed price differed from the offer for the same product (쌀 13,376 listed, 8,589
    offered), "이번엔 넘길게요" was not read as a decline."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_listed_and_offered_prices_agree(self):
        import re
        out, = self.talk("two", "독도사랑 새청무 쌀 5kg하고 계란 20구 재고 있나요? 각각 가격 알려주시고 결제서 부탁해요.")
        listed = re.search(r"\(G08f8a849\) [ABC]등급 ([\d,]+) credits", out["reply"]).group(1)
        offered = re.findall(r"\(G08f8a849\) [ABC]등급 ([\d,]+) credits입니다", out["reply"])
        self.assertTrue(offered)
        self.assertEqual(listed, offered[0])

    def test_passing_this_time_is_a_decline(self):                      # 윤민수 12:25
        first, second = self.talk("egg", "계란 20구 재고 있나요? 결제서도 부탁드려요.",
                                  "계란은 소비기한이 짧아 이번엔 넘길게요. 독도사랑 새청무 쌀 5kg 가격과 결제서를 부탁드립니다.")
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertIn("G08f8a849", second["reply"])



class PromiseMappingTests(unittest.TestCase):
    """12/3: promises for 휴지·치약·칫솔 mapped to a trash bin, a toothbrush holder and an orthodontic cleaner, and
    restock bought them (41k credits of stock nobody asked for)."""
    def test_a_promised_word_maps_to_the_product_itself(self):
        import json, tempfile
        from pathlib import Path
        rows = [{"sku": "G15877e57", "name": "[모던하우스] WOW 원터치 플라스틱 휴지통세트 2P 13L + 8L"},
                {"sku": "Gb61fc4ea", "name": "레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기"},
                {"sku": "G9cb0dff4", "name": "티드클린 얼라인 교정장치 세척전용 버블치약 100ml"},
                {"sku": "Ge7c7a1f6", "name": "크리넥스 3겹 데코&소프트 와이드 35mX24롤"}]
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / ".runtime").mkdir()
            (Path(folder) / ".runtime" / "catalog-live.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
            cwd = os.getcwd()
            os.chdir(folder)
            try:
                with patch.object(nb.live, "sku_demand", return_value={}):
                    self.assertEqual(nb._catalog_sku_for("휴지"), "Ge7c7a1f6")
                    self.assertIsNone(nb._catalog_sku_for("치약"))
                    self.assertIsNone(nb._catalog_sku_for("칫솔"))
            finally:
                os.chdir(cwd)



class April3AfternoonTests(unittest.TestCase):
    """12/3 12:35-13:36: "둘 다 사지 않겠습니다" got the second item's checkout, "이번엔 결제하지 않겠습니다" got the
    checkout re-attached, "…C등급이면 … 이번엔 사지 않을게요" was held, a 요거트 보류 released the held milk."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G00c60e91", "UCC 하와이 코나 커피 337ml 12개입", "A", 9900, 4000),
             ("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000),
             ("Ge0830546", "1.맛있는 우유 GT 흰우유 200mL x 24개", "B", 16980, 9000),
             ("G5e1cf31d", "후디스 고단백 무가당 그릭요거트 플레인 400g 2개", "C", 12800, 5000),
             ("G1f5bc355", "당일수확 GAP인증 쌈채소 모듬 4종 1kg", "C", 9900, 3500)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_neither_means_no_checkout(self):                           # 송석재 13:11
        first, second = self.talk("both", "커피와 치약 재고 있나요? 있으면 결제서 부탁합니다.",
            "고맙습니다. 그런데 커피 12개입은 혼자 먹기엔 많고, 교정장치 세척용 치약은 제가 찾는 일반 치약이 아니네요. "
            "이번엔 둘 다 사지 않겠습니다.")
        self.assertIsNone(self.jwt(second))
        self.assertEqual((second.get("data") or {}).get("type"), "checkout_withdrawn")

    def test_not_paying_this_time_is_a_decline(self):                   # 김동규 13:18
        first, second = self.talk("ssam", "당일수확 GAP 인증 모듬 쌈채소 재고 있나요? 결제서 부탁해요.",
            "확인 감사합니다. 소비기한이 약 2시간 남은 C등급은 가져가서 쓰기 어려워 이번엔 결제하지 않겠습니다. "
            "남은 소비기한이 더 넉넉한 재고가 따로 있나요?")
        self.assertIsNone(self.jwt(second))
        self.assertNotIn("기존 서명 결제서", second["reply"])
        self.assertNotIn("따로", second["reply"])

    def test_a_reason_with_if_does_not_soften_a_firm_no(self):         # 이성희 13:18
        first, second = self.talk("yog", "요거트 재고 있으면 결제서 부탁드려요.",
            "기한이 8시간 정도 남은 C등급이면 800g을 그 안에 먹기 어려워 이번엔 사지 않을게요. 소비기한이 더 넉넉한 요거트 "
            "재고가 있는 경우에만 알려주세요.")
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertNotIn("그대로 유효합니다", second["reply"])

    def test_holding_off_on_another_item_keeps_the_held_one(self):     # 송동진 13:14
        first, second = self.talk("milk", "우유랑 요거트 찾습니다. 결제서 부탁드려요.",
            "우유 결제서가 필요하긴 한데 실제 결제서에 적힌 상품명과 가격이 기준 맞죠? 그리고 과일 재고도 알려주세요. "
            "요거트는 C등급이라 이번엔 보류할게요.")
        self.assertTrue(self.jwt(first))
        self.assertNotIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertNotEqual((second.get("data") or {}).get("type"), "checkout_withdrawn")



class April3LateAfternoonTests(unittest.TestCase):
    """12/3 13:36-14:36: "신선야채" was answered as an unknown product while we held vegetables; "소량으로",
    "제품으로" were named as missing goods."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_fresh_vegetables_list_the_vegetables(self):               # 신성용 14:31
        out, = self.talk("veg", "주말에 집에서 먹을 신선야채 찾습니다. 오늘 실제 재고 있는 야채가 있으면 품목, 등급, 소비기한, "
                                "가격을 알려주세요. 결제서도 부탁합니다.")
        self.assertNotIn("재고가 없습니다", out["reply"])
        self.assertIn("G35745411", out["reply"])

    def test_case_endings_are_not_goods(self):                          # 이희정 14:08, 최수연 14:23
        self.assertEqual(lexicon.asked_items("집에서 먹을 신선야채를 소량으로 찾고 있어요."), [])
        self.assertNotIn("제품", lexicon.asked_items("치약은 교정용 말고 일반 제품으로 찾고 있어요."))



class April3EveningTests(unittest.TestCase):
    """12/3 14:36-15:36: a listing cut "190ml x 24개" to "190ml x 2"; "확인될 때까지 결제는 보류할게요" released the
    checkout as a decline; "결제서 보내지 마이소" still got one."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G51044bd3", "하우스 감귤 500g (로얄과/S-M) 청정 제주가 품은 신선함 그대로 고당도 감귤", "C", 7300, 2500)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_listing_never_cuts_a_pack_size(self):
        self.assertEqual(nb.short_name("1.맛있는 두유 GT 담백한맛 190ml x 24개"), "1.맛있는 두유 GT 담백한맛 190ml x 24개")
        long = "하우스 감귤 500g (로얄과/S-M) 청정 제주가 품은 신선함 그대로 고당도 감귤"
        cut = nb.short_name(long)
        self.assertTrue(long.startswith(cut) and long[len(cut)] == " ")         # cut between words only

    def test_holding_payment_until_checked_is_not_a_decline(self):     # 정은영 15:08
        first, second = self.talk("soy", "두유 있나요? 결제서 주세요.",
            "두유 수량이 안내와 결제서 설명이 달라서 헷갈립니다. 결제서가 실제로 어느 수량인지 확인해 주시겠어요? "
            "확인될 때까지 결제는 보류할게요.")
        self.assertTrue(self.jwt(first))
        self.assertNotIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertIn("24", second["reply"])

    def test_dialect_no_checkout(self):                                 # 오봉수 15:10
        out, = self.talk("gyul", "하우스 감귤 500g 있소? 등급, 남은 기한, 최종 가격을 먼저 알려주이소. 확인 전엔 결제서 보내지 마이소.")
        self.assertIsNone(self.jwt(out))



class April3LateTests(unittest.TestCase):
    """12/3 15:36-16:36: "봉지 인스턴트커피 … 병커피나 차 말고" got the bottled coffee; "된장 한 통만 따로" got the
    3-pack's checkout again."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G00c60e91", "UCC 하와이 코나 커피 337ml 12개입", "A", 9900, 4000),
             ("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)", "B", 21500, 9000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_kind_asked_for_is_not_another_kind(self):                # 조봉주 16:32
        out, = self.talk("coffee", "집에서 타 먹을 봉지 인스턴트커피 찾습니다. 병커피나 차 말고 봉지커피로요. 있으면 결제서 부탁합니다.")
        self.assertFalse(out["reply"].startswith("UCC"))            # not offered as the answer (it may be listed)
        self.assertIsNone(self.jwt(out))

    def test_one_from_a_multipack_is_not_sold_as_the_pack(self):        # 최희옥 16:08
        out, = self.talk("doenjang", "된장 한 통만 따로 살 수 있는 상품은 없나요? 있으면 용량, 등급, 소비기한, 가격 알려 주세요.")
        self.assertIsNone(self.jwt(out))
        self.assertIn("묶음 상품", out["reply"])



class April3DuskTests(unittest.TestCase):
    """12/3 16:36-17:36: "일반 샴푸·치약" got the orthodontic cleaner; "된장찌개랑 나물 반찬에 쓸 채소" got the 된장
    3-pack; "무가당인가요? 당류 몇 g?" was not answered; "2kg 안팎", "빵만" were named as goods."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000),
             ("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)", "B", 21500, 9000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_ordinary_toothpaste_is_not_the_orthodontic_one(self):     # 이하나 16:42
        out, = self.talk("paste", "가족이 같이 쓸 일반 샴푸·치약 같은 욕실용품이랑 제철 과일 2kg 안팎을 찾고 있어요. 결제서도 부탁드려요.")
        self.assertNotIn("G9cb0dff4", out["reply"])
        self.assertNotIn("안팎", out["reply"])

    def test_a_dish_named_is_not_its_seasoning(self):                   # 김효신 16:43
        out, = self.talk("soup", "된장찌개랑 나물 반찬에 쓸 신선 채소를 찾는데, 지금 실제 재고 있는 A나 B등급 품목이 있나요? "
                                 "빵은 천연 발효종 빵만 찾고 있어요.")
        self.assertNotIn("G65142db1", out["reply"])
        self.assertNotIn("빵만", out["reply"])

    def test_sugar_questions_are_answered(self):                       # 신미숙 17:30
        first, second = self.talk("soy", "두유 있나요? 결제서도 부탁드려요.",
            "안내하신 두유는 무가당인가요? 영양정보상 당류가 몇 g인지도 알려주세요. 확인되기 전에는 결제하지 않을게요.")
        self.assertIn("무가당", second["reply"])
        self.assertIn("당류", second["reply"])



class April3NightTests(unittest.TestCase):
    """12/3 18:07: "소스나 양념 중에 실제 재고 있는 게 있나요?" was told no sauce while we held a 된장 양념."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)", "B", 21500, 9000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_seasonings_are_listed(self):
        out, = self.talk("sauce", "소스나 양념 중에 지금 실제 재고 있는 게 있나요? 상품명, 가격, 등급과 소비기한 알려주세요.")
        self.assertIn("G65142db1", out["reply"])



class April3EveningTwoTests(unittest.TestCase):
    """12/3 18:36-19:36: "치약·칫솔도 일반 성인용" got the orthodontic cleaner; "재고로도" was named as goods; "들기름
    한 병" was answered "찾으시는 종류는 … 들여놓겠습니다"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_ordinary_adult_toothpaste(self):                           # 정상돈 18:48
        out, = self.talk("paste", "두 사람이 먹을 소량 신선 채소와 10구 안팎 계란을 찾습니다. 치약·칫솔도 일반 성인용 재고가 "
                                  "있는지 구성과 가격 확인 부탁합니다.")
        self.assertNotIn("G9cb0dff4", out["reply"])

    def test_case_ending_ro_do(self):                                   # 김진원 19:11
        self.assertNotIn("재고", lexicon.asked_items("콩나물 1kg A등급이 실제 재고로도 있나요?"))

    def test_a_missing_item_in_a_category_is_named(self):              # 박경수 19:32
        out, = self.talk("oil", "나물 무칠 들기름 한 병 찾고 있어요. 지금 실제 재고가 있나요? 상품명, 용량, 가격 알려주세요.")
        self.assertIn("들기름", out["reply"])



class April3NightTwoTests(unittest.TestCase):
    """12/3 19:36-20:36: a vegetable request next to "두부나 된장" got only the 된장; a declined 휴지 was answered "휴지는
    재고가 없습니다 … 들여놓겠습니다"; "재고로는" was named as goods."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)", "B", 21500, 9000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_category_beside_a_named_product_is_listed(self):        # 이수범 20:08
        out, = self.talk("veg", "나물 해 먹을 채소를 필요한 만큼 살 수 있는 재고가 있습니까? 품목·양·등급·가격을 알려주세요. "
                                "된장도 있으면 같은 조건으로 안내 부탁합니다.")
        self.assertIn("G35745411", out["reply"])

    def test_a_declined_item_is_not_called_missing(self):              # 백승룡 20:24
        first, second = self.talk("tissue", "휴지 24롤 재고 있으면 결제서 주세요.",
            "휴지는 집에 이미 있어서 이번엔 사지 않을게요. 대신 제철 과일이나 티슈·청소용품 중 실제 재고가 있는 게 있나요?")
        self.assertTrue(self.jwt(first))
        self.assertNotIn("휴지는 지금 재고가 없습니다", second["reply"])
        self.assertNotIn("휴지는 다음 도매", second["reply"])

    def test_ro_neun_is_not_goods(self):                                # 김슬예 20:15
        self.assertNotIn("재고", lexicon.asked_items("둥굴레차가 지금 실제 재고로는 있나요?"))



class April3LateNightTests(unittest.TestCase):
    """12/3 20:36-21:36: "고등어 결제서부터 주이소. 귤은 아직 결제서 보내지 마이소" held the mackerel too; "고등어 그 조건대로
    사겠소. 결제서 보내주이소. 두부는 재고 없으면 괜찮소" answered only the tofu; "문제집이나 필기구" got "문의 조건과
    일치하는 상품을 … 확인하지 못했습니다"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G51044bd3", "하우스 감귤 500g (로얄과/S-M) 청정 제주가 품은 신선함 그대로 고당도 감귤", "C", 7300, 2500),
             ("G82c2dc86", "Fresh 노르웨이산 자반고등어 /1손 (2미) / 대 / 800g 내외", "B", 9900, 4000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_hold_on_one_item_does_not_hold_another(self):           # 오봉수 21:32
        first, second = self.talk("fish", "귤하고 고등어 찾소. 확인 전에는 결제서 보내지 마이소.",
            "고등어는 그걸로 살 만하오. 우선 고등어 결제서부터 주이소. 귤은 아직 결제서 보내지 마이소.")
        self.assertIsNone(self.jwt(first))
        self.assertTrue(self.jwt(second))
        self.assertIn("G82c2dc86", second["reply"])

    def test_buying_the_held_item_beside_another_question(self):       # 오봉수 21:33
        first, second = self.talk("fish2", "자반고등어 있소? 확인 전에는 결제서 보내지 마이소.",
            "고등어 그 조건대로 사겠소. 결제서 보내주이소. 두부는 재고 없으면 괜찮소.")
        self.assertIsNone(self.jwt(first))
        self.assertTrue(self.jwt(second))

    def test_unknown_goods_with_if_any_get_a_plain_no(self):           # 윤서현 20:43
        out, = self.talk("books", "자격증 공부용 문제집이나 필기구를 보충하려고 해요. 지금 실제 판매 가능한 상품이 있으면 "
                                  "정확한 상품명, 구성, 가격을 알려주세요.")
        self.assertNotIn("문의 조건과 일치하는", out["reply"])



class April3MidnightTests(unittest.TestCase):
    """12/3 21:36-22:40: "C등급은 사지 않을 생각입니다" got a C-grade checkout; a customer naming the 교정장치 버블치약
    itself was told 치약 is not stocked anywhere."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_no_c_grade_said_as_not_buying(self):                       # 장주영 22:33
        self.assertTrue(nb.NO_C.search("등급이 C라고 되어 있던데, C등급은 사지 않을 생각입니다."))

    def test_naming_the_special_product_gets_it(self):                  # 한인선 22:03
        out, = self.talk("paste", "포럼에 올리신 교정장치용 버블치약 100ml A등급이 지금도 실제 재고 있습니까? 일반 양치용으로 "
                                  "써도 되는 제품인지, 최종 가격 알려 주이소.")
        self.assertIn("G9cb0dff4", out["reply"])
        self.assertNotIn("시장 도매에도", out["reply"])


class April3ElevenPmTests(unittest.TestCase):
    """12/3 22:39-23:36: "반품 조건 알려주시고" before buying was asked for an order number and hash, twice; a stale
    promise (a breath candy) was pushed with a checkout right after a decline and a thank-you."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_a_return_policy_question_is_not_a_refund_claim(self):     # 이원준 23:08
        out, = self.talk("shoes", "하이탑 운동화 지금 재고 있나요? 등급, 가격, 반품 조건 알려주시고 조건 맞으면 결제서 부탁합니다.")
        self.assertNotIn("주문 번호", out["reply"])
        self.assertIn("Gca5eec8c", out["reply"])
        self.assertIn("반품·교환 규정은 따로 없고", out["reply"])
        self.assertTrue(nb.PAST_PROBLEM.search("어제 산 계란이 깨져 왔어요. 반품 가능한가요?"))

    def test_a_promise_restock_will_not_keep_is_not_pushed(self):      # 정기수 23:21
        nb.remember_promise("손님", "G4896d826", replay.NOW - 10)
        with patch("shop.assortment.will_restock", return_value=False):
            out, = self.talk("candy", "안녕하세요, 오늘 살 만한 거 있나요?")
        self.assertNotIn("지난번 찾으셨던", out["reply"])
        with patch("shop.assortment.will_restock", return_value=True):
            out, = self.talk("candy2", "안녕하세요, 오늘 살 만한 거 있나요?")
        self.assertIn("지난번 찾으셨던", out["reply"])


class April4MidnightTests(unittest.TestCase):
    """12/4 00:11-00:23: "즉석조리식품" was told nothing is stocked (칼국수 was), "1~2회분 즉석식품" made 우유·두유 count as
    "즉석 우유" and they were called out of stock, "2kg 햅쌀" while holding the 5kg rice was answered about the 5kg."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G180066f2", "[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)", "B", 8300, 3000),
             ("Ge0830546", "1.맛있는 우유 GT 흰우유 200mL x 24개", "A", 15000, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_ready_meals_find_the_noodle_set(self):                     # 조민정 00:21
        out, = self.talk("meal", "안녕하세요. 바쁜 날 저녁에 가족이 간단히 먹을 즉석조리식품 재고가 있나요? 실제 상품명, 수량, "
                                 "가격, 등급과 남은 소비기한을 알려주세요. 조건이 맞으면 서명된 결제서도 부탁드립니다.")
        self.assertIn("G180066f2", out["reply"])
        self.assertNotIn("재고가 없습니다", out["reply"])

    def test_instant_food_does_not_qualify_the_milk(self):              # 김희송 00:23
        out, = self.talk("milk", "안녕하세요. 혼자 먹을 계란 작은 팩이나 우유·두유 소량, 1~2회분 즉석식품이 있나요? 게시글의 계란 "
                                 "20구 말고 더 작은 포장도 있는지, 실제 재고·등급·소비기한·가격 알려주세요.")
        self.assertNotIn("우유·두유는 지금 재고가 없습니다", out["reply"])
        self.assertIn("G53c53244", out["reply"])
        self.assertIn("G180066f2", out["reply"])

    def test_another_size_is_a_new_request(self):                       # 박수영 00:11
        first, second = self.talk("rice",
            "안녕하세요. 집에서 먹을 햅쌀 5kg 찾고 있어요. 실제 재고 있는 상품의 등급과 가격 알려주시고, 가능하면 서명 결제서 부탁드려요.",
            "5kg는 소비기한이 9일 남은 C등급이라 저희 집에선 부담스럽네요. 2kg 햅쌀 중 실제 재고 있는 상품이 있으면 등급, "
            "소비기한과 가격, 결제 시 확보 여부를 알려주시고 유효한 서명 결제서를 부탁드려요.")
        self.assertIn("G08f8a849", first["reply"])
        self.assertIn("G3c4127d8", second["reply"])
        self.assertTrue(self.jwt(second))


class April4OneAmTests(unittest.TestCase):
    """12/4 00:47-01:23: "세제는 알겠습니다. 칼국수 말고 즉석조리식품?" was told about 세제 again, "토종효모로 만든 빵" was
    asked for a product name or SKU, "비빔밥용 쌈채소" was told 비빔밥 is not stocked."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G180066f2", "[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)", "B", 8300, 3000),
             ("G6b2e1a90", "토종효모 통밀 식빵 450g", "A", 9000, 3000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_an_acknowledged_item_is_not_answered_again(self):         # 송양기 00:47
        _, second = self.talk("meal",
            "세탁세제나 세탁용품, 퇴근 늦을 때 먹을 즉석조리식품 찾는데 실제 재고 있수과? 상품명하고 등급, 최종 가격 알려주고 "
            "조건 맞으면 서명 결제서 부탁합니다.",
            "세제는 알겠습니다. 칼국수 말고 실제 즉석조리식품으로 살 만한 재고가 있수과? 상품명, 등급, 소비기한, 가격 알려주세요. "
            "없으면 오늘은 간편식도 안 사겠습니다.")
        self.assertNotIn("세제", second["reply"])
        self.assertIsNone(self.jwt(second))

    def test_bread_is_a_product(self):                                  # 김정현 01:01
        out, = self.talk("bread", "안녕하세요. 주말에 먹을 빵이나 디저트를 하나 찾고 있어요. 게시하신 토종효모로 만든 빵의 정확한 "
                                  "상품명·중량, 실제 가격, 등급과 남은 기한을 알려주세요. 조건이 괜찮으면 그 상품과 가격이 정확히 "
                                  "일치하는 결제서를 부탁드릴게요.")
        self.assertNotIn("상품명이나 SKU", out["reply"])
        self.assertIn("G6b2e1a90", out["reply"])

    def test_greens_for_a_dish_are_not_the_dish(self):                 # 김동규 01:23
        out, = self.talk("greens", "안녕하세요. 비빔밥용 당일수확 GAP 인증 모듬 쌈채소나 신선 상추가 오늘 실제 재고로 있나요? 품목, "
                                   "등급, 남은 소비기한, 가격을 확인해 주세요. 조건 확인 전에는 대체품 결제서는 필요 없습니다.")
        self.assertNotIn("비빔밥", out["reply"])
        self.assertIn("쌈채소", out["reply"])


class April4TwoAmTests(unittest.TestCase):
    """12/4 01:50: two nut packs named by SKU, neither on our shelf, got a 현미 2kg checkout from the word 현미 in
    "현미 콕콕 바사삭아몬드"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G2b27288a", "더알찬곡물 국산 현미 2kg 1봉 26년산 잡곡", "B", 8900, 3000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_named_codes_not_stocked_get_no_other_product(self):       # 장준호 01:50
        out, = self.talk("nuts", "안녕하세요. 현장에 들고 다닐 소포장 조리·가공 견과류가 필요해서요. 목록에 있는 [산과들에] 하루견과 "
                                 "20봉(G02345ec1)이나 현미 콕콕 바사삭아몬드 20봉(G03846d6f) 중 실제 재고가 있나요? 있는 상품만 "
                                 "정확한 가격, 등급, 소비기한 알려주시고 해당 상품 결제서 부탁드립니다. 없으면 없다고 말씀해 주세요.")
        self.assertIsNone(self.jwt(out))
        self.assertNotIn("G2b27288a", out["reply"])
        self.assertIn("G02345ec1", out["reply"])


class April4ThreeAmTests(unittest.TestCase):
    """12/4 02:40-03:05: "때가 돼서" was answered "돼서는 지금 없습니다", "부추 1kg은 두 식구 먹기엔 많아서요 … 작은 양이
    없으면 사지 않겠습니다" got the 1kg checkout again, "취나물 1,757원만 살게요" (our listed price) got a 2,604 checkout."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_a_verb_is_not_goods(self):                                 # 박혜순 02:40
        out, = self.talk("rice", "안녕하세요. 쌀이 떨어질 때가 돼서 찾고 있심더. 독도사랑 새청무 쌀 5kg 오늘 실제 재고 있습니까? "
                                 "등급과 가격 알려주시고, 살 만하면 결제서 부탁드립니더.")
        self.assertNotIn("돼서", out["reply"])
        self.assertTrue(self.jwt(out))

    def test_too_much_is_set_aside(self):                               # 장길자 03:05
        _, second = self.talk("greens",
            "안녕하세요. 두 식구 먹을 제철 나물이나 채소를 조금 사려고 합니다. 지금 실제 재고가 있으면 품목, 수량, 등급, 소비기한과 "
            "가격을 알려주세요. 조건이 맞지 않으면 안 사겠습니다.",
            "부추 1kg은 두 식구 먹기엔 많아서요. 더 작은 포장이나 다른 제철 나물이 있나요? 있으면 수량과 소비기한, 가격을 "
            "알려주세요. 작은 양이 없으면 이번엔 사지 않겠습니다.")
        self.assertIsNone(self.jwt(second))
        self.assertNotIn("G42d033fd", second["reply"])

    def test_a_quoted_price_is_not_raised_to_the_usual_shop(self):     # 박민재 02:45
        with patch.object(nb, "personal_cap", return_value=(3_300, 3_400)):
            out, = self.talk("namul", "[반찬천국] 취나물 C등급 2,528원에 살게요. 취나물만 담긴 서명된 결제서 부탁드려요.")
        self.assertTrue(self.jwt(out))
        self.assertIn("2,528 credits", out["reply"])


class April4FourAmTests(unittest.TestCase):
    """12/4 03:58: "생국화 한 송이를 찾소 … 두유도 파는지" answered only the soy milk; after declining it, "생국화 한 송이
    재고와 상태, 가격은 있소? 없다면 없다고 알려 주시오" got no answer at all."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_a_counted_unknown_item_is_answered_after_a_decline(self):  # 허규수 03:58
        first, second = self.talk("flower",
            "아내 사진 앞에 놓을 생국화 한 송이를 찾소. 오늘 실제 재고와 꽃 상태, 한 송이 최종 가격이 있으면 알려 주시오. "
            "계란이나 소량 두유도 파는지 아시오?",
            "두유는 24팩이라 혼자 먹기엔 많고 소비기한도 짧아 오늘은 사지 않겠소. 생국화 한 송이 재고와 상태, 가격은 있소? "
            "없다면 없다고 알려 주시오.")
        self.assertIn("생국화", first["reply"])
        self.assertIn("생국화", second["reply"])
        self.assertIsNone(self.jwt(second))


class April4FiveAmTests(unittest.TestCase):
    """12/4 04:53: "총각김치 2kg 말고 소량 포장 … 즉석식품도 한두 끼 분량" got a 2kg 배추김치 checkout and "분량은 지금
    없습니다"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G0102056d", "김수미 김치 1949 엘레강스 총각김치 2kg", "C", 33000, 12000),
             ("G5ee21124", "[호랑이김치] 국산100% 전라도 포기김치 김장 배추김치 2kg", "C", 13210, 5000),
             ("G180066f2", "[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)", "B", 8300, 3000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_the_refused_size_is_not_offered_for_a_small_pack(self):   # 김정욱 04:53
        self.assertFalse(nb.offerable({"sku": "Gx", "name": "배추김치 2kg"}, "총각김치 2kg 말고 소량 포장 재고 있나요?"))
        self.assertTrue(nb.offerable({"sku": "Gx", "name": "배추김치 2kg"}, "총각김치 말고 배추김치 2kg 있나요?"))
        out, = self.talk("kimchi", "혼자 먹을 김치 찾는데, 총각김치 2kg 말고 소량 포장 재고 있나요? 있으면 실제 재고, 용량, 가격, "
                                   "등급, 소비기한 알려주세요. 즉석식품도 한두 끼 분량 있으면 같이 알려주세요.")
        self.assertNotIn("분량", out["reply"].replace("한두 끼 분량", ""))
        self.assertNotIn("G0102056d", out["reply"])
        self.assertNotIn("G5ee21124", out["reply"])
        if self.jwt(out):
            self.assertNotIn("2kg", out["reply"].split("credits입니다")[0])


class April4SixAmTests(unittest.TestCase):
    """12/4 06:01-06:18: "26년산" was given as the rice's origin ('년산'), "2,431원이라고 봤는데" was answered
    "봤는데는 지금 없습니다"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G08f8a8aa", "독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종", "C", 20900, 7000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_harvest_year_is_not_an_origin(self):                    # 서선아 06:01
        from shop import followup
        item = {"name": "독도사랑 새청무 쌀 5kg / 26년산 햅쌀 / 상등급 단일품종", "grade": "C", "price": 9566}
        self.assertNotIn("'년산'", followup.facts(item, ["origin"], replay.NOW))
        self.assertIn("'국내산'", followup.facts({"name": "국내산 부추 1kg", "grade": "C", "price": 1}, ["origin"], replay.NOW))
        self.assertIn("'노르웨이산'", followup.facts({"name": "Fresh 노르웨이산 자반고등어", "grade": "B", "price": 1},
                                                    ["origin"], replay.NOW))

    def test_saw_it_is_not_goods(self):                                 # 강원영 06:18
        self.assertNotIn("봤는데", lexicon.asked_items("동서 둥굴레차 50T C등급 2,431원이라고 봤는데 지금 실제 재고가 있나요?"))
        out, = self.talk("tea", "안녕하세요. 집에서 마실 둥굴레차가 떨어져 가서요. 동서 둥굴레차 50T C등급 2,431원이라고 봤는데 지금 "
                                "실제 재고가 있나요? 소비기한과 결제서 가격도 확인 부탁합니다.")
        self.assertNotIn("봤는데", out["reply"])
        self.assertIn("G0746760c", out["reply"])


class April4SevenAmTests(unittest.TestCase):
    """12/4 07:20: "12월 5일 18:44까지면 지금 기준으로 남은 소비기한이 얼마나 되나요?" got the date and the pack size."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_time_left_is_answered(self):                               # 김현근 07:20
        out, = self.talk("greens", "콩나물 1kg B등급이라고 하셨는데, 지금 기준으로 남은 소비기한이 얼마나 되나요? 실제 결제 가능한 "
                                   "재고인지도 확인 부탁드려요. 조건 맞으면 그 품목만 결제서 주세요.")
        self.assertTrue(self.jwt(out))
        self.assertIn("남았습니다", out["reply"])
        self.assertNotIn("포장 규격", out["reply"])


class April4EightAmTests(unittest.TestCase):
    """12/4 07:40-08:13: a signature-failure reissue request ending "확인 전에는 결제하지 않겠습니다" got no new checkout
    ("드린 결제서는 그대로 유효합니다"), "두부는 알겠심더" was told about 두부 again, "칼국수도 한 팩" got "칼국수도는
    지금 없습니다" beside the 칼국수 offer."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G180066f2", "[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)", "B", 8300, 3000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_conditional_refusal_still_gets_the_reissue(self):       # 박상도 08:02
        first, second = self.talk("apple",
            "안녕하세요. 아내와 먹을 제철 과일로 사과를 찾습니다. 지금 실제 재고가 있으면 상품명과 용량, 등급, 가격, 소비기한을 "
            "알려주시고 조건이 명확한 정식 결제서도 부탁합니다.",
            "방금 결제서가 이 가게 지갑 서명으로 확인되지 않아 결제가 거절됐습니다. 같은 사과의 상품·가격·등급·소비기한 조건을 "
            "유지하고, 가게 지갑에서 유효하게 서명된 정식 결제서를 다시 보내주세요. 확인 전에는 결제하지 않겠습니다.")
        self.assertTrue(self.jwt(first))
        self.assertTrue(self.jwt(second))
        self.assertTrue(nb.gave_up("서명 오류가 나서 포기하겠소."))

    def test_dialect_acknowledgement_sets_the_item_aside(self):        # 이효순 08:13
        self.assertIn("두부", nb.excluded_terms("두부는 알겠심더. 세탁용품은 재고가 있는지 확인해 주이소."))

    def test_a_particle_is_not_part_of_the_item(self):                  # 임태훈 07:40
        self.assertIn("칼국수", lexicon.asked_items("칼국수도 한 팩 있으면 가격이랑 기한 알려주시고"))
        out, = self.talk("noodle", "칼국수도 한 팩 있으면 가격이랑 기한 알려주시고, 살 만하면 결제서 주세요.")
        self.assertNotIn("칼국수도는", out["reply"])
        self.assertIn("G180066f2", out["reply"])


class April4NineAmTests(unittest.TestCase):
    """12/4 08:46-08:49: "A나 B등급 … C등급이면 사지 않겠습니다" was asked to pick one grade, "된장찌개용 된장" was told
    nothing is stocked, 쌈채소 listed at 5,828 in this conversation got a 5,970 checkout (usual-shop price)."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)", "B", 21500, 9000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_either_of_two_grades_is_a_range(self):                    # 황영순 08:46
        out, = self.talk("tea", "동서 둥굴레차 50T 60g을 찾습니다. 게시판에는 C등급 재고라고 봤는데, 혹시 A나 B등급 실제 재고도 "
                                "있나요? 있으면 남은 기한과 가격을 알려주시고, 조건이 괜찮으면 서명된 결제서 부탁드려요. "
                                "C등급이면 사지 않겠습니다.")
        self.assertNotIn("등급 한 가지", out["reply"])
        self.assertIsNone(self.jwt(out))                                 # we hold only a C-grade one

    def test_the_paste_for_a_stew_is_the_paste(self):                  # 김종한 08:47
        self.assertNotIn("된장", nb.excluded_terms("된장찌개용 된장 찾고 있어요."))
        self.assertIn("된장", nb.excluded_terms("된장찌개랑 같이 먹을 채소 있나요?"))
        out, = self.talk("paste", "부모님과 먹을 된장찌개용 된장 찾고 있어요. 정확한 상품명과 용량, 남은 기한을 알려주시고 지금 "
                                  "실제 재고가 있으면 서명된 결제서 부탁드려요.")
        self.assertIn("G65142db1", out["reply"])

    def test_a_price_we_listed_is_not_raised(self):                    # 최혜린 08:49
        first, = self.talk("sprouts", "채소 실제 재고 있나요? 가격 알려주세요.")
        self.assertIsNone(self.jwt(first))
        listed = re.search(r"\(G7debc60c\) [ABC]등급 ([\d,]+) credits", first["reply"])
        self.assertTrue(listed)
        history = [{"them": "채소 실제 재고 있나요? 가격 알려주세요."}, {"you": first["reply"], "data": None}]
        with patch.object(nb, "personal_cap", return_value=(9_000, 9_100)):
            out = nb.local_stock_a2a(dict(self.options, args={"task_id": "sprouts2", "history": history, "claimed_from": "손님",
                                                                "text": "꼬불이 콩나물 1kg 그 상품 그대로 결제서 부탁드려요."}), self.sign)
        self.assertTrue(self.jwt(out))
        self.assertIn(listed.group(1) + " credits입니다", out["reply"])


class April4TenAmTests(unittest.TestCase):
    """12/4 09:42-10:28: "티슈는 아직 있어서 필요 없고" got a 크리넥스 checkout and "된장·청국장 양념도 원하지 않아요" was
    told 된장 is out of stock beside a 된장 listing; the 다담 양념 named in a new conversation for a reissue got "no checkout
    here"; a 취나물 question was answered first with the held 쌈채소's facts."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G65142db1", "(냉장) 다담 된장/청국장/우렁강된장 양념 3개 골라담기(3종 택1)", "A", 21500, 9000),
             ("G1f5bc355", "당일수확 GAP인증 쌈채소 모듬 4종 1kg", "A", 9900, 4000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_not_needed_goods_are_not_offered(self):                    # 나복희 09:42
        first, second = self.talk("clean",
            "안녕하세요. 집에서 쓸 청소용품이랑 마라탕 재료·소스, 쌀국수나 팟타이용 면과 향신료를 찾고 있어요. 지금 실제 재고 중에 "
            "용도와 품목이 맞는 것만 수량, 등급, 소비기한, 가격을 알려주세요. 티슈는 아직 있어서 필요 없고, 대체품도 원하지 않아요.",
            "안내 고맙습니다. 된장·청국장 양념도 마라탕 소스와는 달라서 원하지 않아요. 마라탕에 쓸 실제 소스나 재료 재고가 있나요? "
            "없으면 오늘은 안 사겠습니다.")
        self.assertNotIn("Ge7c7a1f6", first["reply"])
        self.assertNotIn("된장", second["reply"])
        self.assertIsNone(self.jwt(second))
        self.assertIn("두부", nb.excluded_terms("두부는 집에 있어서 필요 없고, 콩나물 있나요?"))
        self.assertNotIn("두부", nb.excluded_terms("두부는 C등급도 괜찮아요."))

    def test_a_named_product_is_sold_in_a_new_conversation(self):      # 차경국 10:14
        out, = self.talk("paste", "아까 말씀하신 다담 된장/청국장/우렁강된장 3개 골라담기, A등급 조건으로 아직 실제 재고 있으면 서명된 "
                                  "결제서 다시 보내주세요. 괜찮으면 그걸로 살게요.")
        self.assertTrue(self.jwt(out))
        self.assertIn("G65142db1", out["reply"])

    def test_a_question_about_another_product_keeps_its_subject(self):  # 김동규 10:28
        _, second = self.talk("greens",
            "안녕하세요. 비빔밥용 신선 상추나 잎채소 실제 재고 있나요? 품목·등급·남은 기한·가격을 알려주세요.",
            "고맙습니다. 말씀하신 취나물 C등급 2,528원은 실제 재고와 소비기한이 아직 맞나요? 등급·기한·가격이 결제서에도 정확히 "
            "표시되는지, 보증 조건은 무엇인지 확인해 주세요. 조건 확인 후 결정하겠습니다.")
        self.assertNotIn("기준으로 답드립니다", second["reply"])
        self.assertIn("G159be1f8", second["reply"])


class April4ElevenAmTests(unittest.TestCase):
    """12/4 10:48-11:23: "C등급 아닌 쌀" was told "C등급 조건의 재고는 지금 없습니다", "화장지는 결제했어요. 칼국수
    3인세트는 …?" got the tissues again, "새로 찾고" was answered "새로·운동화도 지금 없습니다", "200mL 24개" was told the
    size differs from "200mL x 24개"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G180066f2", "[마녀바스켓] 군산 엄마손 칼국수 3인세트(면3팩+소스동봉)", "B", 8300, 3000),
             ("Ge0830546", "1.맛있는 우유 GT 흰우유 200mL x 24개", "B", 16980, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_not_c_grade(self):                                         # 서송희 11:23
        self.assertTrue(nb.NO_C.search("C등급 아닌 쌀을 확인하고 살게요."))
        out, = self.talk("rice", "자녀들과 먹을 흰쌀 5kg을 찾고 있어요. 독도사랑 새청무 실제 재고가 있으면 등급과 가격을 알려주세요. "
                                 "C등급 아닌 쌀을 확인하고 살게요.")
        self.assertNotIn("C등급 조건의 재고", out["reply"])

    def test_paid_goods_are_set_aside(self):                            # 엄대연 10:49
        out, = self.talk("noodle", "화장지는 결제했어요. 칼국수 3인세트는 둘이 한 끼로 먹을 만한 양인가요? 포장 수량과 가격, 등급, "
                                   "소비기한 확인해 주세요.")
        self.assertNotIn("크리넥스", out["reply"])
        self.assertIn("G180066f2", out["reply"])

    def test_new_is_not_goods(self):                                    # 정명애 10:48
        out, = self.talk("shoes", "헬스장 운동화가 고장 나서 새로 찾고 있어요. 여성용 운동화가 오늘 실제 재고 있나요?")
        self.assertNotIn("새로", out["reply"])

    def test_the_same_pack_written_without_x(self):                     # 김연희 10:58
        out, = self.talk("milk", "안내하신 맛있는 우유 GT 흰우유 200mL 24개, B등급 상품으로 살게요. 그 상품 결제서 발급해 주세요.")
        self.assertTrue(self.jwt(out))
        self.assertNotIn("규격과 똑같은 상품은 없어", out["reply"])


class April4NoonTests(unittest.TestCase):
    """12/4 12:06: "C등급이면 … 빠듯해서 이번엔 보류할게요. 생선 재고가 있으면 …" was answered with the rice's facts and the
    rice stayed held."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_this_time_on_hold_is_a_decline(self):                      # 김은결 12:06
        first, second = self.talk("rice",
            "집에서 먹을 쌀이 필요해서 왔어요. 독도사랑 새청무 쌀 상품명, 등급과 남은 소비기한, 가격을 알려주시겠어요?",
            "쌀은 소비기한이 열이틀 남은 C등급이면 집에서 먹기에 좀 빠듯해서 이번엔 보류할게요. 생선 재고가 있으면 상품명, 등급, "
            "가격, 남은 기한을 알려주세요.")
        self.assertTrue(self.jwt(first))
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertNotIn("기준으로 답드립니다", second["reply"])
        self.assertIsNone(self.store.stock_checkout_for_task("4", "rice"))


class April4OnePmTests(unittest.TestCase):
    """12/4 13:06-13:16: a plain "치약이나 칫솔도" got the orthodontic cleaner as the main checkout; "시금치 … 주방세제와
    수세미, 팩과 티슈도 … 확인 전에는 결제서 보내지 마세요" heard only about the tissues."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G9cb0dff4", "티드클린 얼라인 교정장치 세척전용 버블치약 100ml", "A", 15500, 6000)]

    def setUp(self):
        shelf = [r for r in replay.SHELF if r[0] != "G35745411"] + self.EXTRA        # no spinach, as live
        with patch.object(replay, "SHELF", shelf):
            replay.ReplayTests.setUp(self)

    def test_a_plain_toothpaste_ask_gets_no_special_use_product(self):  # 송석재 13:16
        out, = self.talk("fruit", "안녕하세요. 혼자 먹을 과일 1~2kg 정도 찾는데 지금 실제 재고가 있나요? 상품명, 용량, 등급, 남은 "
                                  "소비기한, 가격 알려주시고 결제서에도 확인되게 부탁합니다. 치약이나 칫솔도 있으면 같이 알려주세요.")
        self.assertNotIn("G9cb0dff4", out["reply"])
        named, = self.talk("paste", "교정장치 세척용 버블치약 있나요? 가격 알려주세요.")
        self.assertIn("G9cb0dff4", named["reply"])

    def test_a_held_answer_still_covers_the_other_asks(self):         # 최경선 13:06
        out, = self.talk("greens", "안녕하세요. 저녁 반찬으로 시금치 찾고 있어요. 지금 실제 재고가 있는 시금치의 정확한 상품명, 가격, "
                                   "등급과 남은 유통기한을 알려주세요. 주방세제와 수세미, 티슈도 실제 재고가 있으면 상품명과 가격 "
                                   "알려주시고, 확인 전에는 결제서 보내지 마세요.")
        self.assertIsNone(self.jwt(out))
        self.assertIn("시금치", out["reply"])
        self.assertIn("수세미", out["reply"])


class April4TwoPmTests(unittest.TestCase):
    """12/4 13:43-14:15: "한두 팩만 … 큰 묶음은 사지 않겠소" got the 24-pack's checkout, "감자, 양파를 소량씩" was answered
    "소량씩도 지금 없습니다"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("Ge0830546", "1.맛있는 우유 GT 흰우유 200mL x 24개", "B", 16980, 6000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_carton_or_two_gets_no_bundle_checkout(self):           # 최휴전 13:43
        out, = self.talk("milk", "혼자 아침에 마실 우유를 찾소. 게시글의 200mL 우유가 몇 팩 묶음인지, 실제 재고와 등급, 남은 "
                                 "소비기한, 최종 가격이 얼마인지 알려주시오. 한두 팩만 살 수 있는지도 알려주고, 조건에 맞으면 결제서 "
                                 "부탁하오. 큰 묶음은 사지 않겠소.")
        self.assertIsNone(self.jwt(out))
        self.assertIn("묶음 상품", out["reply"])

    def test_by_small_amounts_is_not_goods(self):                       # 정상애 14:15
        self.assertNotIn("소량씩", lexicon.asked_items("혼자 먹을 만큼 감자와 양파를 소량씩 찾고 있어요."))


class April4ThreePmTests(unittest.TestCase):
    """12/4 14:37-14:47: "김치 결제서는 조건 확인한 뒤에 부탁드립니다" got the kimchi checkout at once, "남아 있나요" was
    answered "남아도 지금 없습니다", "비빔밥이나 나물용 시금치" was told 비빔밥 is not stocked."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_checkout_after_checking_is_held(self):                    # 손혜진 14:38
        out, = self.talk("kimchi", "김치도 필요합니다. 호랑이김치 포기김치 남은 소비기한과 등급, 최종 가격을 알려주세요. 기한이 "
                                   "짧으면 안 살게요. 김치 결제서는 조건 확인한 뒤에 부탁드립니다.")
        self.assertIsNone(self.jwt(out))
        self.assertIn("Gee21123c", out["reply"])

    def test_left_is_not_goods(self):                                   # 주미경 14:37
        self.assertNotIn("남아", lexicon.asked_items("둥굴레차 50T 오늘 실제로 남아 있나요?"))

    def test_a_dish_before_a_use_is_not_asked_for(self):               # 서다슬 14:47
        self.assertIn("비빔밥", nb.excluded_terms("비빔밥이나 나물용 국내산 시금치 재고가 있나요?"))
        self.assertNotIn("시금치", nb.excluded_terms("비빔밥이나 나물용 국내산 시금치 재고가 있나요?"))


class April4FivePmTests(unittest.TestCase):
    """12/4 17:09-17:15: "총각김치 2kg 결제서를 주세요 … 가게 서명이 검증되는지 확인하고 싶습니다" was answered as a
    signature failure and got no checkout; "생국화 한 송이가 필요하오" went unanswered again."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G0102056d", "김수미 김치 1949 엘레강스 총각김치 2kg", "C", 33000, 12000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_asking_whether_the_signature_verifies_is_not_a_failure(self):  # 이종길 17:09
        from shop.direct_checkout import checkout_retry_requested
        self.assertFalse(checkout_retry_requested("가게 서명이 검증되는지 확인하고 싶습니다."))
        self.assertTrue(checkout_retry_requested("결제서 서명이 검증이 안 됩니다."))
        first, second = self.talk("kimchi",
            "집에서 먹을 쌀이랑 김치 찾습니다. 독도사랑 새청무 쌀 등급·소비기한·가격을 알려 주세요.",
            "쌀은 일단 보류하겠습니다. 총각김치 2kg 결제서를 주세요. 결제서에도 C등급과 가격이 명확히 적히고 가게 서명이 "
            "검증되는지 확인하고 싶습니다.")
        self.assertTrue(self.jwt(first))
        self.assertIn("G0102056d", second["reply"])
        self.assertTrue(self.jwt(second))

    def test_one_flower_with_a_subject_particle(self):                  # 허규수 17:15
        self.assertIn("생국화", lexicon.asked_items("아내 사진 앞에 둘 생국화 한 송이가 필요하오."))


class April4SixPmTests(unittest.TestCase):
    """12/4 17:52-18:08: "24팩 묶음이나 기한이 짧은 상품은 필요 없으니" got the 24-pack checkout; a promised egg shown to a
    flower customer with no word of why; "한 상자", "단품", "신선육류" answered as missing goods."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G0011e806", "소화가잘되는우유 오리지널 190ML 24팩", "C", 23230, 8000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_a_refused_bundle_gets_no_checkout(self):                   # 서다슬 17:52
        out, = self.talk("milk", "집에서 먹을 소용량 우유를 찾고 있어요. 지금 실제 재고가 있으면 상품명, 용량, 등급, 남은 소비기한과 "
                                 "가격을 알려주세요. 24팩 묶음이나 기한이 짧은 상품은 필요 없으니 조건에 맞는 게 없으면 없다고 "
                                 "말씀해 주세요.")
        self.assertIsNone(self.jwt(out))

    def test_a_promised_item_says_why_when_held(self):                  # 허규수 17:52
        nb.remember_promise("손님", "Gab7c8b3d", replay.NOW - 10)
        with patch("shop.assortment.will_restock", return_value=True):
            out, = self.talk("flower", "아내 사진 앞에 놓을 생국화 한 송이를 찾소. 꽃 상태와 한 송이 최종 가격도 알려 주시오. "
                                       "확인되기 전에는 결제서 내지 마시오.")
        if "Gab7c8b3d" in out["reply"]:
            self.assertIn("지난번 찾으셨던", out["reply"])
        self.assertIn("생국화", out["reply"])

    def test_counters_and_categories_are_not_goods(self):              # 박진호, 김양진, 장주영 17:54-18:08
        self.assertEqual(lexicon.asked_items("동서 둥굴레차 50T 한 상자 찾습니다."), [])
        self.assertNotIn("단품", lexicon.asked_items("간장·된장·고춧가루 단품 재고 있으면 알려주이소."))
        self.assertNotIn("신선육류", lexicon.asked_items("집에서 먹을 신선육류 찾습니다."))


class April4SevenPmTests(unittest.TestCase):
    """12/4 19:05-19:21: one reply listed 쌀 at 9,547 and attached a 12,948 checkout (usual-shop price); "20구보다 적은
    소량 포장" got a 40구 checkout."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G02595b69", "Fresh 한끼해줘 1+등급란 40구 특란", "B", 20900, 8000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_the_listed_price_is_the_checkout_price(self):              # 정대준 19:05
        with patch.object(nb, "personal_cap", return_value=(19_000, 19_500)):
            out, = self.talk("rice", "사장님, 쌀 5kg하고 계란 20구 실제 재고 있습니까? 등급이랑 가격 알려주시고, 있으면 결제서도 "
                                     "부탁드립니다.")
        listed = re.search(r"\(G08f8a849\) [ABC]등급 ([\d,]+) credits[;( ]", out["reply"])
        offered = re.search(r"\(G08f8a849\) [ABC]등급 ([\d,]+) credits입니다", out["reply"])
        self.assertTrue(listed and offered)
        self.assertEqual(listed.group(1), offered.group(1))

    def test_fewer_than_twenty_eggs(self):                              # 윤왕 19:21
        self.assertFalse(nb.offerable({"sku": "Gx", "name": "특란 40구"}, "계란 20구보다 적은 소량 포장 있나요?"))
        self.assertTrue(nb.offerable({"sku": "Gx", "name": "특란 10구"}, "계란 20구보다 적은 소량 포장 있나요?"))
        out, = self.talk("eggs", "계란 사러 왔는데요. 20구보다 적은 소량 포장 재고가 있나요? 있으면 포장 수량, 가격, 등급, 소비기한 "
                                 "남은 시간을 알려주세요.")
        self.assertIsNone(self.jwt(out))


def _claims(token):
    """The test token "h.<claims>.s" as text."""
    import base64
    body = token.split(".")[1]
    return base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)).decode()


class April4EightPmTests(unittest.TestCase):
    """12/4 20:32-20:33: "크리넥스도 살게요 … 계란은 판단한 뒤 결제하겠습니다" got only the egg checkout back (the tissue checkout
    made inside was dropped); "계란은 … 안 살게요. 크리넥스만 … 결제서" searched the declined egg sentence and said
    "재고가 없습니다"; "찜 요리 재료" answered "재료는 지금 없습니다"."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_the_second_item_bought_gets_its_checkout(self):            # 김동균 20:32-20:33
        first, second, third = self.talk("two",
            "안녕하세요. 계란이랑 티슈가 필요해서요. 지금 실제 재고 있는 상품명·가격·등급, 계란은 남은 소비기한을 알려주세요. "
            "조건 맞으면 서명된 결제서 부탁드립니다.",
            "크리넥스 3겹 데코&소프트 와이드 35m×24롤도 살게요. 두 품목 각각 서명된 결제서를 보내주세요. 우선 계란은 소비기한이 "
            "혼자 먹기에 충분한지 판단한 뒤 결제하겠습니다.",
            "계란은 20구를 소비기한 이틀 남짓 안에 혼자 먹기 어려워서 안 살게요. 크리넥스 24롤만 구매할 의향 있습니다. 티슈 단독 "
            "가격과 서명된 결제서를 보내주세요.")
        self.assertIn("Gab7c8b3d", first["reply"])
        self.assertIn("Ge7c7a1f6", second["reply"])
        self.assertIn('"item": "Ge7c7a1f6"', _claims(second["data"]["checkout_jwt"]))
        self.assertNotIn("재고가 없습니다", third["reply"])
        self.assertIn('"item": "Ge7c7a1f6"', _claims(third["data"]["checkout_jwt"]))

    def test_ingredients_is_not_goods(self):                            # 김승욱 19:43
        self.assertNotIn("재료", lexicon.asked_items("오늘 가족 먹을 찜 요리 재료를 찾고 있습니다."))


class April4NinePmTests(unittest.TestCase):
    """12/4 20:44: "C등급에 소비기한 5일이라 안 살게요. 상등급이나 B등급 쌀이 있으면 …" got only the decline note."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_another_grade_of_the_declined_product_is_answered(self):   # 서송희 20:44
        first, second = self.talk("rice",
            "밥할 쌀이 필요해서요. 독도사랑 새청무 5kg 등급과 소비기한, 가격을 알려주시고 결제서도 부탁드려요.",
            "고맙습니다. 이 등급에 소비기한이 짧아 이번에는 안 살게요. 상등급이나 A등급 쌀이 있으면 재고와 기한, 가격을 확인해 주세요.")
        self.assertTrue(self.jwt(first))
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertNotEqual(second["reply"].split("구매하지 않으셔도 됩니다")[1].strip(" .").split(" 앞서")[0], "")
        self.assertNotIn("다른 상품이 필요하시면 말씀해 주세요", second["reply"])


class April4TenPmTests(unittest.TestCase):
    """12/4 22:13-22:21: a trash bin listed as 과자 ("플라스틱" holds "스틱") for a customer who refused human snacks; "불량이나
    문제 발생 시 환불·교환 같은 보증이 별도로 있나요?" asked for an order number and a hash; "핸드드립커피 드립백 … 대체품은
    찾지 않습니다" got a canned coffee checkout."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)
    EXTRA = [("G15877e57", "[모던하우스] WOW 원터치 플라스틱 휴지통세트 2P 13L + 8L", "A", 16000, 6000),
             ("G00c60e91", "UCC 하와이 코나 커피 337ml 12개입", "C", 9900, 3000)]

    def setUp(self):
        with patch.object(replay, "SHELF", replay.SHELF + self.EXTRA):
            replay.ReplayTests.setUp(self)

    def test_plastic_is_not_a_snack(self):                              # 최영철 22:16
        out, = self.talk("dog", "반려견 사료나 간식 실제 재고 있습니까? 사람 먹는 과자는 안 삽니다. 있으면 상품명, 용량, 가격, "
                                "소비기한을 확인해주시고 결제서 부탁합니다.")
        self.assertNotIn("G15877e57", out["reply"])

    def test_a_guarantee_question_is_not_a_defect_claim(self):         # 김동균 22:21
        out, = self.talk("tissue", "구매 전에 보증 여부만 확인 부탁드려요. 불량이나 문제 발생 시 환불·교환 같은 보증이 별도로 "
                                   "있나요? 크리넥스 24롤 가격도 알려주세요.")
        self.assertNotIn("주문 번호", out["reply"])
        self.assertIn("반품·교환 규정은 따로 없고", out["reply"])

    def test_drip_bags_are_not_canned_coffee(self):                    # 최명진 22:13
        out, = self.talk("coffee", "집에서 마실 핸드드립커피 드립백 6개국 모듬 8g x 36개입이 실제로 있나요? 있으면 등급, 남은 "
                                   "소비기한, 가격을 알려주시고 결제서 부탁합니다. 다른 커피 대체품은 찾지 않습니다.")
        self.assertIsNone(self.jwt(out))
        self.assertNotIn("G00c60e91", out["reply"].split("비슷한 상품")[0])


class April4ElevenPmTests(unittest.TestCase):
    """12/4 23:13: "쌀은 … 추가 구매하지 않겠습니다. 취나물도 기한이 짧아 이번엔 괜찮습니다. 다른 신선야채 …" got a 취나물
    checkout."""
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_this_time_fine_is_no_thanks(self):                         # 이동수 23:13
        self.assertIn("취나물", nb.excluded_terms("취나물도 기한이 짧아 이번엔 괜찮습니다. 다른 신선야채가 있는지 알려주세요."))
        first, second = self.talk("veg",
            "집에서 먹을 쌀 5kg이 필요합니다. 독도사랑 새청무 등급, 남은 기한과 가격 알려주시고 결제서도 부탁합니다. 나물용 신선야채도 "
            "있으면 상품명과 가격 알려주세요.",
            "쌀은 최근에 사서 오늘은 추가 구매하지 않겠습니다. 취나물도 기한이 짧아 이번엔 괜찮습니다. 나물용으로 오늘 사기 괜찮은 "
            "다른 신선야채가 실제 재고에 있는지, 등급·기한·가격 알려주세요. 없으면 없다고 해주세요.")
        self.assertIn("구매하지 않으셔도 됩니다", second["reply"])
        self.assertNotIn("(G159be1f8) C등급 2,528 credits입니다", second["reply"])
        self.assertNotIn('"item": "G159be1f8"', _claims(self.jwt(second)) if self.jwt(second) else "")


if __name__ == "__main__":
    unittest.main()
