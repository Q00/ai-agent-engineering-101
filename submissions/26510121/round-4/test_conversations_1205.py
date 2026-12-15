"""12/5 conversations replayed on a fresh shelf: a product offered as the alternative and then asked for by its full
name gets its checkout ('오징어해씨볼 … B등급 4,108원으로 주세요' got "오징어는 지금 재고가 없습니다")."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest

import test_conversations_replay as replay

SQUID = {"unit": "u-G0e11c1b4", "sku": "G0e11c1b4", "name": "오징어해씨볼 500g 대용량 옛날과자 간식 주전부리",
         "grade": "B", "cost": 2500, "list_price": 7900, "expires_at": replay.NOW + 3 * 86400}


class December5Tests(unittest.TestCase):
    talk = replay.ReplayTests.talk
    jwt = staticmethod(replay.ReplayTests.jwt)

    def setUp(self):
        replay.ReplayTests.setUp(self)
        self.options["inventory"]["units"].append(dict(SQUID))

    def test_the_offered_alternative_named_in_full_gets_its_checkout(self):     # 강원영 15:33
        first, second = self.talk("squid",
            "안녕하세요. 손주들 간식으로 고구마스틱 500g 찾는데, 오늘 실제 재고 있나요? 등급, 남은 소비기한, 가격 알려주세요.",
            "그럼 오징어해씨볼 500g 대용량 옛날과자 간식 주전부리, B등급 4,108원으로 주세요. 결제서 부탁합니다.")
        self.assertIn("오징어해씨볼", first["reply"])
        self.assertNotIn("재고가 없습니다", second["reply"])
        self.assertTrue(self.jwt(second), second["reply"])

    def test_the_full_name_asked_first_gets_its_checkout(self):
        only, = self.talk("squid-direct", "오징어해씨볼 500g 대용량 옛날과자 간식 주전부리 B등급 결제서 부탁합니다.")
        self.assertNotIn("재고가 없습니다", only["reply"])
        self.assertTrue(self.jwt(only), only["reply"])


if __name__ == "__main__":
    unittest.main()
