"""12/3 03:00 conversations: listings show the lot of the grade asked for, and both of two joined goods get an answer."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "shop"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from shop import lexicon, negotiation_bridge as nb


class ListingGradeTests(unittest.TestCase):
    def test_grades_wanted(self):
        self.assertEqual(nb.wanted_grades("A나 B등급에 기한 넉넉한 것 있으면 결제서 주세요."), {"A", "B"})
        self.assertEqual(nb.wanted_grades("B등급 있나요?"), {"B"})
        self.assertEqual(nb.wanted_grades("C등급은 피하려고 합니다."), set())
        self.assertEqual(nb.wanted_grades("C등급 말고 B등급으로 주세요."), {"B"})
        self.assertEqual(nb.wanted_grades("생선 있나요?"), set())

    def test_pick_row(self):
        rows = [{"grade": "C", "n": 1}, {"grade": "B", "n": 2}]
        self.assertEqual(nb.pick_row(rows, {"A", "B"})["n"], 2)
        self.assertEqual(nb.pick_row(rows, set())["n"], 1)
        self.assertEqual(nb.pick_row(rows, {"A"})["n"], 1)          # none of that grade: still list what there is

    def test_joined_goods_both_asked(self):
        text = "혹시 기본 세면용품이나 화초 흙도 실제 재고 있으면 상품명과 가격 알려주세요."
        self.assertEqual(lexicon.asked_items(text), ["세면용품", "흙"])
        self.assertNotIn("남편", lexicon.asked_items("남편이나 아이 간식도 있나요?"))
        self.assertEqual(lexicon.asked_items("셔틀콕은 재고가 있나요?"), ["셔틀콕"])


if __name__ == "__main__":
    unittest.main()
