import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
"""Round 4 regression coverage for contextual demand and public references."""

from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shop.negotiation_bridge import local_restock, public_market_signals, record_observed_demand
from shop.policy import Market, Supply
from shop.store import Store
from shop.village import DemandWindow, forecast, public_context, record_window


def village(*, busy=True):
    return {"day": 10, "weekday": "금요일", "part": "오전" if busy else "오후",
            "weather": "비" if busy else "맑음", "market_day": busy, "payday": False,
            "households": 500, "wanting_to_come": 224, "in_town": [{"name": "집 1", "lives_in": "동네 1"}]}


class VillageTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.store = Store(Path(root.name) / "shop.db")
        self.store.initialize()

    def seed(self):
        with patch("shop.negotiation_bridge.prepare_store", return_value=self.store):
            for start in (100, 400, 700, 1000, 1300, 1600):
                busy = start < 1000
                self.assertTrue(record_observed_demand(
                    epoch="r4", sku="rice", start=start, end=start + 300, village=village(busy=busy),
                    observed_at=start - 1, recorded_at=start + 300,
                    qualified=12 if busy else 5, offered=8 if busy else 4,
                    settled=6 if busy else 1, fully_observed=True,
                ))

    def test_village_counts_stay_separate_and_household_details_are_dropped(self):
        context = public_context(village(), 20)
        self.assertEqual((context.households, context.wanting_to_come, context.in_town), (500, 224, 1))
        self.assertNotIn("집 1", repr(context))
        self.assertIsNone(public_context(dict(village(), in_town=5), 20))
        self.assertIsNone(public_context(dict(village(), payday=1), 20))

    def test_context_is_used_only_with_separate_comparison_and_freshness(self):
        self.seed()
        self.assertIsNone(forecast(self.store, "r4", "rice", None, 999, 3500))
        self.assertIsNone(forecast(self.store, "another", "rice", None, 2000, 3500))
        busy = public_context(village(), 1980)
        pooled = forecast(self.store, "r4", "rice", replace(busy, observed_at=100), 2000, 3500)
        high = forecast(self.store, "r4", "rice", busy, 2000, 3500)
        low = forecast(self.store, "r4", "rice", public_context(village(busy=False), 1980), 2000, 3500)
        self.assertEqual((high.contextual_windows, high.applied_context), (3, "all_conditions"))
        self.assertEqual(pooled.applied_context, "pooled_sku")
        self.assertLess(low.base, pooled.base)
        self.assertLess(pooled.base, high.base)

    def test_incomplete_future_and_duplicate_windows_cannot_inflate_forecast(self):
        self.seed()
        row = DemandWindow(1600, 1900, public_context(village(busy=False), 1599), 5, 4, 1, True)
        self.assertFalse(record_window(self.store, "r4", "rice", row, 1900))
        with self.assertRaises(ValueError):
            record_window(self.store, "r4", "rice", replace(row, fully_observed=False), 1900)
        future = replace(row, start=1650, end=1950, qualified=99, offered=99, settled=99)
        self.assertTrue(record_window(self.store, "r4", "rice", future, 2100))
        current = forecast(self.store, "r4", "rice", None, 2000, 3500)
        self.assertEqual((current.windows, current.offered), (6, 36))
        later = forecast(self.store, "r4", "rice", None, 2100, 3600)
        self.assertEqual(later.windows, 6)

    def test_local_restock_returns_existing_quote_and_enforces_cash_guard(self):
        self.seed()
        market = Market("r4", 1950, 2050, 5000, 100, 210, 5000, 0, 1000)
        quote = Supply("q1", "rice", 1, 1000, 0, 2020, 3500, 3000, 0, 0, 0, 0)
        packet = {"now": 2000, "market": asdict(market), "quotes": [asdict(quote)], "village": village(),
                  "village_observed_at": 1980}
        with patch("shop.negotiation_bridge.prepare_store", return_value=self.store):
            self.assertEqual(local_restock(packet)["quote_id"], "q1")
            self.assertIsNone(local_restock(dict(packet, market=asdict(replace(market, cash=1100))))["quote_id"])

    def test_public_replies_referencing_the_same_transaction_count_once(self):
        def post(number, **changes):
            return dict({"id": number, "ts": 98, "round": 4, "role": "buyer", "author": f"가구 {number}",
                         "text": "쌀밥 구합니다", "refs": [{"seq": 8}, {"seq": 9}]}, **changes)

        ledger = [{"seq": 8, "ts": 90, "kind": "settle", "round": 4},
                  {"seq": 9, "ts": 90, "kind": "settle", "round": 3}]
        posts = [post(1), post(2, text="거래 후기를 봤어요"), post(3, role="shop"), post(4, refs=12)]
        result = public_market_signals(posts, ledger, [{"sku": "rice", "aliases": ["쌀밥"], "form": "ready"}],
                                       round_number=4, now=100)
        self.assertEqual(result["ledger_refs"], [{"seq": 8, "kind": "settle", "house_posts": (1, 2)}])
        self.assertEqual([hint["post_id"] for hint in result["wanted"]], [4, 1])
