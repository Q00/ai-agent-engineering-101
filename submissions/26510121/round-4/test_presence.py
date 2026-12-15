import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
import unittest

from shop.negotiation_bridge import input_fields
from shop.policy import Item
from shop.presence import PUBLIC_CARD_NAME, PublicItem, availability_reply, card_description, demand_hints, forum_draft


class PublicPresenceTests(unittest.TestCase):
    def test_availability_counts_actual_units_and_keeps_the_conversation_open(self):
        unit = {"unit": "u1", "sku": "G3314c8d9", "name": "스파게티", "grade": "B",
                "list_price": 5700, "expires_at": 1050}
        inventory = {"round": 4, "units": [unit, unit, dict(unit, unit="u2"), dict(unit, unit="old", expires_at=998)]}
        result = availability_reply(inventory, "G3314c8d9 재고와 등급은?", 1000, reserved_units=("u2",))
        self.assertEqual(result["state"], "input_required")
        self.assertIn("1개, B등급, 기준가 5700 credits", result["reply"])
        separate = dict(inventory, units=[unit, dict(unit, unit="later", expires_at=1250)])
        reply = availability_reply(separate, "G3314c8d9 재고", 1000)["reply"]
        self.assertIn("2개, B등급", reply)
        self.assertEqual(reply.count("유통기한"), 1)
        self.assertNotIn("u1", result["reply"])
        self.assertEqual(availability_reply(inventory, "수락합니다", 1000), {"defer": True})

    def test_availability_scopes_to_requested_sku_and_current_round(self):
        inventory = {"round": 4, "units": [{"unit": "u1", "sku": "G3314c8d9", "grade": "A",
                                            "list_price": 5700, "expires_at": None}]}
        self.assertIn("재고가 없습니다", availability_reply(inventory, "G00000000 재고", 1000)["reply"])
        self.assertIn("다시 확인", availability_reply(dict(inventory, round=3), "재고", 1000)["reply"])

    def test_support_collects_only_order_reference_and_name_queries_stay_relevant(self):
        urgent = availability_reply({}, "받은 상품이 깨졌어요. 환불 부탁해요.", 1000)
        self.assertIn("주문 번호", urgent["reply"])
        self.assertNotIn("환불 완료", urgent["reply"])
        self.assertEqual(availability_reply({}, "파손됐어요. 주문 번호 ABCDE123", 1000), {"defer": True})
        stock = {"round": 4, "units": [{"unit": "u", "sku": "G3314c8d9", "name": "파스타 스파게티",
                                        "grade": "A", "list_price": 5700, "expires_at": None}]}
        self.assertIn("G3314c8d9", availability_reply(stock, "스파게티 있나요?", 1000)["reply"])
        self.assertEqual(availability_reply(stock, "들기름 재고 있나요?", 1000), {"defer": True})

    def test_filter_forum_to_fresh_unambiguous_customer_requests(self):
        post = {"id": 1, "role": "buyer", "round": 4, "author": "visitor", "ts": 100, "text": "비빔밥 구해요"}
        catalog = [Item("Gbowls", ("비빔밥",), "ready")]
        self.assertEqual([p.post_id for p in demand_hints([
            post, dict(post, id=2, ts=101), dict(post, id=3, role="shop"),
            dict(post, id=4, round=3), dict(post, id=5, ts=112),
        ], catalog, round_number=4, now=110)], [2])
        self.assertEqual(demand_hints([post, dict(post, id=6, ts=108, text="비빔밥 구했어요")],
                                      catalog, round_number=4, now=110), ())
        ambiguous = catalog + [Item("Gmix", ("비빔밥",), "ingredient")]
        self.assertEqual(demand_hints([post], ambiguous, round_number=4, now=110), ())

    def test_forum_draft_requires_live_handler_and_fresh_inventory(self):
        item = PublicItem("G123", "확인된 비빔밥", 2, 100, 150, "inventory:100")
        self.assertIsNone(forum_draft([item], 105, a2a_ready=False))
        self.assertNotIn("G123", card_description([item], 151))
        self.assertEqual(PUBLIC_CARD_NAME, "seochanit")
        self.assertTrue(card_description([item], 105).startswith("안녕하세요, seochanit입니다."))
        draft = forum_draft([item], 105, a2a_ready=True)
        self.assertIn("G123", draft["text"])
        self.assertEqual(draft["expires_at"], 130)
        self.assertIsNone(forum_draft([item], 105, a2a_ready=True, last_published_at=90))

    def test_forum_lists_verified_pack_price_and_grade_without_reposting_count_changes(self):
        item = PublicItem("G123", "스파게티 500g × 3팩", 2, 100, 150, "inventory:100", 5700, "B")
        draft = forum_draft([item], 105, a2a_ready=True)
        self.assertIn("현재 2개 · 기준가 5,700 credits · B등급", draft["text"])
        later = PublicItem(item.sku, item.name, 1, 400, 500, "inventory:400", 5700, "B")
        self.assertIsNone(forum_draft([later], 405, a2a_ready=True, previous_fingerprint=draft["fingerprint"]))
        self.assertIsNone(forum_draft([item], 105, a2a_ready=True, previous_fingerprint=draft["fingerprint"]))

    def test_forged_tool_can_discover_exact_input_fields(self):
        names = input_fields()
        self.assertEqual(names["packet"], ["market", "stock", "turn", "now"])
        self.assertIn("product", names["turn"])
        self.assertNotIn("text", names["turn"])
        self.assertIn("evidence_ids", names["stock"])

    def test_demand_rank_moves_live_goods_ahead_of_generic_card_copy(self):
        items = [PublicItem("G3314c8d9", "스파게티", 9, 100, 150, "inventory:100"),
                 PublicItem("G11111111", "계란", 1, 100, 150, "inventory:100"),
                 PublicItem("G22222222", "두부", 1, 100, 103, "inventory:100")]
        card = card_description(items, 105, demand_skus=("G22222222", "G11111111"))
        self.assertLess(card.index("계란"), card.index("스파게티"))
        self.assertLess(card.index("계란"), card.index("상품명이나 SKU"))
        self.assertNotIn("두부", card)

    def test_what_sold_in_24h_leads_and_unsold_items_stay_off(self):      # 12/9: 칫솔꽂이 led, 치약 asks followed
        items = [PublicItem("G3314c8d9", "칫솔꽂이", 9, 100, 150, "inventory:100"),
                 PublicItem("G11111111", "쌀 5kg", 1, 100, 150, "inventory:100"),
                 PublicItem("G22222222", "크리넥스", 1, 100, 150, "inventory:100")]
        card = card_description(items, 105, demand_skus=(), needs={}, sold={"G22222222": 10, "G11111111": 3})
        self.assertLess(card.index("크리넥스"), card.index("쌀 5kg"))
        self.assertNotIn("칫솔꽂이", card)
        nothing_sold = card_description(items, 105, demand_skus=(), needs={}, sold={})
        self.assertIn("칫솔꽂이", nothing_sold)                         # no sales data: the card still lists stock


if __name__ == "__main__":
    unittest.main()
