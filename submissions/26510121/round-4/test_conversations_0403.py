"""12/3 03:40-04:40 conversations replayed on a fresh shelf: a refund request answered from what the conversation
paid (not the same request for the hash, twice), a declined checkout not claimed to be withdrawn, "김치는 잘
샀습니다" setting 김치 aside, "게시글의 자반고등어" not read as a chair, unknown goods named plainly."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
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


if __name__ == "__main__":
    unittest.main()
