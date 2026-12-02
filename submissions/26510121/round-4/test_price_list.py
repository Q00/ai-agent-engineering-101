import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest
from unittest.mock import MagicMock

from promotion_watch import choose_publication, operator_text
from shop.forum_outreach import BROADCAST_GAP, list_pairs, new_notice_offer
from shop.wholesale import WholesaleMarket


class Memory:
    def __init__(self, keys):
        self.keys = set(keys)

    def memory(self, epoch, source, now, age, limit=1):
        return [{"body": {}}] if source in self.keys else []


class PriceListTests(unittest.TestCase):
    def make(self, offers):
        kit = MagicMock()
        kit.name = "seochanit"
        market = WholesaleMarket(kit)
        units = [{"sku": sku} for sku in offers]
        market.inventory = lambda: {"units": units}
        market.public_offer = lambda args, store: offers[args["sku"]]
        return market

    def test_builds_a_verified_list_with_requested_items_first(self):
        offers = {
            "G08f8a849": {"action": "quote_available", "sku": "G08f8a849", "grade": "B", "price": 11305,
                          "name": "독도사랑 새청무 쌀 5kg / 26년산 햅쌀", "expires_at": None},
            "G159be1f8": {"action": "quote_available", "sku": "G159be1f8", "grade": "B", "price": 2497,
                          "name": "[반찬천국] 취나물", "expires_at": 4_102_444_000},
            "G0746760c": {"action": "no_matching_offer", "sku": "G0746760c"},
        }
        result = self.make(offers).price_list({"skus": ["G159be1f8"]}, None)
        self.assertEqual((result["action"], result["items"]), ("ready", 2))
        text = result["text"]
        self.assertTrue(text.startswith("[seochanit] 지금 재고: 취나물 G159be1f8 B등급 2,497 credits"))
        self.assertIn("독도사랑 새청무 쌀 5kg G08f8a849 B등급 11,305 credits", text)
        self.assertNotIn("G0746760c", text)                      # no verified price, not listed
        self.assertEqual(list_pairs(text), [("G159be1f8", 2497), ("G08f8a849", 11305)])

    def test_the_rest_follows_market_pace_and_skips_what_nobody_buys(self):
        from unittest.mock import patch
        def offer(sku):
            return {"action": "quote_available", "sku": sku, "grade": "B", "price": 1000, "name": "상품 " + sku[-1], "expires_at": None}
        offers = {sku: offer(sku) for sku in ("G0000000a", "G0000000b", "G0000000c", "G0000000d")}
        demand = {"G0000000a": {"sales_h": 0.5, "sales_24h": 9}, "G0000000b": {"sales_h": 3.0, "sales_24h": 60},
                  "G0000000c": {"sales_h": 0.0, "sales_24h": 0}, "G0000000d": {"sales_h": 1.0, "sales_24h": 20}}
        with patch("shop.wholesale.live.sku_demand", return_value=demand):
            text = self.make(offers).price_list({"skus": ["G0000000a"]}, None)["text"]
        order = [sku for sku, _ in list_pairs(text)]
        self.assertEqual(order, ["G0000000a", "G0000000b", "G0000000d"])      # requested, then by pace; c dropped

    def test_one_item_is_not_a_list(self):
        offers = {"G08f8a849": {"action": "quote_available", "sku": "G08f8a849", "grade": "B", "price": 11305,
                                "name": "쌀 5kg", "expires_at": None}}
        self.assertEqual(self.make(offers).price_list({}, None)["action"], "too_few_items")


class NoticeCheckTests(unittest.TestCase):
    TEXT = "[seochanit] 지금 재고: 취나물 G159be1f8 B등급 2,497 credits · 쌀 5kg G08f8a849 B등급 11,305 credits."

    def test_a_list_passes_only_when_every_price_was_just_verified(self):
        both = Memory({"public_offer:g159be1f8:2497", "public_offer:g08f8a849:11305"})
        self.assertTrue(new_notice_offer(both, self.TEXT, 1000))
        one = Memory({"public_offer:g159be1f8:2497"})
        self.assertFalse(new_notice_offer(one, self.TEXT, 1000))
        wrong = Memory({"public_offer:g159be1f8:2497", "public_offer:g08f8a849:9999"})
        self.assertFalse(new_notice_offer(wrong, self.TEXT, 1000))

    def test_single_item_notice_still_works(self):
        text = "seochanit 쌀 5kg G08f8a849 B등급 11,305 credits"
        self.assertTrue(new_notice_offer(Memory({"public_offer:g08f8a849:11305"}), text, 1000))


class CadenceTests(unittest.TestCase):
    def test_root_notices_every_six_minutes_ask_for_a_price_list(self):
        self.assertEqual(BROADCAST_GAP, 360)
        text = operator_text(5, focus=("G08f8a849",))
        self.assertIn("op=price_list", text)
        own = {"name": "seochanit", "stock": {"G08f8a849": 1}}
        old = [{"id": 1, "author": "seochanit", "role": "shop", "round": 4, "thread": None, "ts": 1000 - 400, "text": "x"}]
        kind, _ = choose_publication([], [], old, own, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "announcement")                  # 400 s after the last one: due again
        recent = [dict(old[0], ts=1000 - 200)]
        self.assertIsNone(choose_publication([], [], recent, own, 1000, None, None, ("G08f8a849",)))


if __name__ == "__main__":
    unittest.main()
