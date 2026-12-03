"""12/3 cash plan: hold ~2 h of sales, never buy a unit that earns under 500, mark slow stock down sooner, and wind
down before the round closes on Tuesday 12/8 (stock left at the close is lost cash)."""
import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import unittest
from unittest.mock import patch

from shop import assortment, direct_checkout
from shop.assortment import assortment_plan, assortment_quote_terms
from shop.direct_checkout import list_anchor_price
from shop.policy import Market


class CashPlanTests(unittest.TestCase):
    def test_a_unit_that_earns_little_is_not_bought(self):
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": 1000, "target_price": 3500,
                     "grade_prices": {"B": 3325},
                     "comparisons": {"B": {"grade": "B", "lowest": 3000, "median": 3500, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "cost": 2850, "expires_at": 24000}
        quote = {"status": 402, "observed_at": 1010, "body": {"total": 2950, "goods": 2850, "units": [unit]}}
        order = {"inventory": {"round": 4, "balance": 4_000_000, "units": []}, "now": 1020,
                 "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        failure = {}
        self.assertIsNone(assortment_quote_terms(candidate, quote, diagnostic=failure, **order))
        self.assertEqual(failure["reason"], "thin_unit_profit")
        cheaper = dict(unit, cost=2000)
        terms = assortment_quote_terms(candidate, dict(quote, body={"total": 2100, "goods": 2000, "units": [cheaper]}),
                                       **order)
        self.assertIsNotNone(terms)


class BundleTests(unittest.TestCase):
    """The second product paid in the same conversation is 5% cheaper (10% for stock on the shelf 12 h or more)."""
    def test_bundle_lowers_the_price_more_for_slow_stock(self):
        market = Market("4", 0, 0, 10 ** 10, 100, 210, 4_000_000, 0, 0)
        row = {"sku": "G000a", "unit": "u", "grade": "B", "list_price": 10000, "cost": 4000, "expires_at": None,
               "cert": {"cert": {"supplied_at": 0}}}
        with patch.object(direct_checkout.live, "market_price", return_value=None):
            plain = list_anchor_price(row, 4000, market, 3600)[0]
            fresh = list_anchor_price(row, 4000, market, 3600, bundle=True)[0]
            slow_plain = list_anchor_price(row, 4000, market, 13 * 3600)[0]
            slow = list_anchor_price(row, 4000, market, 13 * 3600, bundle=True)[0]
        self.assertEqual(fresh, plain - plain * 500 // 10_000)
        self.assertEqual(slow, slow_plain - slow_plain * 1000 // 10_000)

    def test_bundle_applies_only_after_a_different_product_was_paid_here(self):
        import test_conversations_replay as replay
        from shop import negotiation_bridge as nb
        case = replay.ReplayTests("test_fruit_is_not_answered_with_kimchi")
        case.setUp()
        try:
            first, = case.talk("b", "동서 둥굴레차 50T 결제서 주세요.")
            self.assertFalse(nb.bought_here("b", "G08f8a849"))
            operation = case.store.stock_checkout_for_task("4", "b")[0]
            case.store.complete(operation, "market-ledger:9", 2000, replay.NOW + 1)
            self.assertTrue(nb.bought_here("b", "G08f8a849"))
            self.assertFalse(nb.bought_here("b", "G0746760c"))          # the same product again: no bundle
            second, = case.talk("b", "독도사랑 새청무 쌀 5kg도 결제서 주세요.")
            self.assertIn("함께 구매 할인", second["reply"])
        finally:
            case.doCleanups()



class UsualShopTests(unittest.TestCase):
    """A household's usual shop price (minus our edge) is what we charge it, up to list, not the lower market price;
    goods the wholesale catalog does not carry are never promised."""
    def test_priced_up_to_the_usual_shop(self):
        market = Market("4", 0, 0, 10 ** 10, 100, 210, 4_000_000, 0, 0)
        row = {"sku": "G000a", "unit": "u", "grade": "B", "list_price": 10000, "cost": 4000, "expires_at": None,
               "cert": {"cert": {"supplied_at": 0}}}
        with patch.object(direct_checkout.live, "market_price", return_value=7000):
            plain = list_anchor_price(row, 4000, market, 3600)[0]
            usual = list_anchor_price(row, 4000, market, 3600, usual=8500)[0]
            above_list = list_anchor_price(row, 4000, market, 3600, usual=12000)[0]
            stale = list_anchor_price(row, 4000, market, 13 * 3600, usual=8500)[0]
        self.assertLess(plain, 8500)
        self.assertEqual(usual, 8500)
        self.assertEqual(above_list, 9999)
        self.assertLess(stale, 8500)                                # stock we must move is not raised

    def test_goods_no_wholesaler_carries_are_not_promised(self):
        from shop import negotiation_bridge as nb
        with patch.object(nb, "_catalog_sku_for", side_effect=lambda w: "G1" if w == "계란" else None),                 patch.object(nb.live, "remember_preorder"), patch.object(nb, "remember_promise"):
            line = nb.promise_line(["계란", "세제"], "손님", 100)
        self.assertIn("계란은 다음 도매 창에서 들여놓고", line)
        self.assertIn("세제는 시장 도매에도 아직 없는 상품", line)



class RebalanceTests(unittest.TestCase):
    """12/3: stock that sat unsold is not bought again unless asked for; steady sellers (5+/day) keep 2."""
    def plan(self, own_sold, slow):
        catalog = [{"sku": "G000a", "name": "계란", "kind": "food", "list_price": 5500},
                   {"sku": "G000b", "name": "스파게티", "kind": "food", "list_price": 5500}]
        shops = [{"name": shop, "url": f"https://{shop}.invalid", "stock": {}} for shop in ("own", "east", "west")]
        ledger = [{"seq": i + 1, "ts": 995, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": shop, "grade": "B", "amount": 3300}}
                  for i, (sku, shop) in enumerate([(s, sh) for s in ("G000a", "G000b")
                                                   for sh in ("east", "west", "east", "west")])]
        with patch.object(assortment.live, "own_sold", return_value=own_sold),                 patch.object(assortment.live, "slow_skus", return_value=set(slow)):
            return {row["sku"]: row for row in assortment_plan(catalog=catalog, shops=shops, ledger=ledger, posts=[],
                                                                own_shop="own", now=1000)}

    def test_slow_stock_is_not_bought_again(self):
        plan = self.plan({"G000a": 6, "G000b": 1}, ["G000b"])
        self.assertNotIn("G000b", plan)
        self.assertEqual(plan["G000a"]["stock_target"], 2)          # a steady seller keeps two

    def test_a_staple_keeps_three(self):
        plan = self.plan({"G000a": 20}, [])
        self.assertEqual(plan["G000a"]["stock_target"], 3)


if __name__ == "__main__":
    unittest.main()
