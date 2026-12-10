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

    @staticmethod
    def plan_at(now, ours=False):
        """A fast SKU at rival shops (test_assortment's days-of-cover fixture); with ours, we sold it 10 s ago."""
        sku = "G00000041"
        catalog = [{"sku": sku, "name": "계란 20구", "kind": "food", "list_price": 9000, "shelf_hours": 96}]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": i, "ts": now - 10, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": ("east", "west")[i % 2], "grade": "B", "amount": 6500}}
                  for i in range(1, 6)]
        if ours:
            ledger.append({"seq": 9, "ts": now - 10, "round": 4, "kind": "settle",
                           "data": {"sku": sku, "shop": "https://own.invalid", "grade": "B", "amount": 6500}})
        with patch("shop.assortment.live.cover_days", return_value=0.4), \
                patch("shop.assortment.live.market_share", return_value=0.05):
            return assortment_plan(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=now)

    def test_after_the_new_sku_cutoff_only_what_we_sold_in_8h_is_bought(self):
        before = assortment.NO_NEW_SKU_AFTER - 60
        self.assertTrue(self.plan_at(before))                           # a new SKU still qualifies before 19:00
        self.assertEqual(self.plan_at(assortment.NO_NEW_SKU_AFTER), [])
        self.assertTrue(self.plan_at(assortment.NO_NEW_SKU_AFTER, ours=True))

    def test_a_sku_we_sold_twice_in_24h_stays_in_the_wind_down(self):
        cutoff = assortment.NO_NEW_SKU_AFTER                            # not sold in 8 h: only the 24 h count decides
        with patch("shop.assortment.live.own_sold", return_value={"G00000041": 2}):
            self.assertTrue(self.plan_at(cutoff))
        with patch("shop.assortment.live.own_sold", return_value={"G00000041": 1}):
            self.assertEqual(self.plan_at(cutoff), [])

    def test_nothing_is_bought_in_the_wind_down(self):
        with patch("shop.assortment.live.own_sold", return_value={"G00000041": 9}):
            self.assertEqual(self.plan_at(assortment.LATE_RESTOCK_UNTIL, ours=True), [])
            self.assertEqual(self.plan_at(assortment.LATE_RESTOCK_UNTIL + 3600, ours=True), [])

    @patch("shop.assortment.LATE_RESTOCK_UNTIL", assortment.NO_RESTOCK_AFTER + 10 * 3600)   # shut since 12/8
    def test_the_late_window_brings_back_only_a_top_seller_one_unit(self):
        now = assortment.NO_RESTOCK_AFTER + 3600
        with patch("shop.assortment.live.own_sold", return_value={"G00000041": 3}):
            plan = self.plan_at(now, ours=True)
        self.assertEqual([(row["sku"], row["stock_target"]) for row in plan], [("G00000041", 1)])
        with patch("shop.assortment.live.own_sold", return_value={"G00000041": 2}):
            self.assertEqual(self.plan_at(now, ours=True), [])            # sold twice: not a top seller

    def test_a_thin_shelf_takes_extra_proven_sellers_only(self):
        """12/8: 12 units after the wind-down; up to 3 more SKUs a window, all sold by us in 24 h, none new."""
        now = 1_000_000
        names = ["계란 20구", "두부 300g", "고등어 1손", "시금치 1kg", "총각김치 2kg", "햅쌀 5kg", "생수 2L", "사과 2kg",
                 "취나물", "부추 1kg", "두유 24팩"]
        skus = [f"G0000{i:04d}" for i in range(len(names))]
        catalog = [{"sku": s, "name": n, "kind": "food", "list_price": 9000, "shelf_hours": 96} for s, n in zip(skus, names)]
        shops = [{"name": n, "url": f"https://{n}.invalid", "stock": {}} for n in ("own", "east", "west")]
        ledger = [{"seq": 100 * k + i, "ts": now - 10, "round": 4, "kind": "settle",
                   "data": {"sku": s, "shop": ("east", "west")[i % 2], "grade": "B", "amount": 6500}}
                  for k, s in enumerate(skus) for i in range(4)]
        proven = set(skus[:9])
        with patch("shop.assortment.live.cover_days", return_value=0.4),                 patch("shop.assortment.live.market_share", return_value=0.05),                 patch("shop.assortment.live.own_sold", return_value={s: 2 for s in proven}):
            plan = assortment_plan(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own", now=now)
            full = assortment_plan(catalog=catalog, shops=[dict(shops[0], stock={"G99999999": 30}), *shops[1:]],
                                   ledger=ledger, posts=[], own_shop="own", now=now)
        extra = [row for row in plan if row.get("rebuild")]
        self.assertTrue(1 <= len(extra) <= assortment.REBUILD_EXTRA)
        self.assertTrue(all(row["sku"] in proven for row in extra))
        self.assertLessEqual(len(plan), 5 + assortment.REBUILD_EXTRA)
        self.assertFalse(any(row.get("rebuild") for row in full))          # a full shelf: the usual 5

    def test_rebuild_slots_stop_at_30k_spent_in_the_window(self):
        from shop.assortment import assortment_quote_terms
        now = 1_000_000
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": now, "target_price": 3500, "proven": True,
                     "rebuild": True,
                     "comparisons": {"B": {"grade": "B", "lowest": 3301, "median": 3500, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "expires_at": now + 30 * 3600,
                "cost": 2000}
        calc = {"inventory": {"round": 4, "balance": 5_000_000, "units": []}, "now": now,
                "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        quote = {"status": 402, "observed_at": now, "body": {"total": 2100, "goods": 2000, "units": [unit]}}
        self.assertIsNotNone(assortment_quote_terms(candidate, quote, previously_committed=20_000, **calc))
        diagnostic = {}
        self.assertIsNone(assortment_quote_terms(candidate, quote, previously_committed=29_000,
                                                 diagnostic=diagnostic, **calc))
        self.assertEqual(diagnostic["reason"], "rebuild_window_cap")
        self.assertIsNotNone(assortment_quote_terms(dict(candidate, rebuild=False), quote,
                                                    previously_committed=29_000, **calc))   # the usual slots: 50k

    def test_a_staple_with_a_target_of_five_is_bought_up_to_five(self):     # 12/10 계란: 17 refusals in 18 h
        from shop.assortment import assortment_quote_terms
        now = 1_000_000
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": now, "target_price": 3500, "proven": True,
                     "stock_target": 5,
                     "comparisons": {"B": {"grade": "B", "lowest": 3301, "median": 3500, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "expires_at": now + 30 * 3600,
                "cost": 2000}
        held = lambda n: [{"sku": "G000a", "unit": f"held-{i}", "grade": "B"} for i in range(n)]
        calc = lambda n: {"inventory": {"round": 4, "balance": 5_000_000, "units": held(n)}, "now": now,
                          "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        quote = {"status": 402, "observed_at": now, "body": {"total": 2100, "goods": 2000, "units": [unit]}}
        self.assertIsNotNone(assortment_quote_terms(candidate, quote, **calc(3)))
        diagnostic = {}
        self.assertIsNone(assortment_quote_terms(candidate, quote, diagnostic=diagnostic, **calc(5)))
        self.assertEqual(diagnostic["reason"], "stock_target_met")
        diagnostic = {}
        self.assertIsNone(assortment_quote_terms(dict(candidate, stock_target=7), quote, diagnostic=diagnostic, **calc(0)))
        self.assertEqual(diagnostic["reason"], "stock_target_unverified")      # past HOLD_MAX

    def test_a_staple_plans_for_fast_hold_units(self):
        defaults = assortment.live.KNOB_DEFAULTS
        with patch.object(assortment.live, "knob", side_effect=lambda name: 5 if name == "fast_hold_units"
                          else defaults[name]):
            plan = RebalanceTests.plan(self, {"G000a": 20}, [])
        self.assertEqual(plan["G000a"]["stock_target"], 5)

    def test_the_late_window_pays_at_most_3000_a_unit(self):
        from shop.assortment import assortment_quote_terms
        now = assortment.NO_RESTOCK_AFTER + 3600
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": now, "target_price": 3500, "proven": True,
                     "comparisons": {"B": {"grade": "B", "lowest": 3301, "median": 3500, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "expires_at": now + 30 * 3600}
        calc = {"inventory": {"round": 4, "balance": 4_000_000, "units": []}, "now": now,
                "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        quote = lambda total: {"status": 402, "observed_at": now, "body": {
            "total": total, "goods": total - 100, "units": [dict(unit, cost=total - 100)]}}
        self.assertIsNotNone(assortment_quote_terms(candidate, quote(2100), **calc))
        diagnostic = {}
        self.assertIsNone(assortment_quote_terms(candidate, quote(3100), diagnostic=diagnostic, **calc))
        self.assertEqual(diagnostic["reason"], "late_restock_cost")

    def test_the_shelf_is_marked_down_in_two_steps_before_the_close(self):
        market = Market("4", 0, 0, 10 ** 10, 100, 210, 4_000_000, 0, 0)
        row = {"sku": "G000a", "unit": "u", "grade": "B", "list_price": 10000, "cost": 4000, "expires_at": None,
               "cert": {"cert": {"supplied_at": direct_checkout.CLOSE_MARKDOWN_AFTER - 3600}}}
        with patch.object(direct_checkout.live, "market_price", return_value=None):
            normal = list_anchor_price(row, 4000, market, direct_checkout.CLOSE_MARKDOWN_AFTER - 60)
            marked = list_anchor_price(row, 4000, market, direct_checkout.CLOSE_MARKDOWN_AFTER)
            out = list_anchor_price(row, 4000, market, direct_checkout.CLOSE_OUT_AFTER)
        self.assertLess(marked[0], normal[0])
        self.assertNotEqual(marked[1], "clearance")
        self.assertEqual(out[1], "clearance")
        self.assertLess(out[0], marked[0])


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
        with patch.object(nb, "_catalog_sku_for", side_effect=lambda w: "G1" if w == "계란" else None), patch("shop.assortment.will_restock", return_value=True),                 patch.object(nb.live, "remember_preorder"), patch.object(nb, "remember_promise"):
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



class MarketFloorTests(unittest.TestCase):
    """12/9: 탈취제 sold once market-wide in 24 h and came in at 15.5k; an item we have not sold needs 10 market sales."""
    plan = RebalanceTests.plan

    def run_plan(self, market_24h):
        demand = {"G000a": {"sales_h": 2, "unmet_h": 0, "sales_24h": 48},
                  "G000b": {"sales_h": 0.1, "unmet_h": 0, "sales_24h": market_24h}}
        with patch.object(assortment.live, "sku_demand", return_value=demand):
            return self.plan({"G000a": 6}, [])

    def test_a_slow_market_item_we_never_sold_is_not_bought(self):
        plan = self.run_plan(3)
        self.assertNotIn("G000b", plan)
        self.assertIn("G000a", plan)                                     # our own seller is not held to the floor

    def test_a_market_seller_still_comes_in(self):
        self.assertIn("G000b", self.run_plan(20))


class ForecastRebuyTests(unittest.TestCase):
    """A slow SKU has no standing intent to buy; the household forecast brings it back when a buyer is likely."""
    plan = RebalanceTests.plan

    def run_plan(self, forecast):
        with patch.object(assortment.live, "sku_forecast", side_effect=lambda sku: forecast.get(sku, {})):
            return self.plan({"G000a": 6, "G000b": 1}, ["G000b"])

    def test_no_forecast_no_rebuy(self):
        self.assertNotIn("G000b", self.run_plan({}))

    def test_a_likely_named_household_brings_it_back(self):
        plan = self.run_plan({"G000b": {"expected": 0.3, "confident": 0.3, "top": [["손님", 0.3]]}})
        self.assertIn("G000b", plan)
        self.assertEqual(plan["G000b"]["stock_target"], 1)
        self.assertTrue(plan["G000b"]["forecast_rebuy"])

    def test_enough_expected_buyers_bring_it_back(self):
        self.assertIn("G000b", self.run_plan({"G000b": {"expected": 0.9, "confident": 0.1, "top": []}}))
        self.assertNotIn("G000b", self.run_plan({"G000b": {"expected": 0.2, "confident": 0.1, "top": []}}))

    def test_sku_forecast_names_households(self):
        from shop import buyer_model
        catalog = [{"sku": "G1", "name": "부추 1kg", "category": "식품>채소"}, {"sku": "G2", "name": "시금치", "category": "식품>채소"}]
        settles = [(t * 3600, "ours" if i % 2 else "other", "G1", 5000, "손님A") for i, t in enumerate(range(0, 40, 8))]
        out = buyer_model.sku_forecast(settles, catalog, 41 * 3600, {"ours"})
        self.assertIn("G1", out)
        self.assertEqual(out["G1"]["top"][0][0], "손님A")
        self.assertGreater(out["G1"]["expected"], 0)


if __name__ == "__main__":
    unittest.main()
