import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
"""Offline tests for the negotiation decision and verified feedback path."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
import tempfile
import threading
import unittest

from shop.negotiation import Stock, Turn, negotiate
from shop.negotiation_bridge import checkout_claims
from shop.policy import Item, Lot, Market
from shop.store import Conflict, Store


class NegotiationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "state.db")
        self.store.initialize()
        self.market = Market("rule-v4", 100, 300, 400, 100, 210, 50_000, 0, 400)
        self.stock = Stock(
            (Item("bowl", ("비빔밥",), "ready"), Item("mix", ("비빔밥",), "ingredient")),
            (Lot("a", "bowl", 250, "A"), Lot("b", "bowl", 250, "A"), Lot("c", "mix", None, "A")),
            {"bowl": 3000, "mix": 2800}, {}, ("inventory-1",), "pricing-v1", 100, 280,
        )

    def turn(self, event, kind="request", now=105, session="task", stock=None, **kwargs):
        return negotiate(self.store, Turn(session, event, kind, **kwargs),
                         self.market, now, stock if stock is not None else self.stock)

    def first_offer(self, session="task", qty=1, stock=None):
        return self.turn("open", session=session, product="바로 먹을 비빔밥", qty=qty,
                         need_by=130, stock=stock)["offer"]

    def settle(self, result, receipt, now, session="task", buyer="payer-A"):
        self.store.pending(result["operation_id"], now)
        self.store.complete(result["operation_id"], receipt, 2760, now + 1)
        return self.store.settle_negotiation("rule-v4", session, receipt, buyer)

    def test_audit_asks_once_and_carries_turn_details(self):
        opened = self.turn("one", product="비빔밥", qty=2, budget=6000, need_by=180)
        self.assertEqual(opened["action"], "ask")
        self.assertIn("food_fit_audit", opened["source"])
        self.assertEqual(self.turn("one", product="비빔밥", qty=2, budget=6000, need_by=180), opened)
        self.assertEqual(self.turn("repeat", product="비빔밥")["action"], "defer")
        preferred = self.turn("clarified", form="ready")
        self.assertEqual(preferred["offer"]["sku"], "bowl")
        self.assertEqual(len(preferred["offer"]["checkouts"]), 2)
        self.assertEqual(preferred["offer"]["price"], 6000)

    def test_counter_is_bounded_and_replay_cannot_concede_again(self):
        original = self.first_offer()
        first = self.turn("bid-1", "counter", bid=1000, offer_id=original["id"])
        lowered = first["offer"]
        self.assertEqual(lowered["price"], 2850)
        self.assertEqual(self.turn("bid-1", "counter", bid=1000, offer_id=original["id"]), first)
        with self.assertRaises(Conflict):
            self.turn("bid-1", "counter", bid=2000, offer_id=original["id"])
        second = self.turn("bid-2", "counter", bid=1000, offer_id=lowered["id"])["offer"]
        self.assertEqual(second["price"], 2708)
        self.assertEqual(self.turn("bid-3", "counter", bid=1000, offer_id=second["id"])["offer"], second)

    def test_change_or_expiry_cannot_accept_the_previous_price(self):
        offer = self.first_offer()
        self.assertEqual(self.turn("bad-budget", budget=1)["action"], "hold")
        rejected = self.turn("stale-accept", "accept", offer_id=offer["id"])
        self.assertEqual(rejected["reason"], "confirm_current_offer")
        fresh = self.first_offer(session="fresh")
        self.assertEqual(fresh["expires_at"], 130)
        expired = self.turn("accept", "accept", session="fresh", now=130, offer_id=fresh["id"])
        self.assertEqual(expired["action"], "refresh")

    def test_sku_constraints_are_sticky_and_cannot_accept_an_incompatible_offer(self):
        self.assertEqual(self.turn("exact", session="other", only_skus=["bowl"])["offer"]["sku"], "bowl")
        original = self.first_offer()
        adjusted = self.turn("exclude", "accept", offer_id=original["id"], excluded_skus=["bowl"])
        self.assertEqual(adjusted["reason"], "confirm_updated_product_constraints")
        self.assertEqual(self.turn("stale", "accept", offer_id=original["id"])["action"], "refresh")
        self.assertNotEqual(self.turn("same-request")["action"], "offer")
        self.assertEqual(self.turn("buyer-cleared", excluded_skus=[])["offer"]["sku"], "bowl")

    def test_one_ticket_per_unit_and_confirmed_history(self):
        offer = self.first_offer(qty=2)
        accepted = self.turn("accept", "accept", offer_id=offer["id"])
        self.assertEqual(accepted["action"], "reserve_then_checkout")
        self.assertEqual(self.store.reserved_units(("a", "b")), ("a",))
        self.assertEqual(self.turn("accept", "accept", offer_id=offer["id"]), accepted)
        self.assertEqual(self.turn("early", "accept", offer_id=offer["id"])["action"], "pending")
        self.assertEqual(self.store.purchase_preferences("rule-v4", "payer-A", 110), ())
        self.assertTrue(self.settle(accepted, "receipt-1", 108))
        self.assertEqual(self.store.purchase_preferences("rule-v4", "payer-A", 110), (("bowl", "bibimbap", 1),))
        self.assertEqual(self.turn("accept", "accept", offer_id=offer["id"], now=110)["action"], "refresh")
        second = self.turn("early", "accept", offer_id=offer["id"], now=110)
        self.assertEqual(second["checkout"]["unit"], "b")
        self.assertTrue(self.settle(second, "receipt-2", 111))
        self.assertEqual(self.store.counts("rule-v4", "bibimbap", "bowl", 6000, 2, 120, 100), (1, 1))
        self.assertEqual(self.store.purchase_preferences("rule-v4", "payer-A", 120), (("bowl", "bibimbap", 2),))
        self.assertFalse(self.store.settle_negotiation("rule-v4", "task", "receipt-2", "payer-A"))

    def test_checkout_claims_use_only_the_accepted_price_and_certified_unit(self):
        original = self.first_offer()
        agreed = self.turn("accept", "accept", offer_id=original["id"])
        unit = {"unit": agreed["checkout"]["unit"], "sku": "bowl", "grade": "B", "expires_at": 185,
                "cert": {"fixture": True}}
        identity = {"shop": "fixture", "shop_url": "https://example.invalid", "now": 110}
        claims = checkout_claims(agreed, unit, **identity)
        self.assertEqual((claims["price"], claims["unit"], claims["currency"], claims["claim"]),
                         (3000, unit["unit"], "credits", "B"))
        with self.assertRaises(ValueError):
            checkout_claims(agreed, dict(unit, unit="different"), **identity)
        with self.assertRaises(ValueError):
            checkout_claims({"action": "offer"}, unit, **identity)

    def test_unsigned_expiry_recovers_but_signed_checkout_stays_pending(self):
        offer = self.first_offer()
        accepted = self.turn("accept", "accept", offer_id=offer["id"])
        self.assertEqual(self.turn("expired", now=155, product="바로 먹을 비빔밥")["action"], "hold")
        retry = self.turn("new", now=155, product="바로 먹을 비빔밥", need_by=210)["offer"]
        self.assertNotEqual(retry["id"], offer["id"])
        self.assertEqual(self.store.operation_status(accepted["operation_id"]), "released")

        final = self.turn("next", "accept", now=155, offer_id=retry["id"])
        self.store.pending(final["operation_id"], 156)
        self.assertEqual(self.turn("later", now=201, product="바로 먹을 비빔밥")["action"], "pending")

    def test_competing_accepts_cannot_reserve_the_same_unit(self):
        first, second = (self.first_offer(session=name) for name in ("alpha", "beta"))
        barrier = threading.Barrier(2, timeout=3)

        def accept(pair):
            session, offer = pair
            barrier.wait()
            return self.turn("accept", "accept", session=session, offer_id=offer["id"])["action"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = tuple(pool.map(accept, (("alpha", first), ("beta", second))))
        self.assertCountEqual(results, ("reserve_then_checkout", "refresh"))

    def test_decline_is_recorded_once_without_a_payment(self):
        offer = self.first_offer()
        for _ in range(2):
            self.assertEqual(self.turn("no", "decline", offer_id=offer["id"])["action"], "close")
        self.assertEqual(self.store.counts("rule-v4", "bibimbap", "bowl", 3000, 1, 120, 100), (0, 1))
        self.assertEqual(self.store.summary("rule-v4")["operations"], {})

    def test_checkout_retry_keeps_only_the_original_signed_payload(self):
        offer = self.first_offer()
        command = self.turn("accept", "accept", offer_id=offer["id"])
        key = command["operation_id"]
        self.assertIsNone(self.store.checkout_delivery(key))
        self.assertTrue(self.store.pending(key, 107))
        self.assertFalse(self.store.pending(key, 107))
        self.assertTrue(self.store.save_checkout_delivery(key, "fixture.original.jwt"))
        self.assertFalse(self.store.save_checkout_delivery(key, "fixture.original.jwt"))
        with self.assertRaises(Conflict):
            self.store.save_checkout_delivery(key, "fixture.different.jwt")
        self.assertEqual(self.store.checkout_delivery(key), "fixture.original.jwt")

    def test_operation_is_bound_to_its_conversation(self):
        offer = self.first_offer()
        result = self.turn("accept", "accept", offer_id=offer["id"])
        key = result["operation_id"]
        self.assertTrue(self.store.is_negotiated_sale("rule-v4", "task", key))
        self.assertFalse(self.store.is_negotiated_sale("rule-v4", "other", key))
        self.assertFalse(self.store.is_negotiated_sale("rule-v5", "task", key))

    def test_preferences_never_cross_a_buyer_id(self):
        stock = replace(self.stock, catalog=(
            Item("bowl", ("비빔밥",), "ready"), Item("premium", ("비빔밥",), "ready")),
            lots=(Lot("a", "bowl", 250, "A"), Lot("b", "premium", 250, "A"), Lot("c", "premium", 250, "A")),
            prices={"bowl": 3000, "premium": 3000})
        offered = self.first_offer(stock=stock)
        accepted = self.turn("accept", "accept", offer_id=offered["id"], stock=stock)
        self.settle(accepted, "receipt-1", 108, buyer="payer-A")
        self.assertEqual(self.store.purchase_preferences("rule-v4", "payer-A", 110), ((offered["sku"], "bibimbap", 1),))
        self.assertEqual(self.store.purchase_preferences("rule-v4", "other", 110), ())


if __name__ == "__main__":
    unittest.main()
