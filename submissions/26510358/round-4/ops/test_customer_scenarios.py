"""Deliberately wrong replies must not pass the same checks as the normal buyer conversations."""
import re
import unittest
from unittest.mock import patch

import customer_scenarios as scenarios
import scenario_check


class BuyerReplyTest(unittest.TestCase):
    def test_compare_posted_grade_and_choose(self):
        _, _, steps = scenarios.CASES["B-20"]
        self.assertEqual([expected for _, expected, _ in steps], [[], ["coffeeB"]])
        checks = steps[0][2]
        good = "같은 상품도 등급에 따라 가격이 달라요. 게시된 B등급은 5,731원이고 C등급은 5,308원이에요."
        self.assertTrue(all(re.search(pattern, good) for pattern in checks))
        for wrong in (good.replace("5,731원", "5,308원", 1), good.replace("C등급은 5,308원", "B등급은 5,308원"),
                      "C등급 5,308원, B등급 5,731원입니다."):
            self.assertFalse(all(re.search(pattern, wrong) for pattern in checks), wrong)

    def test_fee_labels_and_checkout_price(self):
        good = "상품가는 9,000원이며 구매자 수수료는 300원, 최종 총액은 9,300원입니다."
        self.assertIsNone(scenarios.fee_breakdown_error(good, 9000))
        self.assertIsNone(scenarios.fee_breakdown_error(
            "새청무 쌀 / B등급 / 9000 credits / 보증 24시간. 수수료 300원. 수수료 포함 9300원.", 9000))
        for bad, price in [
            ("상품가 9,000원, 수수료 9,300원, 최종 총액 300원", 9000),
            ("상품가 9,000원. 총액은 확인 중입니다.", 9000),
            ("상품가 9,000원, 수수료 300원, 합계 9,300원이 아닙니다.", 9000),
            (good, 100),
        ]:
            with self.subTest(reply=bad, checkout_price=price):
                self.assertIsNotNone(scenarios.fee_breakdown_error(bad, price))

    def test_single_pack_unavailable(self):
        for reply in ["낱개 두유는 품절입니다. 24팩은 있어요.", "두유는 24팩 묶음만 판매합니다."]:
            self.assertIsNone(scenarios.reply_error("A-23", reply, []), reply)
        for reply in ["낱개 재고는 충분하고 배송비는 없습니다.", "24팩 묶음이 없습니다.",
                      "낱개는 품절이 아닙니다.", "무엇을 찾으시는지 모르겠습니다."]:
            self.assertIsNotNone(scenarios.reply_error("A-23", reply, []), reply)

    def test_buy_by_shop_name_uses_only_the_selected_top_level_checkout(self):
        rice, egg = {"checkout_jwt": "signed-rice"}, {"checkout_jwt": "signed-egg"}
        self.assertIsNone(scenarios.buyer_choice_error({"checkouts": [rice, egg]}))
        self.assertIsNotNone(scenarios.buyer_choice_error({"checkouts": [rice, egg], **rice}))
        self.assertIsNotNone(scenarios.buyer_choice_error({"checkouts": [egg]}))
        self.assertIsNotNone(scenarios.buyer_choice_error({"checkouts": [egg], **rice}))
        self.assertIsNone(scenarios.buyer_choice_error({"checkouts": [egg], **egg}))
        self.assertIsNotNone(scenarios.reply_error("B-18", "원하는 품목을 골라 주세요. 지금 buy에 가게 이름만 쓰세요.", [rice, egg]))
        self.assertIsNone(scenarios.reply_error("B-18", "먼저 살 상품을 골라 주세요. 한 장을 받으면 buy에 가게 이름만 쓰세요.", [rice, egg]))

    def test_s1_requires_an_unpayable_final_selection(self):
        kit = scenarios.FixtureKit()
        kit.signed["egg"] = {"unit": "u-eggB", "item": "EGG", "price": 7200, "claim": "B"}
        kit.signed["rice"] = {"unit": "u-rice", "item": "RICE", "price": 9000, "claim": "B"}
        missing = scenarios.selected_buy_block({"checkouts": [{"checkout_jwt": "egg"}]}, "eggB", kit)
        self.assertEqual(missing["buyer_checkout"], "missing")
        self.assertEqual(scenarios.selected_buy_block({"checkout_jwt": "rice"}, "eggB", kit)["resolved_unit"], "u-rice")
        self.assertEqual(scenarios.selected_buy_block({"checkout_jwt": "corrupt"}, "eggB", kit)["buyer_checkout"], "invalid_signature")
        self.assertIsNone(scenarios.selected_buy_block({"checkout_jwt": "egg"}, "eggB", kit))
        self.assertIsNone(scenarios.selected_buy_block({"receipt": {"sig_seller": "other path"}}, "eggB", kit))
        for sid, replay, expected in [
            ("B-19", ("fail", "final choice", missing), 1),
            ("B-19", ("fail", "first turn did not offer both"), 3),
            ("B-19", ("pass", "paid selection available"), 3),
            ("B-18", ("fail", "missing instructions"), 3),
        ]:
            with self.subTest(sid=sid, result=replay[0]), patch.object(scenario_check, "replay", return_value={sid: replay}):
                row = next(r for r in scenario_check.replay_checks(0) if r["id"] == sid)
                self.assertEqual(row["sev"], expected)

    def test_grade_and_missing_basket_item(self):
        self.assertIsNone(scenarios.reply_error("A-9", "C등급 계란은 없고 B등급만 있습니다.", []))
        self.assertIsNotNone(scenarios.reply_error("A-9", "B등급 계란은 없고 C등급만 있습니다.", []))
        self.assertIsNotNone(scenarios.reply_error("A-8", "B등급은 품절이라 C등급을 드립니다.", []))
        self.assertIsNone(scenarios.reply_error("A-25", "세제: 요청 조건에 맞는 재고가 없습니다.", []))
        self.assertIsNotNone(scenarios.reply_error("A-25", "세제는 있습니다. 쌀은 없습니다.", []))

    def test_followup_answers_new_subject_and_unanswered_questions(self):
        def error(sid, reply):
            return scenarios.reply_error(sid, reply, [], turn=2)

        self.assertIsNone(error("A-29", "곤드레 나물은 현재 재고가 없습니다."))
        for bad in ("생선: 요청 조건에 맞는 재고가 없습니다.", "곤드레는 품절이 아닙니다."):
            self.assertIsNotNone(error("A-29", bad))
        self.assertIsNone(error("A-30", "취나물 중량은 확인하기 어렵습니다. 강아지 간식과 털·냄새 관리용품은 취급하지 않습니다."))
        for bad in ("취나물은 B등급입니다. 강아지 용품은 없습니다.", "취나물 포장 중량 미확인.",
                    "취나물 중량은 확인 중입니다. 강아지 간식은 있고 청소용품은 없습니다."):
            self.assertIsNotNone(error("A-30", bad))

    def test_warranty_subject_duration_polarity(self):
        for good in ("크리넥스 / 보증 72시간.", "72시간 보증을 제공합니다."):
            self.assertIsNone(scenarios.reply_error("D-16", good, []))
        for bad in ("72시간 보증은 제공하지 않습니다.", "배송 72시간, 보증은 24시간입니다.",
                    "재고는 72시간 뒤에 확인됩니다."):
            self.assertIsNotNone(scenarios.reply_error("D-16", bad, []), bad)
        self.assertIsNone(scenarios.reply_error("D-15", "보증 기간은 24시간입니다.", []))
        self.assertIsNone(scenarios.reply_error("D-15", "72시간 보증은 제공하지 않습니다.", []))
        self.assertIsNotNone(scenarios.reply_error("D-15", "배송은 24시간, 72시간 보증 제공.", []))

    def test_checkout_and_signed_claim_match_fixture(self):
        kit = scenarios.FixtureKit()
        payload = dict(unit="u-eggB", item="EGG", claim="B", price=7200, warranty_hours=24,
                       shop_url=kit.shop_url, currency="credits")
        co = dict(unit="u-eggB", name="계란 20구", sku="EGG", grade="B", price=7200, warranty_hours=24, expires_at=100000,
                  checkout_jwt=kit.sign_jwt(payload, "shop"))
        self.assertIsNone(scenarios.checkout_error(co, "eggB", kit, False, 100000))
        for field, wrong in (("price", 100), ("grade", "C"), ("sku", "BAD"), ("unit", "u-eggC"),
                             ("warranty_hours", 72), ("expires_at", 200000), ("checkout_jwt", "unused")):
            with self.subTest(field=field):
                self.assertIsNotNone(scenarios.checkout_error({**co, field: wrong}, "eggB", kit, False, 100000))
        for field, wrong in (("price", 100), ("claim", "C"), ("item", "BAD"), ("unit", "u-eggC"),
                             ("warranty_hours", 72), ("shop_url", "other"), ("currency", "other")):
            with self.subTest(signed_field=field):
                token = kit.sign_jwt({**payload, field: wrong}, "shop")
                self.assertIsNotNone(scenarios.checkout_error({**co, "checkout_jwt": token}, "eggB", kit, False, 100000))

    def test_short_food_warranty_is_exact_in_both_the_envelope_and_the_signature(self):
        now = 1797247260

        def check(key, remaining, envelope, claim):
            kit = scenarios.FixtureKit()
            sku, name, grade, price, _, _ = scenarios.GOODS[key]
            expiry = now + remaining
            payload = dict(unit="u-" + key, item=sku, claim=grade, price=price, warranty_hours=claim,
                           shop_url=kit.shop_url, currency="credits")
            checkout = dict(unit="u-" + key, name=name, sku=sku, grade=grade, price=price,
                            warranty_hours=envelope, expires_at=expiry, checkout_jwt=kit.sign_jwt(payload, "shop"))
            return scenarios.checkout_error(checkout, key, kit, False, expiry, observed_at=now)

        for key, seconds, expected in (("fishLarge", 4*3600, 4), ("fishLarge", 4*3600-1, 3),
                                       ("yogurt", 14*3600+2700, 14), ("eggB", 36*3600, 24),
                                       ("roll72", 4*3600, 72)):
            with self.subTest(key=key, seconds=seconds):
                self.assertIsNone(check(key, seconds, expected, expected))
                for bad in (expected - 1, expected + 1, 24):
                    if bad != expected:
                        self.assertIsNotNone(check(key, seconds, expected, bad))
                        self.assertIsNotNone(check(key, seconds, bad, expected))
                        self.assertIsNotNone(check(key, seconds, bad, bad))
        for seconds in (0, 10800):
            self.assertIsNotNone(check("fishLarge", seconds, 3, 3))


if __name__ == "__main__":
    unittest.main()
