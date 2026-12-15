"""Many follow-up turns built from pieces of real customer messages: the sale path must never fail, never hand the
message to the model, and never answer an unconditional "I won't buy it" with a checkout for that item."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import json
import random
import unittest

import test_conversations_replay as replay

OPENERS = ["취나물 있나요? 등급, 소비기한, 가격 알려주세요. 조건 맞으면 결제서 부탁합니다.",
           "독도사랑 새청무 쌀 5kg 재고 있나요? 결제서 주세요.",
           "계란 20구 있으면 가격이랑 기한 알려주세요. 결제서는 아직 내지 마시오.",
           "동서 둥굴레차 있나요? 살게요."]
PIECES = ["감사합니다.", "C등급이라 이번엔 구매하지 않을게요.", "결제서에도 등급이 B로 표시되어 있나요?",
          "포장 중량이 몇 g인지 알려주세요.", "생나물인지 건나물인지 확인해 주세요.", "보관 상태는 어떤가요?",
          "원산지가 어디인가요?", "소비기한이 몇 시간 남았나요?", "포럼엔 5,984원이던데 지금 가격도 같은지요?",
          "10~15구 소량 팩 있나요?", "소량 우유나 채소도 있나요?", "세탁세제도 취급하나요?", "배드민턴 셔틀콕은 재고가 있나요?",
          "확인되기 전에는 구매하지 않을게요.", "결제서는 아직 보류할게요.", "조건 맞으면 결제서 부탁합니다.",
          "그 조건으로 살게요.", "대체품은 필요 없습니다.", "20구는 많아서 계란은 안 사겠습니다.", "사이즈도 알려주세요.",
          "김밥이나 떡볶이 완제품 있으면 알려주세요.", "이 가격으로 결제서 보내주세요."]


class FollowUpFuzzTests(unittest.TestCase):
    def test_six_hundred_follow_ups(self):
        rng = random.Random(1202)
        for n in range(600):
            case = replay.ReplayTests("test_fruit_is_not_answered_with_kimchi")
            case.setUp()
            try:
                opener = rng.choice(OPENERS)
                follow = " ".join(rng.sample(PIECES, rng.randint(1, 4)))
                first, second = case.talk(f"f{n}", opener, follow)        # talk() asserts no defer
                self.assertTrue(second.get("reply"), (opener, follow))
                declines = any(p in follow for p in ("이번엔 구매하지 않을게요", "계란은 안 사겠습니다"))
                if declines and case.jwt(first) and case.jwt(second):
                    held = json.loads(replay.nb.urlsafe_b64decode(case.jwt(first).split(".")[1] + "=="))["item"]
                    now = json.loads(replay.nb.urlsafe_b64decode(case.jwt(second).split(".")[1] + "=="))["item"]
                    if "계란은 안 사겠습니다" in follow and held == "Gab7c8b3d" or "이번엔 구매하지" in follow:
                        self.assertNotEqual(now, held, (opener, follow, second["reply"]))
            finally:
                case.doCleanups()


if __name__ == "__main__":
    unittest.main()
