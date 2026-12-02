"""The sale path with every live feature switched on at once, on real SKU codes, from question to accepted checkout.

12/2 22:13-23:00 every checkout of a SKU with a market price failed: the unit tests ran with the live signals off, so
the new "market" price kind never met the checkout code that only knew "list" and "clearance". These tests run the
whole conversation with market prices, per-customer prices, demand, concerns, promises and the cover guard all live.
"""
import json
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
from base64 import urlsafe_b64encode
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import test_direct_checkout as base
from shop import live
from shop import negotiation_bridge as nb
from shop.negotiation_bridge import local_stock_a2a

TEA = "G0746760c"


def token(claims):
    return "h." + urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".s"


class LiveSalePathTests(base.DirectCheckoutTests):
    def live_on(self, *, customer=None, market=2617, cover=1.63):
        stack = ExitStack()
        values = {
            "market_price": lambda sku, grade: market if sku == TEA else None,
            "customer": lambda name: customer or {},
            "shop_price": lambda sku, shop: 3600 if (sku, shop) == (TEA, "lee-sungsoo") else None,
            "concerns": lambda: {"suspicion": 3, "confusion": 2},
            "sku_demand": lambda: {TEA: {"sales_h": 3.0, "unmet_h": 0.2, "sales_24h": 60}},
            "cover_days": lambda: cover,
            "preorders": lambda now=None: {},
            "remember_preorder": lambda sku, now: None,
            "record_decision": lambda row: None,
            "own_sold": lambda: {TEA: 3},
        }
        for name, value in values.items():
            stack.enter_context(patch.object(live, name, side_effect=value))
        stack.enter_context(patch.object(nb, "_category_of_sku", return_value="식품>음료"))
        stack.enter_context(patch.object(nb, "_catalog_sku_for", return_value="G0000tteok"))
        return stack

    def options(self):
        options = self.lost_customer_options()
        for row in options["inventory"]["units"]:
            if row["name"].startswith("동서"):
                row.update(sku=TEA, list_price=4580, grade="C")
        return options

    def ask(self, options, sign, task, text, history, customer="김기영-c77c"):
        return local_stock_a2a(dict(options, args={"task_id": task, "history": history, "text": text,
                                                   "claimed_from": customer}), sign)

    def test_the_tea_customer_gets_a_checkout_and_an_answer_for_everything_asked(self):
        options, sign = self.options(), Mock(side_effect=token)
        with self.live_on():
            first = self.ask(options, sign, "kim", "게시판에 올리신 동서 둥굴레차 50T 60g, 지금도 살 수 있나요? 남은 기한이랑 "
                             "결제서 금액도 확인 부탁해요. 김밥이나 떡볶이는 완제품 재고 있으면 그것도 알려주세요.", [])
            self.assertTrue(first["data"]["checkout_jwt"])
            self.assertIn("김밥·떡볶이는 지금 없습니다", first["reply"])
            self.assertNotIn("규격과 똑같은 상품은 없어", first["reply"])
            history = [{"them": "q"}, {"you": first["reply"], "data": first["data"]}]
            again = self.ask(options, sign, "kim", "동서 둥굴레차 C등급으로 살게요. 유효한 결제서 발행해 주세요.", history)
        self.assertEqual(again["data"]["checkout_jwt"], first["data"]["checkout_jwt"])

    def test_a_market_priced_offer_accepted_later_still_gets_its_checkout(self):
        options, sign = self.options(), Mock(side_effect=token)
        with self.live_on():
            held = self.ask(options, sign, "hold", "동서 둥굴레차 있나요? 결제서는 아직 발급하지 말아 주세요.", [])
            self.assertNotIn("checkout_jwt", held.get("data") or {})          # the offer only, no checkout yet
            history = [{"them": "q"}, {"you": held["reply"], "data": held.get("data")}]   # as the kit records it
            accepted = self.ask(options, sign, "hold", "이 가격으로 결제서 보내주세요.", history)
        self.assertTrue((accepted.get("data") or {}).get("checkout_jwt"), accepted)

    def test_a_known_household_is_priced_under_its_usual_shop(self):
        options, sign = self.options(), Mock(side_effect=token)
        info = {"cats": {"식품>음료": {"shop": "lee-sungsoo", "price": 2600, "sku": TEA}}, "needs": []}
        with self.live_on(customer=info):
            out = self.ask(options, sign, "known", "동서 둥굴레차 있나요? 결제서 주세요.", [])
        self.assertTrue(out["data"]["checkout_jwt"])
        self.assertIn("평소 이용하시는 가게보다", out["reply"])

    def test_a_fault_in_a_newer_feature_never_costs_the_sale(self):
        options, sign = self.options(), Mock(side_effect=token)
        with TemporaryDirectory() as folder, self.live_on(), \
                patch.object(nb, "A2A_ERRORS", Path(folder) / "a2a-errors.jsonl"), \
                patch.object(nb, "personal_cap", side_effect=RuntimeError("boom")):
            out = self.ask(options, sign, "fault", "동서 둥굴레차 있나요? 결제서 주세요.", [])
            logged = (Path(folder) / "a2a-errors.jsonl").read_text(encoding="utf-8")
        self.assertTrue(out["data"]["checkout_jwt"])
        self.assertIn("RuntimeError: boom", logged)

    def test_a_named_product_we_lack_is_never_answered_with_another(self):
        options, sign = self.options(), Mock(side_effect=token)
        with self.live_on():
            out = self.ask(options, sign, "mackerel", "노르웨이산 자반고등어나 집 반찬으로 먹을 생선 있나요? 결제서도 주세요.", [])
        self.assertNotIn("data", out)
        self.assertIn("자반고등어는 지금 재고가 없습니다", out["reply"])


def _shadow_test(self):
    """The model's reading is logged next to the answer; the answer itself is exactly what the rules give."""
    from shop import understanding
    options = self.options()
    text = "동서 둥굴레차 있나요? 김밥도 있으면 알려주세요. 결제서 주세요."
    reading = json.dumps({"items": [{"phrase": "둥굴레차", "kind": "product", "stock": 3},
                                    {"phrase": "김밥", "kind": "product", "stock": None}], "asks": []})
    with self.live_on():
        plain = self.ask(options, Mock(side_effect=token), "s1", text, [])
    self.tearDown()
    self.setUp()                                     # a fresh shelf: the first checkout reserved the only unit
    options = self.options()
    with TemporaryDirectory() as folder, self.live_on(),             patch.object(understanding, "SHADOW_LOG", Path(folder) / "shadow.jsonl"):
        shadowed = local_stock_a2a(dict(options, args={"task_id": "s1", "history": [], "text": text,
                                                        "claimed_from": "김기영-c77c"}),
                                   Mock(side_effect=token), complete=lambda prompt: reading)
        row = json.loads((Path(folder) / "shadow.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    self.assertEqual(shadowed["reply"], plain["reply"])
    self.assertEqual(row["rules"]["skus"], [TEA])
    self.assertEqual([i["sku"] for i in row["model"]["items"]], [TEA, None])
    self.assertTrue(row["diff"]["agree"])


LiveSalePathTests.test_shadow_reading_never_changes_the_answer = _shadow_test


for _name in [n for n in vars(base.DirectCheckoutTests) if n.startswith("test_")]:
    setattr(LiveSalePathTests, _name, None)          # inherited fixture tests are not repeated here


if __name__ == "__main__":
    unittest.main()
