import unittest
from unittest.mock import Mock, patch

from promotion_watch import restock_prompt
from shop.assortment import assortment_plan, assortment_quote_terms, fill_open_window


class AssortmentTests(unittest.TestCase):
    def test_cost_and_grade_are_checked_on_the_drawn_quote(self):
        candidate = {"sku": "G000a", "quantity": 1, "observed_at": 1000, "target_price": 3500,
                     "comparisons": {"B": {"grade": "B", "lowest": 3301, "sample": 3, "sellers": 2}}}
        unit = {"sku": "G000a", "unit": "unit-a", "grade": "B", "list_price": 5500, "cost": 2400, "expires_at": 24000}
        body = {"total": 2550, "goods": 2400, "units": [unit]}
        quote = {"status": 402, "body": body, "observed_at": 1010}
        inventory = {"round": 4, "balance": 4_000_000, "units": []}
        chain = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}
        calc = {"inventory": inventory, "chain": chain, "now": 1020}
        self.assertEqual(assortment_quote_terms(candidate, quote, **calc)["price"], 3300)
        low_stock = dict(inventory, units=[dict(unit, unit="unit-b"), dict(unit, unit="unit-c")])
        restock = dict(candidate, stock_target=3)
        self.assertIsNotNone(assortment_quote_terms(restock, quote, **dict(calc, inventory=low_stock)))
        stocked = dict(low_stock, units=[*low_stock["units"], dict(unit, unit="unit-d")])
        self.assertIsNone(assortment_quote_terms(restock, quote, **dict(calc, inventory=stocked)))
        self.assertIsNone(assortment_quote_terms(candidate, quote, previously_committed=39000, **calc))
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(body, total=4000)), **calc))
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(body, units=[dict(unit, grade="C")])), **calc))
        self.assertIsNone(assortment_quote_terms(candidate, dict(quote, body=dict(body, units=[dict(unit, expires_at=8000)])), **calc))

    def test_assortment_uses_distinct_household_needs_and_excludes_held_stock(self):
        names = {"G000a": "유정란 계란", "G000b": "특란 계란", "G000c": "총각김치", "G000d": "콩나물"}
        catalog = [{"sku": sku, "name": name, "kind": "food", "list_price": 5500} for sku, name in names.items()]
        shops = [{"name": shop, "url": f"https://{shop}.invalid", "stock": stock} for shop, stock in
                 (("own", {"G000d": 1}), ("east", {}), ("west", {}), ("south", {}))]
        ledger = [{"seq": index * 3 + i + 1, "ts": 995, "round": 4, "kind": "settle",
                   "data": {"sku": sku, "shop": shop, "grade": "B", "amount": 3300}}
                  for index, sku in enumerate(names) for i, shop in enumerate(("east", "west", "east"))]
        wanted = {"role": "buyer", "round": 4, "author": "customer", "ts": 997, "id": 31,
                  "text": "총각김치를 못 구했습니다."}
        plan = assortment_plan(catalog=catalog, shops=shops, ledger=ledger, posts=[wanted],
                               own_shop="own", now=1000)
        self.assertEqual([row["sku"] for row in plan], ["G000c", "G000a"])
        self.assertEqual(plan[0]["forum_requests"], 1)
        latest = [*ledger, {"seq": 20, "ts": 998, "round": 4, "kind": "settle",
                           "data": {"sku": "G000d", "shop": "south", "grade": "B", "amount": 3300}}]
        rival_only = assortment_plan(catalog=catalog, shops=shops, ledger=latest, posts=[wanted],
                                      own_shop="own", now=1000)
        self.assertNotIn("G000d", {row["sku"] for row in rival_only})
        latest.append({"seq": 21, "ts": 999, "round": 4, "kind": "settle",
                       "data": {"sku": "G000d", "shop": "https://own.invalid/", "grade": "B", "amount": 3300}})
        refilled = assortment_plan(catalog=catalog, shops=shops, ledger=latest, posts=[wanted],
                                   own_shop="own", now=1000)
        vegetables = next(row for row in refilled if row["sku"] == "G000d")
        self.assertEqual((vegetables["public_on_hand"], vegetables["stock_target"], vegetables["quantity"]), (1, 3, 1))

    def test_window_dispatch_requires_fresh_open_and_one_signal_per_window(self):
        window = {"round": 4, "now": 101, "opens_at": 100, "closes_at": 280, "open": True}
        self.assertIn("fill_assortment", restock_prompt(window, 0))
        self.assertIsNone(restock_prompt(window, 100))
        self.assertIsNone(restock_prompt(dict(window, open=False), 0))
        self.assertIsNone(restock_prompt(dict(window, now=251), 0))

    def test_window_fill_stops_after_uncertain_payment(self):
        window = {"round": 4, "now": 1010, "opens_at": 1000, "closes_at": 1180, "open": True}
        store = Mock()
        store.pending_operations.return_value = []
        quote = Mock(return_value={"status": 402, "body": {}})
        pay = Mock(return_value={"ok": False, "status": 503})
        callbacks = {"shop": "fixture", "window": lambda: window, "quote": quote, "pay": pay,
                     "inventory": lambda: {}, "chain": lambda: {"from_round": 4}}
        with patch("shop.assortment.time.time", return_value=1010), patch(
            "shop.assortment.assortment_quote_terms", return_value={"total": 1000}
        ):
            result = fill_open_window([{"sku": "G1", "quantity": 1}, {"sku": "G2", "quantity": 1}], store, **callbacks)
        self.assertEqual(result["action"], "payment_not_confirmed")
        quote.assert_called_once_with("G1", 1)
        pay.assert_called_once()
