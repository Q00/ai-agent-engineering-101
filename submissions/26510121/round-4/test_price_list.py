import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest
from unittest.mock import patch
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
        visible = text[:160]                                   # what the household's forum view shows (house/customer.py)
        self.assertTrue(visible.startswith("[seochanit] 지금 재고: 취나물 B 2,497원 · 쌀 5kg B 11,305원"))
        self.assertIn("첫 답에 결제서", visible)
        self.assertNotIn("G159be1f8", visible)                 # codes stay out of the visible part
        self.assertNotIn("G0746760c", text)                    # no verified price, not listed
        self.assertEqual(list_pairs(text), [("G159be1f8", 2497), ("G08f8a849", 11305)])   # forum_ops check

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
        self.assertEqual(BROADCAST_GAP, 300)
        text = operator_text(5, focus=("G08f8a849",))
        self.assertIn("op=price_list", text)
        own = {"name": "seochanit", "stock": {"G08f8a849": 1}}
        old = [{"id": 1, "author": "seochanit", "role": "shop", "round": 4, "thread": None, "ts": 1000 - 400, "text": "x"}]
        kind, _ = choose_publication([], [], old, own, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "announcement")                  # 400 s after the last one: due again
        recent = [dict(old[0], ts=1000 - 200)]
        self.assertIsNone(choose_publication([], [], recent, own, 1000, None, None, ("G08f8a849",)))



class LabelTests(unittest.TestCase):
    """12/3: forum labels "칫솔 5구"/"치약 5구" for a toothbrush holder and "휴지 13L" for a bin set brought customers
    looking for toothbrushes, toothpaste and tissues."""
    def test_labels_name_what_the_product_is(self):
        from shop.wholesale import short_label
        self.assertEqual(short_label("레토 무타공 칫솔꽂이 칫솔거치대 5구 칫솔걸이 치약 면도기"), "칫솔꽂이 5구")
        self.assertEqual(short_label("[모던하우스] WOW 원터치 플라스틱 휴지통세트 2P 13L + 8L"), "휴지통세트 13L")
        self.assertEqual(short_label("티드클린 얼라인 교정장치 세척전용 버블치약 100ml"), "교정장치용 버블치약 100ml")
        self.assertEqual(short_label("한계란 난각번호 1번 계란 무항생제 유정란 20구"), "계란 20구")
        self.assertEqual(short_label("크리넥스 3겹 데코&소프트 와이드 35mX24롤"), "휴지 24롤")



class ClearanceNoticeTests(unittest.TestCase):
    """12/3: stock a day or more on the shelf is listed in a clearance notice, oldest first."""
    def test_clearance_lists_old_stock_oldest_first(self):
        from shop.wholesale import notice_skus, NOTICE_MODES
        now = 1_000_000
        rows = [{"sku": "Gold", "cert": {"supplied_at": now - 200 * 3600}},
                {"sku": "Gmid", "cert": {"supplied_at": now - 40 * 3600}},
                {"sku": "Gnew", "cert": {"supplied_at": now - 2 * 3600}}]
        with patch("shop.wholesale.live.sku_demand", return_value={}),                 patch("shop.wholesale.live.own_sold", return_value={}):           # no demand data: oldest first
            self.assertEqual(notice_skus("clearance", rows, now), ["Gold", "Gmid"])
        self.assertIn("clearance", NOTICE_MODES)

    def test_clearance_leads_with_stale_stock_the_market_buys(self):
        """12/7: 늘보리·칫솔꽂이 (no market sales) led 80 notices a day; 총각김치 (4.5 market sales an hour) never ran."""
        from shop.wholesale import notice_skus
        now = 1_000_000
        rows = [{"sku": "Gbarley", "cert": {"supplied_at": now - 115 * 3600}},
                {"sku": "Gholder", "cert": {"supplied_at": now - 101 * 3600}},
                {"sku": "Gkimchi", "cert": {"supplied_at": now - 96 * 3600}},
                {"sku": "Gyogurt", "cert": {"supplied_at": now - 39 * 3600}},
                {"sku": "Gfresh", "cert": {"supplied_at": now - 2 * 3600}}]
        demand = {"Gkimchi": {"sales_h": 4.494, "sales_24h": 101}, "Gyogurt": {"sales_h": 0.924, "sales_24h": 22},
                  "Gbarley": {"sales_h": 0.343, "sales_24h": 3}, "Gholder": {"sales_h": 0.0}, "Gfresh": {"sales_h": 9.0}}
        with patch("shop.wholesale.live.sku_demand", return_value=demand),                 patch("shop.wholesale.live.own_sold", return_value={}):
            self.assertEqual(notice_skus("clearance", rows, now), ["Gkimchi", "Gyogurt", "Gbarley"])
        # what still sells to us goes after what we sold none of, whatever the market's pace
        with patch("shop.wholesale.live.sku_demand", return_value=demand),                 patch("shop.wholesale.live.own_sold", return_value={"Gkimchi": 1}):
            self.assertEqual(notice_skus("clearance", rows, now), ["Gyogurt", "Gkimchi", "Gbarley"])


if __name__ == "__main__":
    unittest.main()


class MarketPriceTests(unittest.TestCase):
    """12/2: 둥굴레차 B sold at 3,206 where it trades at 2,617; 크리넥스 A sat 17% under the market."""
    def price(self, median, *, list_price=4580, cost=1500, age=3600, expires=80 * 3600):
        from unittest.mock import patch
        from shop import direct_checkout as dc
        from shop.policy import Market
        now = 1_000_000
        row = {"sku": "G0746760c", "grade": "B", "list_price": list_price, "expires_at": now + expires,
               "cert": {"supplied_at": now - age}}
        market = Market("4", now, now + 15, now + 180, 100, 105, 5_000_000, 0, 0)
        with patch.object(dc.live, "market_price", return_value=median):
            return dc.list_anchor_price(row, cost, market, now)

    def test_dearer_than_the_market_comes_down_cheaper_goes_up(self):
        self.assertEqual(self.price(2617), (2564, "market"))                     # 2% under the median
        price, rule = self.price(4000, list_price=4580)
        self.assertEqual(rule, "market")
        self.assertLessEqual(price, 4580 * 8000 // 10000)                        # never above the list cap
        self.assertEqual(self.price(None)[1], "list")                            # no market: the list rule

    def test_stock_we_must_move_only_goes_lower(self):
        self.assertEqual(self.price(4000, age=20 * 3600)[1], "list")            # stale (12-30 h): no raise
        self.assertEqual(self.price(2617, age=20 * 3600), (2564, "market"))

    def test_never_below_cost_and_fees(self):
        price, _ = self.price(1200, cost=1500)
        self.assertGreater(price, 1500)


class NoticeModeTests(unittest.TestCase):
    def test_formats_pick_their_items_and_rotate(self):
        from unittest.mock import patch
        from promotion_watch import NOTICE_ROTATION, operator_text
        from shop.wholesale import notice_skus
        now = 1_000_000
        rows = [{"sku": "Gnew00001", "cert": {"supplied_at": now - 600}, "expires_at": now + 90 * 3600},
                {"sku": "Gdue00001", "cert": {"supplied_at": now - 10 * 3600}, "expires_at": now + 5 * 3600},
                {"sku": "Gold00001", "cert": {"supplied_at": now - 30 * 3600}, "expires_at": None}]
        self.assertEqual(notice_skus("new", rows, now), ["Gnew00001"])
        self.assertEqual(notice_skus("deal", rows, now), ["Gdue00001", "Gold00001"])
        with patch("shop.wholesale.live.own_sold", return_value={"Gold00001": 1, "Gnew00001": 4, "Gzzz": 9}):
            self.assertEqual(notice_skus("popular", rows, now), ["Gnew00001", "Gold00001"])
        modes = {operator_text(slot, focus=("G1",)).split("mode=")[1].split("를")[0] for slot in range(len(NOTICE_ROTATION))}
        self.assertEqual(modes, set(NOTICE_ROTATION))
