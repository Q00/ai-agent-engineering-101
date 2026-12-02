import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
"""Offline regression checks. No market, wallet or model calls."""

import concurrent.futures
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest

from shop.controller import Inquiry, advise
from shop.evaluate import Pair, assess
from shop.policy import Item, Lot, Market, Supply, choose_supply
from shop.store import Conflict, Store


class ShopTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.store = Store(Path(scratch.name) / "state.sqlite")
        self.store.initialize()
        self.market = Market("rule-a", 100, 160, 200, 100, 210, 10_000, 1_000, 1_000)

    def proposal(self, *, market=None, stock_at=105, stock_until=140, budget=3_000, lots=None,
                 hold_values=None):
        request = Inquiry("ask-1", "바로 먹을 비빔밥", "quick-meal", 1, budget, 125, "ready")
        return advise(
            self.store, request, market or self.market, 110,
            catalog=(Item("ready-bowl", ("비빔밥",), "ready"), Item("sauce", ("비빔밥",), "ingredient")),
            lots=(Lot("old", "ready-bowl", 120, "A"), Lot("fresh", "ready-bowl", 155, "A"))
            if lots is None else lots,
            prices={"ready-bowl": 3_000}, hold_values=hold_values or {}, evidence_ids=("inventory-1", "chain-1"),
            policy_version="base", stock_observed_at=stock_at, stock_valid_until=stock_until,
        )

    def test_catalog_price_expiry_and_opportunity_cost(self):
        proposal = self.proposal()
        self.assertEqual((proposal["sku"], proposal["units"], proposal["price"]),
                         ("ready-bowl", ("fresh",), 3_000))
        self.assertEqual(self.proposal(budget=2_549)["status"], "hold")
        self.assertEqual(self.proposal(hold_values={"fresh": 2_800})["status"], "hold")
        self.assertEqual(self.proposal(budget=None)["reason"], "budget")

    def test_stale_rules_and_conflicting_inventory(self):
        self.assertEqual(self.proposal(stock_until=110)["status"], "refresh")
        self.assertEqual(self.proposal(stock_at=111)["status"], "refresh")
        self.assertEqual(self.proposal(market=replace(self.market, valid_until=109))["status"], "refresh")
        lots = [Lot("u", "ready-bowl", 130, "A"), Lot("u", "ready-bowl", 131, "A")]
        self.assertEqual(self.proposal(lots=lots)["reason"], "inconsistent_inventory")

    def test_each_checkout_uses_its_own_round4_fee_and_reservation(self):
        market = self.market
        self.assertEqual(market.net_sale(5_001), 4_741)
        request = Inquiry("two", "비빔밥", "quick-meal", 2, 10_002, 125, "ready")
        sale = advise(
            self.store, request, market, 110,
            catalog=(Item("bowl", ("비빔밥",), "ready"),),
            lots=(Lot("one", "bowl", 155, "A"), Lot("two", "bowl", 155, "A")),
            prices={"bowl": 10_002}, hold_values={}, evidence_ids=("inventory",),
            policy_version="base", stock_observed_at=105, stock_valid_until=140,
        )
        self.assertEqual(sale["checkouts"], [
            {"unit": "one", "price": 5_001}, {"unit": "two", "price": 5_001},
        ])
        self.assertEqual(sale["expected_cash_delta"], "4741")
        with self.assertRaises(ValueError):
            self.store.open_operation("bundle", "rule-a", "sale", "shop", "two", 140, 110, sale["units"])

    def test_memory_available_at_decision_time_and_replay(self):
        self.assertTrue(self.store.observe("a", "ledger", "event", 90, 110, {"status": "settled"}))
        self.assertFalse(self.store.observe("a", "ledger", "event", 90, 115, {"status": "settled"}))
        self.assertEqual(self.store.memory("a", "ledger", 109, 30), [])
        self.assertEqual(self.store.memory("a", "ledger", 110, 20)[0]["ref"], "event")
        self.assertEqual(self.store.memory("a", "ledger", 110, 19), [])
        with self.assertRaises(Conflict):
            self.store.observe("a", "ledger", "event", 90, 115, {"status": "broken"})

    def test_locked_database_defers_a_sale_without_creating_an_operation(self):
        with self.store.connection() as db:
            db.execute("BEGIN EXCLUSIVE")
            self.assertEqual(self.proposal()["reason"], "store_busy")
        self.assertEqual(self.store.summary("rule-a")["operations"], {})

    def test_reservation_race_has_one_winner(self):
        barrier = threading.Barrier(2, timeout=3)

        def reserve(index):
            barrier.wait()
            try:
                return self.store.open_operation(f"op{index}", "rule-a", "sale", "shop", f"req{index}",
                                                 140, 110, ("fresh",))
            except Conflict:
                return "conflict"

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            self.assertCountEqual(executor.map(reserve, (1, 2)), ("reserved", "conflict"))
        self.assertEqual(self.proposal()["status"], "hold")

    def test_restart_reconciles_uncertain_payment_without_resend(self):
        self.store.open_operation("s", "rule-a", "supply", "wallet", "quote-1", 120, 110)
        self.assertTrue(self.store.pending("s", 111))
        reopened = Store(self.store.path)
        reopened.initialize()
        self.assertEqual(reopened.pending_operations()[0]["request_ref"], "quote-1")
        self.assertFalse(reopened.pending("s", 250))
        self.assertEqual(reopened.expire_unsigned(250), 0)
        with self.assertRaises(Conflict):
            reopened.release("s")
        with self.assertRaises(Conflict):
            reopened.open_operation("s2", "rule-b", "supply", "wallet", "quote-2", 270, 250)
        self.assertTrue(reopened.complete("s", "receipt-1", -870, 251))
        self.assertFalse(reopened.complete("s", "receipt-1", -870, 252))
        self.assertEqual(reopened.pending_operations(), [])
        self.assertEqual(self.store.summary("rule-a")["recorded_cash_delta"], -870)

    def test_expired_unsigned_and_signed_sale_have_different_paths(self):
        self.store.open_operation("unsigned", "rule-a", "sale", "wallet", "u", 120, 110, ("old",))
        self.store.open_operation("signed", "rule-a", "sale", "wallet", "s", 120, 110, ("fresh",))
        self.store.pending("signed", 115)
        self.assertEqual(self.store.expire_unsigned(121), 1)
        self.assertEqual(self.store.reserved_units(("old", "fresh")), ("fresh",))
        self.store.complete("signed", "receipt", 2_760, 121)
        with self.assertRaises(Conflict):
            self.store.open_operation("reused", "rule-a", "sale", "wallet", "r", 140, 122, ("fresh",))
        self.assertEqual(self.store.summary("rule-a")["recorded_cash_delta"], 2_760)

    def test_offer_learning_only_uses_matching_mature_evidence(self):
        for index in range(4):
            self.store.outcome(str(index), "rule-a", "quick-meal", "ready-bowl",
                               2_850, 1, "base", True, 109)
        self.store.outcome("other-rule", "rule-b", "quick-meal", "ready-bowl", 3_000, 1, "base", True, 100)
        self.store.outcome("future", "rule-a", "quick-meal", "ready-bowl", 2_850, 1, "base", True, 115)
        self.assertEqual(self.proposal()["price"], 2_850)
        self.assertEqual(self.proposal()["mature_offers"], 4)

    def test_restock_uses_wallet_expiry_and_downside_constraints(self):
        quote = Supply("q", "ready-bowl", 2, 2_000, 400, 130, 170, 3_000, 0, 1, 2, 3)
        self.assertEqual(choose_supply(self.market, 110, [quote]), quote)
        self.assertIsNone(choose_supply(self.market, 110, [replace(quote, stock_ahead=1)]))
        self.assertIsNone(choose_supply(self.market, 110, [replace(quote, valid_until=110)]))
        self.assertIsNone(choose_supply(replace(self.market, committed_cash=8_000), 110, [quote]))

    def test_policy_review_evidence_and_compare_and_swap(self):
        pair = Pair("batch-0", "rule-a", "price", "base", "candidate", 100, 130, True)
        identity = {"epoch": "rule-a", "role": "price", "baseline": "base", "candidate": "candidate"}
        self.assertEqual(assess([pair, pair], **identity)["decision"], "keep")
        pairs = [replace(pair, pair_id=f"batch-{i}") for i in range(20)]
        result = assess(pairs, **identity)
        self.assertEqual(result["decision"], "eligible_for_review")
        self.store.activate("rule-a", "price", None, "base", 100, {"reason": "initial"})
        self.store.activate("rule-a", "price", "base", "candidate", 110, result)
        with self.assertRaises(Conflict):
            self.store.activate("rule-a", "price", "base", "other", 120, result)
        self.assertEqual(self.store.summary("rule-a")["active_policies"], {"price": "candidate"})

    def test_closed_loop_from_observation_through_confirmed_sale(self):
        self.store.observe("rule-a", "inventory", "inventory-1", 105, 106, {"units": ["fresh"]})
        evidence = self.store.memory("rule-a", "inventory", 110, 10)
        self.assertEqual(evidence[0]["body"]["units"], ["fresh"])
        sale = self.proposal()
        self.store.open_operation("sale", sale["rule_epoch"], "sale", "shop", sale["decision_id"],
                                  140, sale["as_of"], sale["units"])
        self.assertTrue(self.store.pending("sale", 112))
        self.assertEqual(self.store.summary("rule-a")["recorded_cash_delta"], 0)
        self.store.complete("sale", "clearing-receipt", 2_760, 114)
        self.store.outcome("offer", "rule-a", "quick-meal", sale["sku"], sale["price"], 1,
                           sale["policy_version"], True, 114)
        self.assertEqual(self.store.counts("rule-a", "quick-meal", sale["sku"], 3_000, 1, 115, 100), (1, 1))
        self.assertEqual(self.store.summary("rule-a")["recorded_cash_delta"], 2_760)


if __name__ == "__main__":
    unittest.main()
