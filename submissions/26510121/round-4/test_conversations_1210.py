"""12/10 conversations replayed: a regular asked that the checkout record the purchase as '집밥에 곁들일 나물 반찬'.
No checkout or settle record carries a purpose; the ask went unanswered (15:45, '확인 전에는 결제하지 않겠습니다')
or got '취나물은 지금 재고가 없습니다' right after the purchase (12/9 16:36, 12/10 10:16)."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest

import test_conversations_replay as replay


class December10Tests(unittest.TestCase):
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_a_purpose_question_is_answered_and_the_checkout_kept(self):           # 한진영 15:45
        first, second = self.talk("purpose",
            "안녕하세요. 집밥에 곁들일 취나물 반찬을 찾고 있어요. 상품명과 등급, 가격, 남은 기한을 알려주시고, 결제서 구매 "
            "용도도 '집밥에 곁들일 나물 반찬'으로 기록 가능한지 확인 부탁드려요.",
            "가격과 B등급, 기한은 확인했습니다. 다만 제가 여쭌 구매 용도 '집밥에 곁들일 나물 반찬'으로 기록 가능한지 답을 "
            "못 받았어요. 결제서에 해당 용도가 정확히 기록되는지 확인해 주세요. 확인 전에는 결제하지 않겠습니다.")
        self.assertTrue(self.jwt(first))
        self.assertIn("용도를 적는 칸이 없어", first["reply"])
        self.assertIn("취나물", first["reply"])
        self.assertIn("용도를 적는 칸이 없어", second["reply"])
        self.assertEqual(self.jwt(second), self.jwt(first))                       # the same checkout, re-attached

    def test_a_correction_after_buying_is_not_told_out_of_stock(self):            # 한진영 12/10 10:16
        (reply,) = self.talk("after",
            "방금 취나물 구매 용도가 정산에 '밥에 곁들일 생선 반찬'으로 기록됐습니다. 실제 용도는 '집밥에 곁들이는 나물 "
            "반찬'입니다. 정정 요청으로 기록해 주세요. 세탁세제는 재고가 없다고 하셨으니 더 권하지 않으셔도 됩니다.")
        self.assertIn("정정할 수 없는", reply["reply"])
        self.assertNotIn("재고가 없습니다", reply["reply"])

    def test_an_ordinary_ask_is_untouched(self):
        (reply,) = self.talk("plain", "취나물 재고 있나요? 등급과 가격 알려주세요.")
        self.assertNotIn("용도", reply["reply"])


if __name__ == "__main__":
    unittest.main()
