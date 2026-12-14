"""Real forged-handler regressions for explicitly named varieties and substitute follow-ups."""
import importlib.util
import json
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

import customer_scenarios as scenarios


class SubstituteConsentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("substitute_handler", Path(__file__).resolve().parents[1] / "tools/a2a_handler/logic.py")
        cls.handler = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.handler)

    def replay(self, goods, steps, stock=None, profile=None):
        with tempfile.TemporaryDirectory() as d, chdir(d):
            result = scenarios.run_steps(self.handler, "consent", (goods, profile or {}, steps), "consent", stock_by_turn=stock)
            self.assertEqual(result[0], "pass", result)
            path = Path("tmp/test/consent/holds.json")
            holds = json.loads(path.read_text() or "{}") if path.exists() else {}
            return {uid for uid in holds if not uid.startswith("_")}

    def test_tea_count_is_a_pack_size_and_not_permission_to_sign_for_fewer_bags(self):
        tea = ("G0746760c", "동서 둥굴레차 50T 60g", "C", 3776, 54, 24)
        with patch.dict(scenarios.GOODS, tea=tea):
            for text in ("둥굴레차 100T 한 상자만 구매합니다. 결제서 주세요.",
                         "동서 둥굴레차 100 t 60g 결제서 부탁해요.",
                         "둥굴레차 30티백만 결제서 주세요. 다른 건 필요 없어요.",
                         "둥굴레차 50T 말고 100T 결제서 주세요.",
                         "둥굴레차 50T 60g 가격과 남은 기한만 알려 주세요. 아직 주문하지 않아요.",
                         "생수와 둥굴레차 100T 결제서 부탁합니다."):
                with self.subTest(text=text):
                    self.assertFalse(self.replay(["tea"], [(text, [], [])]))
            for text in ("둥굴레차 50T 60g C등급 한 개 구매합니다. 결제서 한 장 주세요.",
                         "동서 둥굴레차 50티백 한 통 살게요. 결제서 보내주세요.",
                         "동서 둥굴레차 50T 1개 결제서 부탁합니다.",
                         "둥굴레차 한 통 살게요. 결제서 보내주세요."):
                with self.subTest(text=text):
                    self.assertEqual(self.replay(["tea"], [(text, ["tea"], [])]), {"u-tea"})

    def test_excluded_stock_is_not_a_substitute_for_the_item_actually_requested(self):
        tea = ("G0746760c", "동서 둥굴레차 50T 60g", "C", 3776, 54, 24)
        with patch.dict(scenarios.GOODS, tea=tea):
            for text in ("둥굴레차는 빼고 보리차만 구입합니다. 결제서 주세요.",
                         "둥굴레차 대신 보리차만 주세요. 결제서 부탁드립니다.",
                         "동서 둥굴레차는 빼고 생수만 구입합니다. 결제서 주세요.",
                         "쌀은 빼고 밀가루만 구매할게요. 결제서 주세요."):
                with self.subTest(text=text):
                    self.assertFalse(self.replay(["tea", "namedRice"], [(text, [], [])]))
            for text in ("보리차는 빼고 둥굴레차 한 통 구입합니다. 결제서 주세요.",
                         "둥굴레차 50T 한 통 결제서 주세요. 보리차는 제외해주세요.",
                         "둥굴레차 100T 말고 50T 한 통만 구매할게요. 결제서 부탁해요."):
                with self.subTest(text=text):
                    self.assertEqual(self.replay(["tea"], [(text, ["tea"], [])]), {"u-tea"})
            steps = [("둥굴레차 대신 쌀만 사고 싶습니다. 결제서 주세요.", [], ["제외", "예약"]),
                     ("새청무 쌀 5kg B등급 한 개 결제서 주세요.", ["namedRice"], [])]
            self.assertEqual(self.replay(["tea", "namedRice"], steps), {"u-namedRice"})

    def test_explicit_refusal_unknown_variety_and_normal_quantity(self):
        for text in ("독도사랑 새청무 쌀 2kg만 결제서 주세요. 대체품은 필요 없어요.",
                     "독도사랑 새청무 쌀 2kg만 팔아주세요. 없으면 없다고 해주세요.",
                     "백진주 쌀 2kg만 결제서 부탁해요.", "백진주 쌀만 살게요."):
            with self.subTest(text=text):
                self.assertFalse(self.replay(["rice2"], [(text, [], [])]))
        self.assertEqual(self.replay(["namedRice"], [("쌀 한 개 결제서 주세요.", ["namedRice"], [])]), {"u-namedRice"})

    def test_advertised_single_quantity_is_not_a_second_package_size(self):
        for text in ("새청무쌀 5kg B등급 1개 살게요. 결제서 주세요.",
                     "새청무쌀5kg B등급 1개 구매할게요.",
                     "계란 20구 1개 결제서 주세요."):
            key = "eggB" if "계란" in text else "namedRice"
            with self.subTest(text=text):
                self.assertEqual(self.replay([key], [(text, [key], [])]), {"u-" + key})
        for text in ("새청무 쌀 2kg 1개 결제서 주세요. 없으면 없다고 해주세요.",
                     "새청무 쌀 5kg 1개입만 살게요. 대체품은 필요 없어요."):
            self.assertFalse(self.replay(["namedRice"], [(text, [], [])]))

    def test_a_stock_or_price_question_never_reserves_before_selection(self):
        for text in ("새청무쌀 5kg 가격이 얼마인가요?", "새청무쌀5kg 재고 있나요?",
                     "쌀 가격 알려주세요.", "새청무쌀 5kg B등급 소비기한이 언제까지인가요?"):
            with self.subTest(text=text):
                self.assertFalse(self.replay(["namedRice"], [(text, [], [])]))
        steps = [("새청무쌀 5kg 가격이 얼마인가요?", [], []),
                 ("새청무쌀 5kg B등급 살게요. 결제서 주세요.", ["namedRice"], [])]
        self.assertEqual(self.replay(["namedRice"], steps), {"u-namedRice"})

    def test_explicit_postponement_does_not_create_a_checkout_or_hold(self):
        for text in ("새청무 쌀 5kg B등급 재고 확인 부탁합니다. 구매는 보류할게요.",
                     "쌀 5kg 가격이 궁금합니다. 주문은 일단 보류합니다.",
                     "쌀 5kg B등급 한 포대 주세요. 아니, 지금은 결제서 발급을 보류해 주세요.",
                     "새청무 쌀 5kg 재고 확인 부탁드려요.",
                     "새청무 쌀 5kg B등급 가격과 기한 확인 부탁합니다. 아직 주문하지 않습니다."):
            with self.subTest(text=text):
                self.assertFalse(self.replay(["namedRice"], [(text, [], [])]))
        for text in ("새청무 쌀 5kg 재고 확인 부탁합니다. 가능하면 결제서도 부탁드려요.",
                     "새청무 쌀 5kg 한 개 결제서 발급해 주세요."):
            with self.subTest(text=text):
                self.assertEqual(self.replay(["namedRice"], [(text, ["namedRice"], [])]), {"u-namedRice"})

    def test_lowest_price_request_does_not_authorize_the_more_expensive_grade(self):
        rice = ("G08f8a849", "새청무 쌀 5kg", "C", 12958, 194, 24)
        other = ("G08f8a849", "새청무 쌀 5kg", "B", 13546, 366, 24)
        with patch.dict(scenarios.GOODS, riceC=rice, riceB=other):
            request = "새청무 쌀 5kg 가장 저렴한 걸로 하나 구매합니다."
            goods = ["riceB", "riceC"]
            self.assertFalse(self.replay(goods, [(request, [], ["C등급 12,958원", "총액 13,297원",
                                                                "B등급 13,546원", "총액 13,891원", "선택"])]))
            for key, grade in (("riceB", "B"), ("riceC", "C")):
                order = f"새청무 쌀 5kg {grade}등급 한 개 결제서 보내 주세요."
                self.assertEqual(self.replay(goods, [(request, [], []), (order, [key], [])]), {"u-"+key})

    def test_total_budget_includes_the_buyer_fee_before_reserving(self):
        # At 12,130 the buyer pays 121 + 210 in standard fees.
        for text in ("새청무쌀 5kg 결제서 주세요. 총 12,460원 이내로요.",
                     "새청무쌀 5kg 수수료 포함 12400크레딧 이하면 살게요. 결제서 주세요.",
                     "새청무쌀 5kg 총액 12461원 미만이면 살게요.",
                     "새청무쌀 5kg 12,460원 이내로 결제서 주세요. 수수료 포함입니다."):
            with self.subTest(text=text):
                self.assertFalse(self.replay(["namedRice"], [(text, [], [])]))
        for text in ("새청무쌀 5kg 총 12461원 이내로 결제서 주세요.",
                     "새청무쌀 5kg 상품가 12130원으로 결제서 주세요."):
            with self.subTest(text=text):
                self.assertEqual(self.replay(["namedRice"], [(text, ["namedRice"], [])]), {"u-namedRice"})

    def test_estimate_on_one_quoted_item_does_not_issue_an_offer(self):
        for text in ("새청무쌀 5kg B등급 수수료 포함 총액만 알려 주세요.", "새청무쌀 5kg 가격이 얼마인가요?",
                     "새청무쌀 5kg 수수료까지 총 결제 금액이 얼마인가요? 결제서는 보내지 마세요."):
            with self.subTest(text=text):
                self.assertFalse(self.replay(["namedRice"], [(text, [], [r"수수료 331", r"총액 12461"])]))

    def test_single_previous_quote_binds_explicit_price_acceptance_without_repeating_the_item(self):
        ask = "새청무쌀 5kg B등급 재고 있나요? 결제서에도 등급과 가격이 똑같이 적히는지 확인 부탁합니다."
        accept = ("그럼 11,530원으로 살게요. 상등급 표기와 B등급이 같이 있어 헷갈립니다. "
                  "결제서에 공식 등급은 B등급, 가격은 11,530원이라고 명확히 적어서 발급해 주세요.")
        profile = {"bought_before": True}
        first = (ask, [], ["11530 credits"])
        steps = [first, (accept, ["namedRice"], ["B등급", "11530 credits"])]
        self.assertEqual(self.replay(["namedRice"], steps, profile=profile), {"u-namedRice"})
        for other in (accept.replace("11,530", "11,000"), accept.replace("B등급", "A등급"),
                      accept.replace("가격은 11,530", "가격은 11,500"),
                      "그럼 11,530원으로 살게요. 아직 결제서는 보내지 마세요.",
                      "그럼 11,530원이 맞나요? 확인만 부탁합니다.",
                      "그럼 11,530원으로 살게요. 다만 2kg이면 결제서 주세요."):
            with self.subTest(other=other):
                self.assertFalse(self.replay(["namedRice"], [first, (other, [], [])], profile=profile))
        self.assertFalse(self.replay(["namedRice"], [first, (accept, [], [])], [["namedRice"], []], profile))

    def test_discount_quote_total_requires_the_exact_saving_against_the_named_shelf(self):
        from substitute_consent import add_estimate
        question = "새청무쌀 5kg B등급 지금 가격이 얼마인가요?"
        step = (question, [], ["11530 credits", "수수료 325", "총액 11855"])
        self.assertFalse(self.replay(["namedRice"], [step], profile={"bought_before": True}))
        name = scenarios.GOODS["namedRice"][1]
        shelf = [dict(name=name, grade="B", price=12130)]
        for price, note in ((11530, ""), (11530, "단골 5% 할인(-500원)."), (10000, "단골 5% 할인(-2130원).")):
            reply = f"{name} / B등급 / {price} credits / 소비기한 표시 없음 / 보증 24시간. {note}"
            result = {"reply": reply, "data": {"checkouts": []}}
            add_estimate(result, shelf, None)
            self.assertEqual(result["reply"], reply)

    def test_one_order_followed_by_total_and_signing_request(self):
        for text in ("새청무쌀 5kg 1개 수수료포함 12461원 구매할게요. 결제서 주세요.",
                     "새청무쌀 5kg 1개 총 12,461원 이내로 결제서 주세요."):
            with self.subTest(text=text):
                self.assertEqual(self.replay(["namedRice"], [(text, ["namedRice"], [])]), {"u-namedRice"})
        for text in ("새청무쌀 5kg 1개입만 수수료 포함 12461원 구매할게요.",
                     "새청무쌀 5kg 1개 총 12,400원 이내로 결제서 주세요."):
            with self.subTest(text=text):
                self.assertFalse(self.replay(["namedRice"], [(text, [], [])]))

    def test_followup_conditions_new_order_and_a_specific_acceptance(self):
        first = scenarios.CASES["F-11"][2][0]
        for followup, expected in [
            ("백진주 쌀 2kg면 살게요.", []),
            ("그걸로 살게요. 소비기한이 10일 이상 남은 것만 결제서 보내주세요.", []),
            ("그 상품으로 할게요. 3000원이면 살게요.", []),
            ("제안한 쌀 2kg 살게요. 예산은 5000원까지예요.", ["rice2"]),
            ("대체품은 말고 계란 20구 결제서 주세요.", ["eggB"]),
            ("네, 그걸로 주세요.", ["rice2"]),
            ("네, 주세요.", ["rice2"]),
            ("네, 구매할게요.", ["rice2"]),
            ("네, 가격만 알려 주세요.", []),
        ]:
            with self.subTest(text=followup):
                holds = self.replay(["rice2", "namedRice", "eggB"], [first, (followup, expected, [])], [["rice2", "eggB"]]*2)
                self.assertEqual(holds, {"u-" + key for key in expected})

    def test_smaller_pack_inquiry_preserves_existing_hold_until_selection(self):
        for sid in ("A-27", "A-28"):
            with self.subTest(sid=sid), tempfile.TemporaryDirectory() as d, chdir(d):
                status, detail = scenarios.run_case(self.handler, sid)
                self.assertEqual(status, "pass", detail)
