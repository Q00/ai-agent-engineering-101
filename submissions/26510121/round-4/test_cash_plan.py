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

    def test_nothing_is_bought_in_the_wind_down(self):
        catalog = [{"sku": "G000a", "name": "계란", "kind": "food", "list_price": 5500}]
        shops = [{"name": "own", "url": "https://own.invalid", "stock": {}}]
        ledger = [{"seq": i, "ts": assortment.NO_RESTOCK_AFTER - 5, "round": 4, "kind": "settle",
                   "data": {"sku": "G000a", "shop": shop, "grade": "B", "amount": 3300}}
                  for i, shop in enumerate(("east", "west", "east", "west", "east"))]
        self.assertEqual(assortment_plan(catalog=catalog, shops=shops, ledger=ledger, posts=[], own_shop="own",
                                         now=assortment.NO_RESTOCK_AFTER), [])

    def test_everything_sells_at_clearance_on_closing_day(self):
        market = Market("4", 0, 0, 10 ** 10, 100, 210, 4_000_000, 0, 0)
        row = {"sku": "G000a", "unit": "u", "grade": "B", "list_price": 5700, "cost": 3000, "expires_at": None,
               "cert": {"cert": {"supplied_at": direct_checkout.CLOSE_OUT_AFTER - 3600}}}
        with patch.object(direct_checkout.live, "market_price", return_value=None):
            before = list_anchor_price(row, 3000, market, direct_checkout.CLOSE_OUT_AFTER - 60)
            after = list_anchor_price(row, 3000, market, direct_checkout.CLOSE_OUT_AFTER)
        self.assertNotEqual(before[1], "clearance")
        self.assertEqual(after[1], "clearance")
        self.assertLess(after[0], before[0])


if __name__ == "__main__":
    unittest.main()
