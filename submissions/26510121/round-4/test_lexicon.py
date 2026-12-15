import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest

from shop import lexicon
from shop.negotiation_bridge import loose_stock_sku, stocked_matches


class LexiconTests(unittest.TestCase):
    UNITS = [{"sku": "G1f5bc355", "name": "당일수확 GAP인증 쌈채소 모듬 4종 1kg"},
             {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg / 26년산 햅쌀"},
             {"sku": "Gab7c8b3d", "name": "한계란 난각번호 1번 유정란 20구"},
             {"sku": "G5c96ee78", "name": "정식수입 사토노유키 실큰두부 300g"}]

    def test_customer_words_reach_the_shelf(self):
        cases = {"상추 있나요": "G1f5bc355", "잎채소 찾아요": "G1f5bc355", "새청무쌀 5kg 주세요": "G08f8a849",
                 "백미 있어요?": "G08f8a849", "달걀 한 판": "Gab7c8b3d", "연두부 있나요": "G5c96ee78"}
        for text, sku in cases.items():
            self.assertEqual(stocked_matches(text, self.UNITS), [sku], text)
            self.assertEqual(loose_stock_sku(text, self.UNITS), sku, text)

    def test_longer_words_win_and_order_follows_the_text(self):
        self.assertEqual(lexicon.terms_in("총각김치랑 두부", extra=("김치", "총각김치", "두부")), ["총각김치", "두부"])
        self.assertEqual(lexicon.terms_in("달걀이랑 상추"), ["계란", "쌈채소"])

    def test_a_category_word_never_picks_a_product_through_its_brand(self):
        # 12/2 22:04: "자반고등어나 집 반찬으로 먹을 생선" got a [반찬천국] 취나물 checkout
        units = [{"sku": "G159be1f8", "name": "[반찬천국] 취나물"}]
        text = "노르웨이산 자반고등어나 집 반찬으로 먹을 생선 실제 재고 있나요?"
        self.assertEqual(stocked_matches(text, units), [])
        self.assertIsNone(loose_stock_sku(text, units))
        self.assertIn("자반고등어", lexicon.terms_in(text))
        self.assertEqual(stocked_matches("반찬천국 취나물 있나요", units), ["G159be1f8"])   # the brand itself still works

    def test_the_built_lexicon_holds_customer_vocabulary(self):
        for word in ("취나물", "계란", "새청무", "둥굴레차", "두부", "총각김치"):
            self.assertIn(word, lexicon.TERMS)
        for word in ("오늘", "등급", "재고", "가격"):
            self.assertNotIn(word, lexicon.TERMS)


if __name__ == "__main__":
    unittest.main()
