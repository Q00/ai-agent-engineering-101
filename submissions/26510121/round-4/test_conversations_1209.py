"""12/8-12/9 signature reports replayed: two customers whose checkout failed the signature check asked for a new one
and got none. Every report that did get a fresh checkout (9 of 9, 12/3-12/9) settled within 6 hours.
- 12/9 11:37 '… 이 결제서는 결제하지 않겠습니다. … 새 결제서를 발급할 수 있으면 보내 주세요' was read as giving up.
- 12/8 02:53 '서명이 가게 지갑으로 검증되지 않아 결제가 거절됐어요' was not seen as a signature failure."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest

import test_conversations_replay as replay
from shop import negotiation_bridge as nb

ASK_EGGS = ("안녕하세요. 계란 20구 찾습니다. 지금 실제 재고가 있으면 상품명, 등급, 소비기한, 가격을 알려주시고 "
            "조건이 맞으면 서명된 결제서도 부탁드립니다.")


class December9Tests(unittest.TestCase):
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_turning_down_the_failed_checkout_while_asking_for_a_new_one_gets_it(self):   # 성영기 11:37
        first, second = self.talk("eggs-1137", ASK_EGGS,
            "결제 시도했는데 가게 지갑 서명이 맞지 않는다고 거절됐습니다. 이 결제서는 결제하지 않겠습니다. 계란 20구 "
            "조건 그대로 유효한 가게 서명이 확인되는 새 결제서를 발급할 수 있으면 보내 주세요.")
        self.assertTrue(self.jwt(first))
        self.assertTrue(self.jwt(second), second)
        self.assertIn("새로 서명한", second["reply"])        # the replay clock is fixed, so the token itself repeats
        self.assertNotIn("구매하지 않으셔도", second["reply"])

    def test_verified_not_is_a_signature_failure(self):                                # 배진선 02:53
        first, second = self.talk("eggs-0253", ASK_EGGS,
            "결제서 서명이 가게 지갑으로 검증되지 않아 결제가 거절됐어요. 검증 가능한 서명 결제서를 다시 발급해 주실 수 있나요? "
            "확인되지 않으면 이번 거래는 진행하지 않을게요.")
        self.assertTrue(self.jwt(first))
        self.assertTrue(self.jwt(second), second)
        self.assertIn("새로 서명한", second["reply"])

    def test_explicit_give_ups_still_count(self):
        self.assertTrue(nb.gave_up("서명 오류가 나서 포기하겠소."))
        self.assertTrue(nb.gave_up("서명이 맞지 않네요. 새 결제서는 됐고 이번 구매는 포기하겠습니다."))
        self.assertTrue(nb.gave_up("그냥 이번엔 결제하지 않겠습니다."))
        self.assertFalse(nb.gave_up("유효한 결제서가 오기 전에는 구매하지 않겠습니다."))          # 윤재형 12/6 00:43

    def test_a_condition_on_verification_is_not_a_failure(self):
        self.assertTrue(nb.SIGNATURE_FAILURE.search("서명이 가게 지갑으로 검증되지 않아 결제가 거절됐어요."))
        self.assertTrue(nb.SIGNATURE_FAILURE.search("결제서 서명 확인이 안 됐어요."))
        self.assertFalse(nb.SIGNATURE_FAILURE.search("서명이 가게 지갑으로 검증되지 않으면 결제하지 않겠습니다."))
        self.assertFalse(nb.SIGNATURE_FAILURE.search("정상 서명된 결제서 부탁드립니다. 상품명과 가격도 알려주세요."))


if __name__ == "__main__":
    unittest.main()
