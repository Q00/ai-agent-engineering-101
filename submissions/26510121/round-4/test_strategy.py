import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
"""Window, market-opportunity and tool-contract regression checks."""

from dataclasses import asdict, replace
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from launch import check_market

from shop.negotiation_bridge import local_purchase_request, local_requested_stock
from shop.opportunity import InquirySignal, PeerStock, PublicSale, Purchase, Shelf, buyer_preferences, shortlist
from shop.policy import Market
from shop.restock import Window, next_step, quote_can_pay
from shop.store import Store
from shop.toolkit import Contract, RegisteredTool, decide_tool


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.market = Market("rule", 100, 500, 600, 100, 210, 80_000, 0, 12_000)

    def test_cached_closed_window_cannot_authorize_opening(self):
        window = Window("rule", 100, 160, 340, False, 10)
        common = {"epoch": "rule", "staged": True, "pending": False}
        early = next_step(window, now=10, **common)
        self.assertEqual((early.action, early.wake_in), ("wait", 15))
        self.assertEqual(next_step(window, now=68, **common).wake_in, 2)
        due = next_step(window, now=70, **common)
        self.assertEqual((due.action, due.wake_in, due.defer_background), ("refresh", 0.25, True))
        live = replace(window, server_now=160, open=True, received_monotonic=70)
        self.assertEqual(next_step(live, now=70, **common).action, "quote")
        self.assertEqual(next_step(live, now=76, **common).reason, "active_window_read_stale")

    def test_wallet_and_server_retry_take_priority(self):
        window = Window("rule", 160, 160, 340, True, 10)
        common = {"epoch": "rule", "now": 10, "staged": True}
        self.assertEqual(next_step(window, **common, pending=True).action, "reconcile")
        self.assertEqual(next_step(window, **common, pending=False, retry_at=20).wake_in, 10)
        late = replace(window, server_now=337)
        self.assertEqual(next_step(late, **common, pending=False).reason, "too_late_to_open_new_quote")
        self.assertFalse(quote_can_pay(now=111, expires_at=130, p95_seconds=15))
        self.assertTrue(quote_can_pay(now=110, expires_at=130, p95_seconds=15))
        self.assertFalse(quote_can_pay(now=100, expires_at=130, p95_seconds=15, pending=True))

    def test_public_market_preflight_distinguishes_pause_from_closed_window(self):
        temporary_pause = HTTPError(
            "https://offline.invalid", 503, "paused", {"Retry-After": "12"},
            BytesIO(b'{"error":"Round 4 paused"}'),
        )
        with patch("launch.urlopen", side_effect=temporary_pause):
            self.assertEqual(check_market(), (False, 12, "Round 4 paused"))
        with patch("launch.urlopen", return_value=BytesIO(b'{"round":4,"open":false}')):
            self.assertEqual(check_market(), (True, 0, "Round 4 reachable; supply window closed"))

    def opportunities(self, *, inquiries=(), sales=(), peer=(), ready_at=160, units=1, stock_at=105):
        return shortlist(
            market=self.market, own_shop="our-shop", now=110, first_supply_ready_at=ready_at,
            shelves=[Shelf("meal", units, 4_000, 2_100, stock_at)],
            inquiries=inquiries, public_sales=sales, peer_stock=peer,
        )

    def test_active_urgent_demand_precedes_proxy_and_deduplicates(self):
        earlier = InquirySignal("request", "rule", "meal", 3, 3_900, 190, 100, 190)
        revision = replace(earlier, units=2, observed_at=105)
        result = self.opportunities(inquiries=[earlier, revision, revision])
        self.assertEqual([(p.action, p.units, p.evidence) for p in result], [
            ("serve_stock", 1, ("request",)), ("request_quote", 1, ("request",)),
        ])
        expired = self.opportunities(inquiries=[revision], ready_at=190)
        self.assertEqual([p.action for p in expired], ["serve_stock"])
        withdrawn = replace(revision, active=False, observed_at=106)
        self.assertEqual(self.opportunities(inquiries=[revision, withdrawn]), [])
        self.assertEqual(self.opportunities(inquiries=[revision], stock_at=75), [])

    def test_explicit_stock_requests_feed_the_existing_restock_gate(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "store.sqlite")
            store.initialize()
            request = {"epoch": "rule", "session": "private-fixture", "sku": "meal", "units": 2,
                       "total_budget": 7800, "now": 101, "need_by": 180}
            portfolio = {"market": asdict(self.market), "now": 110, "own_shop": "fixture", "first_supply_ready_at": 160,
                         "shelves": [asdict(Shelf("meal", 1, 4000, 2100, 105))]}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertFalse(local_purchase_request(dict(request, total_budget=None)))
                self.assertTrue(local_purchase_request(request))
                self.assertFalse(local_purchase_request(request))
                signals = local_requested_stock(portfolio)
                self.assertEqual([(item["action"], item["units"]) for item in signals], [("serve_stock", 1), ("request_quote", 1)])
                self.assertNotIn("private-fixture", repr(signals))
                self.assertEqual(len(local_requested_stock(dict(portfolio, first_supply_ready_at=180))), 1)
                self.assertTrue(local_purchase_request(dict(request, now=102, active=False)))
                self.assertEqual(local_requested_stock(portfolio), [])
                self.assertTrue(local_purchase_request(dict(request, session="new-fixture", need_by=1700)))
                following_window = dict(portfolio, now=1100, first_supply_ready_at=1300,
                                        market=asdict(replace(self.market, valid_until=1600, closes_at=2000)),
                                        shelves=[asdict(Shelf("meal", 0, 4000, 2100, 1095))])
                self.assertEqual([row["action"] for row in local_requested_stock(following_window)], ["request_quote"])

    def test_peer_pilot_requires_multiple_real_sales_and_fresh_coverage(self):
        one = PublicSale("a", "rule", "shop-a", "meal", 3900, 105)
        two = replace(one, ref="b", shop="shop-b")
        three = replace(one, ref="c", shop="our-shop")
        peers = PeerStock("meal", "rule", 1, 4, 5, 100)
        self.assertEqual(self.opportunities(sales=[one, one, two, three], peer=[peers], units=0), [])
        three = replace(three, shop="shop-c")
        pilot = self.opportunities(sales=[one, two, three], peer=[peers], units=0)
        self.assertEqual((pilot[0].action, pilot[0].units), ("pilot_quote", 1))
        self.assertEqual(self.opportunities(sales=[one, two, three], peer=[replace(peers, shops_seen=2)], units=0), [])
        self.assertEqual(self.opportunities(sales=[one, two, three], peer=[replace(peers, shops_visible=20)], units=0), [])
        self.assertEqual(self.opportunities(sales=[one, two, three], peer=[replace(peers, units=4)], units=0), [])

    def test_public_settlements_and_stock_select_diverse_one_unit_quote_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "store.sqlite")
            store.initialize()
            shelves = [Shelf("rice", 0, 4_000, 2_100, 105, "quick meal"),
                       Shelf("ricealt", 0, 4_100, 2_100, 105, "quick meal"),
                       Shelf("tea", 0, 3_900, 2_100, 105, "pantry"),
                       Shelf("popular", 0, 3_900, 2_100, 105, "staple"),
                       Shelf("hidden", 0, 3_900, 2_100, 105, "unknown")]
            shops = [{"name": "fixture", "url": "https://own.invalid", "stock": {}},
                     {"name": "a", "url": "https://a.invalid", "stock": {"popular": 80}},
                     {"name": "b", "url": "https://b.invalid", "stock": {}},
                     {"name": "c", "url": "https://c.invalid", "stock": {}},
                     {"name": "d", "url": "https://d.invalid", "stock": None}]
            visible = []
            for shelf in shelves:
                for shop in ("a", "a", "b"):
                    visible.append({"seq": len(visible) + 1, "round": 4, "kind": "settle", "ts": 105.2,
                                    "data": {"sku": shelf.sku, "amount": shelf.target_price,
                                             "shop": f"https://{shop}.invalid/", "sealed": shelf.sku == "hidden"}})
            public = {"round": 4, "observed_at": 108, "shops": shops, "ledger": [*visible, visible[0]]}
            packet = {"market": asdict(self.market), "now": 110, "own_shop": "fixture", "first_supply_ready_at": 160,
                      "shelves": [asdict(shelf) for shelf in shelves]}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertEqual(local_requested_stock(packet), [])
                chosen = local_requested_stock(dict(packet, public_market=public))
                self.assertEqual([(row["sku"], row["action"], row["units"]) for row in chosen],
                                 [("ricealt", "pilot_quote", 1), ("tea", "pilot_quote", 1)])
                stale = dict(public, observed_at=-11)
                self.assertEqual(local_requested_stock(dict(packet, public_market=stale)), [])
                self.assertTrue(local_purchase_request({"epoch": "rule", "session": "request", "sku": "rice",
                                                        "units": 1, "total_budget": 4000, "now": 108, "need_by": 190}))
                chosen = local_requested_stock(dict(packet, public_market=public))
                self.assertEqual((chosen[0]["sku"], chosen[0]["source"]), ("rice", "unfilled_inquiries"))

    def test_only_verified_buyer_has_purchase_history(self):
        first = Purchase("a", "rule", "wallet-a", "meal", "quick-meal", 100)
        second = replace(first, ref="b", observed_at=105)
        peer = replace(first, ref="c", verified_buyer="wallet-b", sku="sofa")
        history = [first, first, second, peer]
        self.assertEqual(buyer_preferences(history, epoch="rule", verified_buyer=None, now=110), ())
        self.assertEqual(buyer_preferences(history, epoch="rule", verified_buyer="wallet-a", now=110),
                         ((("meal", "quick-meal"), 2),))

    def test_reuse_compatible_tool_and_repair_under_same_name(self):
        current = Contract("observe_market", "input-v1", "output-v1", "market-v1",
                           network_hosts=("board.example", "market.example"))
        reordered = replace(current, network_hosts=current.network_hosts[::-1])
        installed = RegisteredTool("market_read", 3, reordered, True)
        proposal = decide_tool(current, [installed], protected_period=True)
        self.assertEqual((proposal.action, proposal.name), ("reuse", "market_read"))
        changed = replace(current, output_version="output-v2")
        self.assertEqual(decide_tool(changed, [installed]).name, "market_read")
        self.assertEqual(decide_tool(changed, [installed], protected_period=True).action, "defer")
        self.assertEqual(decide_tool(changed, [], protected_period=True, blocking_essential=True).action, "forge")
        self.assertEqual(decide_tool(current, [installed], incident_reproduced=True).action, "repair")

    def test_a2a_tool_cannot_shadow_existing_handler(self):
        old = Contract("customer_answer", "1", "1", "1", handles=("a2a",))
        installed = RegisteredTool("first_handler", 1, old, True)
        new = replace(old, operation="another_customer_tool")
        self.assertEqual(decide_tool(new, [installed]).reason, "existing_a2a_handler_conflict")

    def test_background_lease_retry_and_expired_owner(self):
        with tempfile.TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.db")
            store.initialize()
            scope = ("rules-4", "forecast", "top-opportunities")
            token = store.claim_work(*scope, 100, 10)
            self.assertTrue(token)
            self.assertIsNone(Store(store.path).claim_work(*scope, 105, 10))
            successor = store.claim_work(*scope, 110, 10)
            self.assertNotEqual(token, successor)
            self.assertFalse(store.finish_work(*scope, token, 111))
            self.assertTrue(store.finish_work(*scope, successor, 111, cooldown_seconds=5))
            self.assertIsNone(store.claim_work(*scope, 115, 10))
            self.assertIsNotNone(store.claim_work(*scope, 116, 10))


if __name__ == "__main__":
    unittest.main()
