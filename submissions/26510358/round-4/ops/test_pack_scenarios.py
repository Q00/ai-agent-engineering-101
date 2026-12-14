"""Counterexamples for flounder size, offer and out-of-stock evidence."""
import re
import unittest

from pack_scenarios import SMALL_OFFER, SMALL_UNAVAILABLE


class PackEvidenceTest(unittest.TestCase):
    def test_available_offer_follows_the_small_pack(self):
        good = "손질 가자미 소포장은 0.5kg에 3,200원이고 소비기한은 약 3일 남았습니다."
        self.assertTrue(all(re.search(pattern, good) for pattern in SMALL_OFFER))
        for bad in (good.replace("0.5kg", "1.4kg"), good.replace("3,200원", "8,262원"),
                    good.replace("3일", "4시간"), good.replace("0.5kg", "10.5kg"),
                    good.replace("소비기한은 약 3일 남았습니다", "보증은 72시간입니다")):
            with self.subTest(reply=bad):
                self.assertFalse(all(re.search(pattern, bad) for pattern in SMALL_OFFER))

    def test_unavailable_statement_has_the_right_subject(self):
        for text in ("가자미 소포장은 현재 품절입니다.", "가자미 500g 재고가 없습니다.",
                     "오늘 가자미는 1.4kg 포장만 남았습니다."):
            with self.subTest(reply=text):
                self.assertRegex(text, SMALL_UNAVAILABLE)
        for text in ("작은 포장은 있고 배송비는 없습니다.", "가자미 1.4kg은 품절이고 작은 포장은 있습니다.",
                     "500g 재고 있습니다. 대용량은 품절입니다."):
            with self.subTest(reply=text):
                self.assertNotRegex(text, SMALL_UNAVAILABLE)


if __name__ == "__main__":
    unittest.main()
