import unittest

from shop.negotiation_bridge import input_fields
from shop.policy import Item
from shop.presence import PublicItem, card_description, demand_hints, forum_draft


class PublicPresenceTests(unittest.TestCase):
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
        draft = forum_draft([item], 105, a2a_ready=True)
        self.assertIn("G123", draft["text"])
        self.assertEqual(draft["expires_at"], 130)
        self.assertIsNone(forum_draft([item], 105, a2a_ready=True, last_published_at=90))
        self.assertIsNone(forum_draft([item], 105, a2a_ready=True, previous_fingerprint=draft["fingerprint"]))

    def test_forged_tool_can_discover_exact_input_fields(self):
        names = input_fields()
        self.assertEqual(names["packet"], ["market", "stock", "turn", "now"])
        self.assertIn("product", names["turn"])
        self.assertNotIn("text", names["turn"])
        self.assertIn("evidence_ids", names["stock"])


if __name__ == "__main__":
    unittest.main()
