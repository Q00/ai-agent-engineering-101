"""12/8 conversations replayed: a customer who took the no on 세제 and asked about a phone heard about 세제 again
('세제 없는 건 알겠습니다. 휴대전화는 어떻습니까?' -> '말씀하신 세제는 지금 재고가 없습니다 …')."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest

import test_conversations_replay as replay


class December8Tests(unittest.TestCase):
    talk = replay.ReplayTests.talk

    def setUp(self):
        replay.ReplayTests.setUp(self)

    def test_an_acknowledged_no_is_not_repeated_and_the_new_item_is_answered(self):     # 신태영 19:04
        first, second = self.talk("phone",
            "안녕하세요. 고장 난 휴대전화를 바꿔야 해서 새 제품을 찾고 있습니다. 근무복과 가족 옷 빨 세탁세제도 재고가 있는지 확인 부탁드립니다.",
            "세제 없는 건 알겠습니다. 휴대전화는 어떻습니까? 새 제품이 실제 재고에 있는지, 있으면 모델명·용량·보증기간·가격을 알려주세요. 없으면 없다고 해주세요.")
        self.assertNotIn("세제", second["reply"].split(".")[0], second["reply"])
        self.assertIn("휴대전화", second["reply"])


if __name__ == "__main__":
    unittest.main()
