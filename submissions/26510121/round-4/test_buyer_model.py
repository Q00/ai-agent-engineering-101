import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected results
import unittest
from unittest.mock import patch

from promotion_watch import choose_publication
from shop import buyer_model, demand
from shop.assortment import assortment_plan
from shop.forum_outreach import forum_reply_prompt, quoted_rival_price, select_forum_reply

H = 3600
CATALOG = [{"sku": "G1", "name": "무첨가 액체세탁세제 3L", "category": "생활용품>세제"},
           {"sku": "G2", "name": "레토 칫솔꽂이 5구", "category": "생활용품>욕실"},
           {"sku": "G3", "name": "국산 콩 두부 300g", "category": "식품>두부"},
           {"sku": "G4", "name": "순두부 350g", "category": "식품>두부"}]


def post(ident, text, ts, *, role="buyer", thread=None, author="손님"):
    return {"id": ident, "text": text, "ts": ts, "role": role, "thread": thread, "author": author, "round": 4}


class UnmetTests(unittest.TestCase):
    def test_not_found_posts_become_asks_spread_by_sales(self):
        now = 100 * H
        posts = [post(1, "세탁세제랑 칫솔 찾았는데 다 없다네요", now - H),
                 post(2, "두부 찾았는데 재고가 없대요", now - 2 * H),
                 post(3, "두부 샀어요 좋네요", now - H),                         # found: not unmet
                 post(4, "세탁세제 없다네요", now - H, thread=1),                 # a reply: counted with its root only
                 post(5, "세탁세제 없다네요", now - 30 * H)]                      # too old
        words, skus = buyer_model.unmet_asks(posts, CATALOG, {"G3": 3, "G4": 0}, now)
        self.assertEqual(words, {"세제": 1, "칫솔": 1, "두부": 1})        # 세탁세제 counts as its group head
        self.assertEqual(skus["G1"], 1)
        self.assertNotIn("G2", skus)                                           # a toothbrush holder is not a toothbrush
        self.assertAlmostEqual(skus["G3"], 4 / 5)                              # weights: sales + 1
        self.assertAlmostEqual(skus["G4"], 1 / 5)


class HouseholdTests(unittest.TestCase):
    def test_regular_buyers_are_due_and_lapsed_ones_fade(self):
        now = 200 * H
        settles = []
        for k in range(5):                                       # every 4 h, last one 4 h ago: due
            settles.append((now - (4 + 4 * k) * H, "east", "G3", 3000, "regular"))
        for k in range(3):                                       # every 4 h, but gone for 40 h
            settles.append((now - (40 + 4 * k) * H, "east", "G3", 3000, "lapsed"))
        result = buyer_model.households(settles, CATALOG, now)
        by = {p["buyer"]: p for p in result["people"]}
        self.assertGreater(by["regular"]["p"], 0.3)
        self.assertLess(by["lapsed"]["p"], 0.01)
        self.assertAlmostEqual(result["due"]["식품>두부"], by["regular"]["p"] + by["lapsed"]["p"], places=2)

    def test_lift_compares_the_model_with_itself_and_scores_against_naive(self):
        history = [{"a": 2.0, "b": 1.0}] * 6
        self.assertEqual(buyer_model.relative_lift({"a": 3.0, "b": 0.2}, history), {"a": 1.5, "b": 0.6})
        self.assertEqual(buyer_model.relative_lift({"a": 3.0}, history[:2]), {})
        self.assertEqual(buyer_model.score_households({"a": 2}, {"a": 0}, {"a": 2}),
                         {"mae": 0.0, "naive_mae": 2.0, "n": 1})


class CategoryFactorTests(unittest.TestCase):
    def test_categories_get_their_own_time_of_day_effect(self):
        buckets = []
        for i in range(60):
            part = "아침" if i % 2 else "저녁"
            sales = {"빵": 6 if part == "아침" else 1, "고기": 1 if part == "아침" else 6}
            buckets.append({"context": {"part": part}, "sales": sales})
        model = demand.fit(buckets)
        morning = demand.predict(model, {"part": "아침"})
        self.assertGreater(morning["빵"]["lift"], 1.2)
        self.assertLess(morning["고기"]["lift"], 0.8)
        shared = demand.predict(model, {"part": "아침"}, shared_only=True)
        self.assertEqual(shared["빵"]["lift"], shared["고기"]["lift"])


class UseTests(unittest.TestCase):
    def test_restock_takes_a_sku_households_cannot_find(self):
        catalog = [{"sku": "G00000051", "name": "액체세탁세제 3L", "kind": "goods", "list_price": 15000,
                    "shelf_hours": None, "category": "생활용품>세제"}]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": 1, "ts": 990, "round": 4, "kind": "settle",
                   "data": {"sku": "G00000051", "shop": "east", "grade": "A", "amount": 11000}}]
        args = dict(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=1000)
        self.assertEqual(assortment_plan(**args), [])
        # 12/9: unserved asks alone no longer bring in a SKU the market sells under 10 a day (MARKET_MIN_SALES_24H);
        # 치약·칫솔 asks were counted as unmet demand for 칫솔꽂이 (0 sold market-wide)
        few = {"G00000051": {"sales_h": 0.2, "unmet_h": 2.0, "sales_24h": 5}}
        with patch("shop.assortment.live.sku_demand", return_value=few), \
                patch("shop.assortment.live.cover_days", return_value=1.2):
            self.assertEqual(assortment_plan(**args), [])
        model = {"G00000051": {"sales_h": 0.5, "unmet_h": 2.0, "sales_24h": 12}}
        with patch("shop.assortment.live.sku_demand", return_value=model), \
                patch("shop.assortment.live.cover_days", return_value=1.2):
            plan = assortment_plan(**args)
        self.assertEqual([row["sku"] for row in plan], ["G00000051"])
        self.assertEqual(plan[0]["unmet_h"], 2.0)
        thin = {"G00000051": {"sales_h": 0.0, "unmet_h": 2.0, "sales_24h": 1}}   # a name match nobody buys
        with patch("shop.assortment.live.sku_demand", return_value=thin):
            self.assertEqual(assortment_plan(**args), [])

    def test_a_quoted_rival_price_is_undercut_and_said(self):
        self.assertEqual(quoted_rival_price("lee-sungsoo에서 4,290크레딧이라네요"), 4290)
        self.assertIsNone(quoted_rival_price("B등급 13,000 credits 이하"))
        self.assertIsNone(quoted_rival_price("쌀 4,290크레딧, 계란 6,100크레딧"))      # which one? do not guess
        catalog = [{"sku": "G08f8a849", "name": "청산 햅쌀 5kg"}]
        buyer = post(12, "다른 가게에서 쌀 5kg 15,000크레딧이래요. 구해요", 990)
        reply = select_forum_reply([buyer], [], catalog, {"G08f8a849": 1}, shop="seochanit", now=1000)
        self.assertEqual((reply.competitor, reply.budget), (15000, 14700))
        self.assertIn("15,000 credits보다 저렴하게", forum_reply_prompt(reply, "seochanit"))

    def test_a_due_root_post_takes_the_slot_from_an_unaddressed_reply(self):
        catalog = [{"sku": "G08f8a849", "name": "청산 햅쌀 5kg"}]
        own = {"name": "seochanit", "stock": {"G08f8a849": 1}}
        buyer = post(12, "쌀 5kg 구해요", 990)
        kind, _ = choose_publication(catalog, [buyer], [], own, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "announcement")
        mention = post(13, "seochanit 쌀 5kg 있나요? 구해요", 995)
        kind, _ = choose_publication(catalog, [mention], [], own, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "reply:13")


if __name__ == "__main__":
    unittest.main()
