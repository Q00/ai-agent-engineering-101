import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
from concurrent.futures import ThreadPoolExecutor
from base64 import urlsafe_b64encode
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace

from shop.negotiation_bridge import (
    checkout_claims, local_direct_accept, local_direct_market, local_direct_offer, local_stock_a2a,
    record_verified_settlement,
)
from shop.policy import Market
from shop.opportunity import recent_unfilled_requests
from shop.forum_outreach import record_forum_reply
from shop.settlement import pending_sales, reconcile_stock_sales
from shop.store import Store
from shop.wholesale import WholesaleMarket


# 0.72 of the 5,700 list price: the shop's own asking price under the list-anchored policy.
PRICE = 4104
NET = PRICE - PRICE // 100 - 210


class DirectCheckoutTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = Store(Path(folder.name) / "offers.sqlite")
        self.store.initialize()
        patcher = patch("shop.negotiation_bridge.prepare_store", return_value=self.store)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.sku = "G3314c8d9"
        self.stock = {"round": 4, "units": [{"unit": f"u-{n}", "sku": self.sku, "grade": "B", "cost": 3000,
                                              "list_price": 5700, "expires_at": 200_000} for n in range(2)]}
        self.market = asdict(Market("4", 100, 241, 500, 100, 210, 70_000, 0, 10_000))

    def offered(self, session):
        return local_direct_offer({"market": self.market, "inventory": self.stock, "observed_at": 100, "now": 100,
                                   "session": session, "sku": self.sku})["data"]

    def test_authenticated_stock_can_be_quoted_when_wallet_balance_is_unknown(self):
        stock = dict(self.stock, balance=None)
        market = local_direct_market({"inventory": stock, "chain": {
            "from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}, "observed_at": 100})
        result = local_direct_offer({"market": market, "inventory": stock, "observed_at": 100, "now": 100,
                                     "session": "balance-outage", "sku": self.sku})
        self.assertEqual(result["data"]["price"], PRICE)

    def test_forum_publication_links_first_contact_checkout_and_official_settlement(self):
        record_forum_reply(self.store, post_id=83, thread=12, content=f"#12 {self.sku} 5,700 credits",
                           posted_at=100, now=100)
        record_forum_reply(self.store, post_id=83, thread=12, content=f"#12 {self.sku} 5,700 credits",
                           posted_at=99, now=102)
        request = {"args": {"task_id": "forum-task", "text": f"#12 {self.sku} 가격을 확인해 주세요."},
                   "inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100,
                                                       "network_fee_credits": 420},
                   "observed_at": 101, "now": 101, "shop": "fixture", "shop_url": "https://fixture.invalid"}
        sign = Mock(return_value="fixture-jwt")
        result = local_stock_a2a(request, sign)
        self.assertEqual(result["data"]["checkout_jwt"], "fixture-jwt")
        linked, = [m["body"] for m in self.store.memory("4", "direct_offer", 101, 30)
                   if m["body"].get("session") == "forum-task"]
        self.assertEqual(linked["forum_thread"], 12)
        self.assertEqual(len(self.store.memory("4", "forum_offer_contact", 101, 30)), 1)
        self.assertTrue(record_verified_settlement(epoch="4", session="forum-task",
                                                   operation_id=sign.call_args.args[0]["task"],
                                                   receipt="fixture-receipt", cash_delta=NET, confirmed_at=105))
        buy = dict(request, args={"task_id": "other-task", "text": f"#12 {self.sku} 5,700 credits로 결제서를 보내주세요."})
        self.assertEqual(local_stock_a2a(buy, sign)["data"], {"checkout_jwt": "fixture-jwt"})
        stockout = dict(request, inventory={"round": 4, "units": []},
                        args={"task_id": "out-of-stock", "text": f"#12 {self.sku} 가격을 확인해 주세요."})
        self.assertNotIn("data", local_stock_a2a(stockout, sign))
        self.assertEqual(len(self.store.memory("4", "forum_offer_contact", 101, 30)), 3)

    def test_structured_a2a_stockout_is_visible_to_the_next_wholesale_plan(self):
        sku = "Gab7c8b3d"
        request = {"args": {"task_id": "household-case", "text": "유정란 20구 있는지 확인해 주세요.",
                            "data": {"type": "purchase_request", "sku": sku,
                                     "quantity": 1, "total_budget": 5000, "need_by": 180}},
                   "inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100,
                                                       "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://fixture.invalid"}
        sign = Mock()
        self.assertIn("기록했습니다", local_stock_a2a(request, sign)["reply"])
        signal, = recent_unfilled_requests(self.store, "4", 101)
        self.assertEqual((signal.sku, signal.units, signal.budget_per_unit), (sku, 1, 5000))
        self.assertEqual(recent_unfilled_requests(self.store, "4", 180), ())
        sign.assert_not_called()

    def test_public_price_and_direct_offer_share_the_same_stock_and_budget_checks(self):
        tool = WholesaleMarket(SimpleNamespace(market="https://fixture.invalid"))
        chain = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}
        with patch("shop.wholesale.time.time", return_value=100), patch.object(
            tool, "request", return_value={"ok": True, "body": chain}
        ), patch.object(tool, "inventory", return_value=self.stock):
            public = tool.public_offer({"sku": self.sku, "grade": "B", "budget": PRICE}, self.store)
            self.assertEqual(public["action"], "quote_available")
            self.assertEqual(self.store.memory("4", "direct_offer", 100, 60), [])
            private = self.offered("household")
            self.assertEqual((public["price"], public["grade"]), (private["price"], private["grade"]))
            for params in ({"grade": "A"}, {"budget": PRICE - 1}):
                self.assertEqual(tool.public_offer({"sku": self.sku, **params}, self.store)["action"], "no_matching_offer")

    def test_explicit_buyer_budget_can_support_profitable_offer_above_market_ceiling(self):
        supply = {"round": 4, "kind": "supply", "ts": 90, "data": {
            "shop": "fixture", "sku": self.sku, "total": 6000, "storage": 0, "fees": 0,
            "qty": 2, "units": ["u-0", "u-1"]}}
        self.store.observe("4", "public_retail_evidence", "recent", 100, 100,
                           {"shop": "fixture", "supply": [supply], "benchmarks": {self.sku: {"B": 3000}}})
        packet = {"market": self.market, "inventory": self.stock, "observed_at": 100, "now": 100,
                  "session": "household", "sku": self.sku, "grade": "B"}
        # A market median below our cost no longer hides the unit: it is offered at 0.72 of list when that pays.
        self.assertEqual(local_direct_offer(packet)["data"]["price"], PRICE)
        self.assertTrue(local_direct_offer(dict(packet, budget=3200))["defer"])
        self.assertEqual(local_direct_offer(dict(packet, budget=4200))["data"]["price"], PRICE)
        self.assertGreater(Market(**self.market).net_sale(PRICE), 3000)

    def acceptance(self, session):
        offer = self.offered(session)
        return {"market": self.market, "inventory": self.stock, "observed_at": 107, "now": 108,
                "session": session, "shop": "fixture", "shop_url": "https://example.invalid",
                "data": {"type": "accept_offer", "offer_id": offer["offer_id"]}}

    def test_real_shape_returns_nested_checkout_once_and_signed_settlement_matches_session(self):
        packet = self.acceptance("session-1")
        sign = Mock(return_value="fixture-jwt")
        response = local_direct_accept(packet, sign)
        self.assertEqual(response["data"], {"checkout_jwt": "fixture-jwt"})
        self.assertEqual(response["state"], "input_required")
        self.assertEqual(local_direct_accept(packet, sign), response)
        newer = local_direct_offer({"market": self.market, "inventory": self.stock, "observed_at": 109, "now": 109,
                                   "session": "session-1", "sku": self.sku})["data"]
        same_session = dict(packet, now=110, data={"type": "accept_offer", "offer_id": newer["offer_id"]})
        # A signed checkout no longer blocks the conversation: a second accepted offer gets its own unit.
        self.assertEqual(local_direct_accept(same_session, sign)["data"], {"checkout_jwt": "fixture-jwt"})
        self.assertEqual(sign.call_count, 2)
        claims = sign.call_args_list[0].args[0]
        self.assertEqual((claims["item"], claims["price"], claims["claim"]), (self.sku, PRICE, "B"))
        self.assertTrue(record_verified_settlement(epoch="4", session="session-1", operation_id=claims["task"],
                                                   receipt="fixture-receipt", cash_delta=NET, confirmed_at=120))

    def test_cross_session_ambiguous_consent_stale_inventory_and_changed_price_cannot_sign(self):
        packet = self.acceptance("session-1")
        sign = Mock()
        self.assertTrue(local_direct_accept(dict(packet, session="other"), sign)["defer"])
        self.assertTrue(local_direct_accept(dict(packet, data=None, text="5천이면 구매하겠습니다", prior_offer_id=packet["data"]["offer_id"]), sign)["defer"])
        self.assertNotIn("checkout_jwt", local_direct_accept(dict(packet, observed_at=80), sign).get("data", {}))
        sign.assert_not_called()
        changed = {"round": 4, "units": [dict(row, list_price=5800) for row in self.stock["units"]]}
        local_direct_accept(dict(packet, inventory=changed), sign)
        self.assertEqual(sign.call_args.args[0]["price"], PRICE)

    def test_two_accepted_buyers_get_distinct_units(self):
        packets = [self.acceptance("session-1"), self.acceptance("session-2")]
        sign = Mock(side_effect=lambda claims: claims["unit"])
        with ThreadPoolExecutor(max_workers=2) as workers:
            response = list(workers.map(lambda packet: local_direct_accept(packet, sign), packets))
        self.assertEqual({row["data"]["checkout_jwt"] for row in response}, {"u-0", "u-1"})

    def test_signing_failure_remains_pending_and_does_not_reissue(self):
        packet = self.acceptance("session-1")
        sign = Mock(side_effect=OSError("fixture"))
        first = local_direct_accept(packet, sign)
        second = local_direct_accept(packet, sign)
        self.assertIn("확인하고 있습니다", first["reply"])
        self.assertEqual(first, second)
        sign.assert_called_once()

    def test_official_chain_and_inventory_hold_the_market_contract(self):
        packet = {"inventory": dict(self.stock, balance=70_000), "observed_at": 115,
                  "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}}
        self.assertEqual(local_direct_market(packet)["fixed_fee"], 210)
        self.assertIsNone(local_direct_market(dict(packet, chain="https://example.invalid")))
        self.assertTrue(local_direct_offer({"market": "https://example.invalid"})["defer"])
        self.assertTrue(local_direct_accept(dict(self.acceptance("s"), market="https://example.invalid"), Mock())["defer"])

    def test_forged_adapter_projection_keeps_chain_and_omits_wallet_balance(self):
        chain = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}
        market = local_direct_market({"inventory": self.stock, "chain": chain, "observed_at": 100})
        packet = {"market": market, "chain": chain, "inventory": self.stock, "observed_at": 100, "now": 101,
                  "session": "adapter-session", "sku": self.sku}
        offered = local_direct_offer(packet)["data"]
        accepted = dict(packet, shop="fixture", shop_url="https://example.invalid", now=102,
                        data={"type": "accept_offer", "offer_id": offered["offer_id"]})
        del accepted["sku"]
        self.assertEqual(local_direct_accept(accepted, Mock(return_value="jwt"))["data"], {"checkout_jwt": "jwt"})

    def test_live_sdk_history_requires_the_shops_last_offer_and_clear_acceptance(self):
        packet = self.acceptance("session-1")
        data = dict(packet["data"], type="shop_offer")
        sign = Mock(return_value="jwt")
        history = [{"you": "가격 제안", "data": data}, {"them": "구매하겠습니다", "data": dict(data, offer_id="f" * 24)}]
        packet = dict(packet, text="구매하겠습니다", data=None, history=history)
        self.assertTrue(local_direct_accept(dict(packet, history=history[1:]), sign)["defer"])
        self.assertTrue(local_direct_accept(dict(packet, history=[*history, {"you": "다시 확인 중입니다."}]), sign)["defer"])
        self.assertTrue(local_direct_accept(dict(packet, text="I don't accept.", data=dict(data, type="accept_offer")), sign)["defer"])
        self.assertTrue(local_direct_accept(dict(packet, data={"type": "accept_offer", "offer_id": "f" * 24}), sign)["defer"])
        self.assertEqual(local_direct_accept(dict(packet, text="Yes, I'll buy it."), sign)["data"], {"checkout_jwt": "jwt"})
        sign.assert_called_once()

    def test_real_household_text_routes_same_task_acceptance_and_handles_unrelated_requests(self):
        sign = Mock(return_value="jwt")
        stock = {"round": 4, "units": [dict(row, name="아라비아따 스파게티 500g") for row in self.stock["units"]]}
        chain = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}
        options = {"inventory": stock, "chain": chain, "observed_at": 100, "now": 100,
                   "shop": "fixture", "shop_url": "https://example.invalid"}
        args = {"task_id": "sdk-task", "text": "스파게티 있나요?", "data": None, "history": []}
        reply = local_stock_a2a(dict(options, args=args), sign)
        self.assertEqual(reply["data"], {"checkout_jwt": "jwt"})
        self.assertIn("아라비아따 스파게티", reply["reply"])
        self.assertIn("결제서", reply["reply"])
        sign.assert_called_once()
        for text in ("소면 있나요?", "스테인리스 냄비 있나요?", "스파게티 소스 있나요?"):
            missing = local_stock_a2a(dict(options, args=dict(args, text=text)), sign)
            # Named products we do not hold say so (with what we do have); unknown items ask for restock terms.
            self.assertTrue("재고가 없습니다" in missing["reply"] or "총예산" in missing["reply"], missing["reply"])
            self.assertNotIn("data", missing)
        # A quantity question no longer waits on the slow model: the same conversation gets its checkout back.
        several = local_stock_a2a(dict(options, args=dict(args, text="스파게티 두 개 있나요?")), sign)
        self.assertEqual(several["data"], {"checkout_jwt": "jwt"})
        self.assertIn("주문 번호", local_stock_a2a(dict(options, args=dict(args, text="스파게티 환불")), sign)["reply"])
        sign.assert_called_once()

    def test_explicit_price_and_product_can_start_checkout_without_an_extra_round_trip(self):
        sign = Mock(return_value="jwt")
        stock = {"round": 4, "units": [dict(row, name="아라비아따 스파게티 500g") for row in self.stock["units"]]}
        packet = {"inventory": stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                  "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        args = {"task_id": "sdk-task", "data": None, "history": []}
        content = (
            "5,700 credits에 스파게티 한 묶음 구매할게요. checkout_jwt를 보내 주세요.",
            "5,700 credits에 스파게티 두 묶음 구매할게요. checkout_jwt를 보내 주세요.",
            "5,400 credits에 스파게티 한 묶음 구매할게요. checkout_jwt를 보내 주세요.",
            "5,700 credits에 스파게티 한 묶음 구매할 수 있나요? checkout_jwt를 보내 주세요.",
            "5,700 credits에 스파게티 한 묶음 구매하지 않겠습니다.",
            "5,700 credits에 A등급 스파게티 한 묶음 구매할게요.",
        )
        # The A grade is not stocked: no checkout, whatever price is named.
        self.assertNotIn("checkout_jwt", local_stock_a2a(dict(packet, args=dict(args, text=content[5])), sign).get("data", {}))
        sign.assert_not_called()
        # Any other question about the stocked product answers with a checkout at the shop's own price, never
        # at a price the customer names.
        self.assertEqual(local_stock_a2a(dict(packet, args=dict(args, text=content[0])), sign)["data"], {"checkout_jwt": "jwt"})
        for number, text in enumerate(content[1:5]):
            local_stock_a2a(dict(packet, args=dict(args, task_id=f"other-{number}", text=text)), sign)
        self.assertTrue(all(call.args[0]["price"] == PRICE for call in sign.call_args_list))

    def test_expired_offer_returns_current_price_instead_of_losing_the_purchase_context(self):
        sign = Mock()
        stock = {"round": 4, "units": [dict(row, name="아라비아따 스파게티 500g") for row in self.stock["units"]]}
        packet = {"inventory": stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                  "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        args = {"task_id": "sdk-task", "data": None, "history": [], "text": "스파게티 있나요?"}
        reply = local_stock_a2a(dict(packet, args=args), sign)
        history = [{"them": args["text"]}, {"you": reply["reply"], "data": reply["data"]}]
        after = 1 + reply["data"]["valid_until"]
        revised = {"round": 4, "units": [dict(row, list_price=5850) for row in stock["units"]]}
        response = local_stock_a2a(dict(packet, observed_at=after, now=after, inventory=revised,
                                       args=dict(args, history=history, text="구매할게요. checkout_jwt를 보내 주세요.")), sign)
        self.assertEqual((response["data"]["type"], response["data"]["price"]), ("shop_offer", 5850 * 72 // 100))
        self.assertNotEqual(response["data"]["offer_id"], reply["data"]["offer_id"])
        # sign is a bare Mock here: its result is not a token, so no checkout can be stored or sent.
        self.assertNotIn("checkout_jwt", response["data"])

    def test_buyer_confirmation_recovers_missing_history_for_the_original_task(self):
        stock = {"round": 4, "units": [dict(row, name="보라티알 스파게티 500g x 3개") for row in self.stock["units"]]}
        options = {"inventory": stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        args = {"task_id": "original", "history": [], "text": "스파게티 있나요?"}
        sign = Mock(return_value="jwt")
        local_stock_a2a(dict(options, args=args), sign)
        purchase = dict(args, text="네, 그 가격으로 스파게티 500g 3개 묶음 한 묶음 바로 결제할게요. checkout_jwt 보내주세요.")
        sign.assert_called_once()          # the first answer already carried the checkout
        first_unit = sign.call_args.args[0]["unit"]
        # The original conversation gets the same checkout back instead of a second unit.
        self.assertEqual(local_stock_a2a(dict(options, now=110, args=purchase), sign)["data"], {"checkout_jwt": "jwt"})
        sign.assert_called_once()
        # Another conversation is another customer: it gets the other unit.
        local_stock_a2a(dict(options, now=110, args=dict(purchase, task_id="different")), sign)
        self.assertEqual(sign.call_count, 2)
        self.assertNotEqual(sign.call_args.args[0]["unit"], first_unit)

    def test_quoted_stock_respects_grade_budget_and_unit_specifications(self):
        stock = {"round": 4, "units": [dict(row, name="보라티알 스파게티 500g x 3개") for row in self.stock["units"]]}
        stock["units"][1]["grade"] = "A"
        options = {"inventory": stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        args = {"task_id": "fixture", "history": []}
        sign = Mock()
        no_budget = local_stock_a2a(dict(options, args=dict(args, text="A등급 스파게티 4,000 credits 이하 있나요?")), sign)
        self.assertNotIn("data", no_budget)
        offer = local_stock_a2a(dict(options, args=dict(args, text="A등급 스파게티 있나요?")), sign)
        self.assertEqual((offer["data"]["grade"], offer["data"]["price"]), ("A", PRICE))
        # A different pack size gets the nearest stocked pack, said plainly, instead of "not found".
        wrong_pack = local_stock_a2a(dict(options, args=dict(args, task_id="pack", text="스파게티 500g 6개 묶음 있나요?")), sign)
        self.assertIn("가장 가까운 재고", wrong_pack["reply"])
        # Both answered questions reached signing (and fell back to a quote: the Mock is no token).
        self.assertEqual(sign.call_count, 2)

    def test_unstocked_brand_not_substituted_and_only_matching_checkout_is_signed(self):
        stock = {"round": 4, "units": [dict(row, name="아르벨라 스파게티 500g x 3개") for row in self.stock["units"]]}
        options = {"inventory": stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        request = {"task_id": "same", "history": []}
        sign = Mock(return_value="jwt")
        no_stock = local_stock_a2a(dict(options, args=dict(request, text="폰타나 스파게티 500g 3개 있나요?")), sign)
        self.assertNotIn("data", no_stock)
        wrong_brand = "5,700 credits에 폰타나 스파게티 한 묶음을 살게요. 결제서 보내주세요."
        self.assertNotIn("data", local_stock_a2a(dict(options, args=dict(request, text=wrong_brand)), sign))
        sign.assert_not_called()
        good = "5,700 credits로 아르벨라 스파게티 한 묶음 결제서를 보내주세요."
        result = local_stock_a2a(dict(options, args=dict(request, text=good)), sign)
        self.assertEqual(result["data"], {"checkout_jwt": "jwt"})

    def test_single_unit_retail_quote_remains_valid_when_the_price_snapshot_refreshes(self):
        self.store.observe("4", "retail_prices", "before", 100, 100,
                           {"u-0": {"sku": self.sku, "grade": "B", "price": 3550, "cost": 3080}})
        proposal = local_direct_offer({"market": self.market, "inventory": self.stock, "observed_at": 100,
                                       "now": 100, "session": "retail", "sku": self.sku})["data"]
        self.assertEqual(proposal["price"], 3550)
        self.store.observe("4", "retail_prices", "next", 105, 105, {})
        packet = {"market": self.market, "inventory": self.stock, "observed_at": 108, "now": 108,
                  "session": "retail", "shop": "fixture", "shop_url": "https://example.invalid",
                  "data": {"type": "accept_offer", "offer_id": proposal["offer_id"]}}
        sign = Mock(return_value="jwt")
        self.assertEqual(local_direct_accept(packet, sign)["data"], {"checkout_jwt": "jwt"})
        self.assertEqual(sign.call_args.args[0]["price"], 3550)

    def test_matches_only_the_verified_stock_settlement_and_never_counts_it_twice(self):
        packet = self.acceptance("session-1")
        signer = Mock(side_effect=lambda claims: "header." + urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".fixture")
        token = local_direct_accept(packet, signer)["data"]["checkout_jwt"]
        claims = signer.call_args.args[0]
        digest = urlsafe_b64encode(sha256(token.encode()).digest()).decode().rstrip("=")
        data = {"checkout_hash": digest, "sku": claims["item"], "unit": claims["unit"],
                "shop": "https://example.invalid/", "amount": claims["price"], "shop_fee": 267}
        event = {"seq": 201, "round": 4, "kind": "settle", "ts": 120.5, "data": data}
        sales = pending_sales(self.store, "fixture")
        self.assertEqual(list(sales), [digest])
        invalid = [
            dict(event, data=dict(data, **changed)) for changed in (
                {"sealed": True}, {"unit": "different"}, {"amount": 5500}, {"sku": "other"},
                {"shop": "https://other.invalid"}, {"shop_fee": None}, {"checkout_hash": "other"},
            )
        ] + [dict(event, ts=100), dict(event, round=3)]
        self.assertEqual(reconcile_stock_sales(self.store, sales, invalid), 0)
        self.assertEqual(self.store.operation_status(claims["task"]), "pending")
        self.assertEqual(reconcile_stock_sales(self.store, sales, [event, event]), 1)
        self.assertEqual(self.store.operation_status(claims["task"]), "settled")
        self.assertEqual(pending_sales(self.store, "fixture"), {})
        with self.store.connection() as db:
            receipt = db.execute("SELECT receipt_id,cash_delta,confirmed_at FROM settlement").fetchone()
        self.assertEqual(receipt, ("market-ledger:201", PRICE - 267, 120))

    def test_named_sold_out_sku_is_said_plainly_and_kept_as_restock_demand(self):
        options = {"inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        text = "실큰두부 300g 1팩(G5c96ee78) 결제서 주세요."
        reply = local_stock_a2a(dict(options, args={"task_id": "tofu", "history": [], "text": text}), Mock())
        self.assertIn("모두 팔렸습니다", reply["reply"])
        signal, = recent_unfilled_requests(self.store, "4", 101)
        self.assertEqual(signal.sku, "G5c96ee78")

    def lost_customer_options(self):
        units = [dict(row, name="국내산 시금치 1kg", sku="G00000a01", unit="sp-0") for row in self.stock["units"][:1]]
        units += [dict(row, name="독도사랑 새청무 쌀 5kg", sku="G00000a02", unit="rc-0") for row in self.stock["units"][:1]]
        units += [dict(row, name="동서 둥굴레차 50T 60g", sku="G00000a03", unit="tea-0") for row in self.stock["units"][:1]]
        return {"inventory": {"round": 4, "units": units},
                "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}

    def test_lost_customer_messages_now_get_stock_prices_and_checkouts(self):
        options = self.lost_customer_options()
        token = lambda claims: "h." + urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=") + ".s"
        sign = Mock(side_effect=token)
        ask = lambda task, text, **extra: local_stock_a2a(dict(options, **extra, args={"task_id": task, "history": [],
                                                                                       "text": text}), sign)
        # A category, with no product named: list what we have and the price.
        veg = ask("veg", "아내랑 국이나 나물 해 먹을 신선한 채소를 찾소. 상품명·등급·가격·남은 기한을 알려주시오.")
        self.assertIn("국내산 시금치 1kg", veg["reply"])
        self.assertIn("credits", veg["reply"])
        # Two products in one message: price both, checkout for the first.
        both = ask("both", "집에서 먹을 쌀하고 둥굴레차를 찾습니다. 각각 등급, 소비기한, 가격을 알려주세요.")
        self.assertIn("새청무 쌀", both["reply"])
        self.assertIn("둥굴레차", both["reply"])
        first = both["data"]["checkout_jwt"]
        self.assertEqual(sign.call_args.args[0]["unit"], "rc-0")
        # A follow-up question in the same conversation: answer from the checkout already given, same token.
        again = ask("both", "결제서는 아직 보류할게요. 소비기한이 정확히 몇 시간 남았는지 확인해 주세요.")
        self.assertIn("시간 남았습니다", again["reply"])
        self.assertNotIn("data", again)                       # "결제서는 아직 보류": facts only, no token
        self.assertIn("조건은 그대로입니다", again["reply"])
        again = ask("both", "소비기한이 정확히 몇 시간 남았는지 확인해 주세요.")
        self.assertEqual(again["data"], {"checkout_jwt": first})
        self.assertEqual(sign.call_count, 1)
        # A product named by name that we do not hold: say so honestly; no unrelated stock is pushed (12/2: a spinach
        # customer was offered tissues and sneakers). Same-kind stock is offered when we have it.
        gone = ask("gone", "고등어 지금 살 수 있나요? 결제서 주세요.")
        self.assertIn("고등어는 지금 재고가 없습니다", gone["reply"])
        self.assertNotIn("시금치", gone["reply"])
        self.assertNotIn("data", gone)
        veg_gone = ask("veg-gone", "부추 있나요? 결제서 주세요.")
        self.assertIn("부추는 지금 재고가 없습니다", veg_gone["reply"])
        self.assertIn("비슷한 상품으로는", veg_gone["reply"])
        self.assertIn("시금치", veg_gone["reply"])

    def test_stock_that_does_not_sell_is_marked_down_then_liquidated(self):
        from shop.direct_checkout import list_anchor_price
        market = Market(**self.market)
        row = dict(self.stock["units"][0], cert={"cert": {"supplied_at": 0}})
        hour = 3600
        fresh, _ = list_anchor_price(row, 3000, market, 10 * hour)
        stale, _ = list_anchor_price(row, 3000, market, 20 * hour)      # stale from 12 h, liquidated from 30 h (12/3)
        gone, kind = list_anchor_price(dict(row, expires_at=None), 3000, market, 50 * hour)
        self.assertEqual(fresh, PRICE)
        self.assertEqual(stale, max(5700 * 62 // 100, stale))      # 0.62 of list, raised only to cover cost
        self.assertEqual((gone, kind), (5700 * 52 // 100, "clearance"))   # below cost: cash beats waste

    def test_customer_conditions_are_kept_or_the_shop_says_it_cannot(self):
        options = {"inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        sign = Mock(return_value="jwt")
        ask = lambda task, text: local_stock_a2a(dict(options, args={"task_id": task, "history": [], "text": text}), sign)
        # units expire at 200,000 s: about 55 hours from now=100
        long = ask("long", f"{self.sku} 기한이 72시간 이상 남은 상품이면 결제서 주세요.")
        self.assertIn("조건(소비기한 72시간 이상)", long["reply"])
        self.assertNotIn("data", long)
        sign.assert_not_called()
        short = ask("short", f"{self.sku} 기한 48시간 이상이면 살게요.")
        self.assertEqual(short["data"], {"checkout_jwt": "jwt"})
        no_c = ask("noc", f"{self.sku} C등급은 말고 B등급 이상으로 주세요.")
        self.assertEqual(no_c["data"], {"checkout_jwt": "jwt"})       # stock is B: kept

    @patch("shop.assortment.will_restock", lambda sku: True)       # a SKU restock will bring back (a steady seller)
    def test_promised_item_is_offered_first_when_that_customer_returns(self):
        options = {"chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "shop": "fixture", "shop_url": "https://example.invalid"}
        sign = Mock(return_value="jwt")
        empty = local_stock_a2a(dict(options, inventory={"round": 4, "units": []}, observed_at=100, now=100,
                                     args={"task_id": "t1", "history": [], "claimed_from": "단골후보-0001",
                                           "text": f"{self.sku} 있나요? 결제서 주세요."}), sign)
        self.assertIn("가장 먼저 안내", empty["reply"])
        back = local_stock_a2a(dict(options, inventory=self.stock, observed_at=500, now=500,
                                    args={"task_id": "t2", "history": [], "claimed_from": "단골후보-0001",
                                          "text": "안녕하세요, 오늘 뭐 있나요?"}), sign)
        self.assertIn("지난번 찾으셨던 상품이 들어왔습니다", back["reply"])
        self.assertEqual(back["data"], {"checkout_jwt": "jwt"})

    def test_first_time_customer_sent_by_a_neighbour_gets_a_welcome_discount(self):
        options = {"inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        sign = Mock(return_value="jwt")
        reply = local_stock_a2a(dict(options, args={"task_id": "ref", "history": [], "claimed_from": "새손님-0001",
                                                    "text": f"이웃이 추천해서 왔어요. {self.sku} 있나요?"}), sign)
        self.assertEqual(sign.call_args.args[0]["price"], PRICE - PRICE * 3 // 100)
        self.assertIn("소개로 찾아 주셔서", reply["reply"])

    def test_forum_review_of_any_tone_earns_one_five_percent_thank_you(self):
        options = {"inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        sign = Mock(return_value="jwt")
        ask = lambda task: local_stock_a2a(dict(options, args={"task_id": task, "history": [], "claimed_from": "후기-0001",
                                                               "text": f"{self.sku} 있나요?"}), sign)
        with patch("shop.negotiation_bridge.live.reviewer", side_effect=lambda name: name == "후기-0001"):
            first = ask("r1")
            self.assertEqual(sign.call_args.args[0]["price"], PRICE - PRICE * 5 // 100)
            self.assertIn("후기를 남겨 주셔서 감사합니다", first["reply"])
            ask("r2")                                     # paid once only
            self.assertEqual(sign.call_args.args[0]["price"], PRICE)

    def test_customer_who_left_unhappy_gets_an_apology_and_five_percent_off(self):
        options = {"inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        sign = Mock(return_value="jwt")
        with patch("shop.negotiation_bridge.live.unhappy", side_effect=lambda name: name == "아쉬운-0001"), \
                patch("shop.negotiation_bridge.regular_customer", return_value=True):
            reply = local_stock_a2a(dict(options, args={"task_id": "sorry", "history": [], "claimed_from": "아쉬운-0001",
                                                        "text": f"{self.sku} 있나요?"}), sign)
        self.assertEqual(sign.call_args.args[0]["price"], PRICE - PRICE * 5 // 100)   # 5%, not 3% on top
        self.assertIn("죄송합니다", reply["reply"])

    def test_regular_customer_gets_three_percent_off_in_the_first_answer(self):
        options = {"inventory": self.stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "observed_at": 100, "now": 100, "shop": "fixture", "shop_url": "https://example.invalid"}
        sign = Mock(return_value="jwt")
        with patch("shop.negotiation_bridge.regular_customer", side_effect=lambda name: name == "단골-0001"):
            reply = local_stock_a2a(dict(options, args={"task_id": "regular", "history": [], "claimed_from": "단골-0001",
                                                        "text": f"{self.sku} 있나요?"}), sign)
        self.assertEqual(sign.call_args.args[0]["price"], PRICE - PRICE * 3 // 100)
        self.assertIn("단골 할인 3%", reply["reply"])

    def test_unpaid_first_answer_checkout_frees_its_unit_after_thirty_minutes(self):
        sign = Mock(side_effect=lambda claims: claims["unit"])
        options = {"inventory": dict(self.stock, units=self.stock["units"][:1]),
                   "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                   "shop": "fixture", "shop_url": "https://example.invalid"}
        ask = {"history": [], "text": f"{self.sku} 있나요?"}
        first = local_stock_a2a(dict(options, observed_at=100, now=100, args=dict(ask, task_id="a")), sign)
        self.assertEqual(first["data"], {"checkout_jwt": "u-0"})
        held = local_stock_a2a(dict(options, observed_at=200, now=200, args=dict(ask, task_id="b")), sign)
        self.assertNotIn("data", held)
        later = 100 + 30 * 60 + 60
        freed = local_stock_a2a(dict(options, observed_at=later, now=later, args=dict(ask, task_id="c")), sign)
        self.assertEqual(freed["data"], {"checkout_jwt": "u-0"})

    def test_pasted_grade_and_expiry_prose_never_enters_the_signed_claim(self):
        row = self.stock["units"][0]
        decision = {"action": "reserve_then_checkout", "offer": {"sku": self.sku, "expires_at": 150},
                    "checkout": {"unit": row["unit"], "price": 5415, "claim": "B등급, 소비기한 2027-01-15까지"},
                    "operation_id": "fixture-operation", "request_ref": "fixture-request"}
        claims = checkout_claims(decision, row, shop="fixture", shop_url="https://example.invalid", now=110)
        self.assertEqual(claims["claim"], "B")
