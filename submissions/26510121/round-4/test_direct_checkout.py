from concurrent.futures import ThreadPoolExecutor
from base64 import urlsafe_b64encode
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from shop.negotiation_bridge import (
    checkout_claims, local_direct_accept, local_direct_market, local_direct_offer, local_stock_a2a,
    record_verified_settlement,
)
from shop.policy import Market
from shop.settlement import pending_sales, reconcile_stock_sales
from shop.store import Store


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
                                              "list_price": 5700, "expires_at": 5000} for n in range(2)]}
        self.market = asdict(Market("4", 100, 241, 500, 100, 210, 70_000, 0, 10_000))

    def offered(self, session):
        return local_direct_offer({"market": self.market, "inventory": self.stock, "observed_at": 100, "now": 100,
                                   "session": session, "sku": self.sku})["data"]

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
        self.assertIn("확인하고 있습니다", local_direct_accept(same_session, sign)["reply"])
        sign.assert_called_once()
        claims = sign.call_args.args[0]
        self.assertEqual((claims["item"], claims["price"], claims["claim"]), (self.sku, 5700, "B"))
        self.assertTrue(record_verified_settlement(epoch="4", session="session-1", operation_id=claims["task"],
                                                   receipt="fixture-receipt", cash_delta=5433, confirmed_at=120))

    def test_cross_session_ambiguous_consent_stale_inventory_and_changed_price_cannot_sign(self):
        packet = self.acceptance("session-1")
        sign = Mock()
        self.assertTrue(local_direct_accept(dict(packet, session="other"), sign)["defer"])
        self.assertTrue(local_direct_accept(dict(packet, data=None, text="5천이면 구매하겠습니다", prior_offer_id=packet["data"]["offer_id"]), sign)["defer"])
        self.assertNotIn("checkout_jwt", local_direct_accept(dict(packet, observed_at=80), sign).get("data", {}))
        changed = {"round": 4, "units": [dict(row, list_price=5800) for row in self.stock["units"]]}
        self.assertNotIn("checkout_jwt", local_direct_accept(dict(packet, inventory=changed), sign).get("data", {}))
        sign.assert_not_called()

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
        self.assertEqual(reply["data"]["sku"], self.sku)
        self.assertIn("아라비아따 스파게티", reply["reply"])
        for text in ("소면 있나요?", "스테인리스 냄비 있나요?", "스파게티 소스 있나요?"):
            missing = local_stock_a2a(dict(options, args=dict(args, text=text)), sign)
            self.assertIn("총예산", missing["reply"])
            self.assertNotIn("data", missing)
        self.assertTrue(local_stock_a2a(dict(options, args=dict(args, text="스파게티 두 개 있나요?")), sign)["defer"])
        self.assertIn("주문 번호", local_stock_a2a(dict(options, args=dict(args, text="스파게티 환불")), sign)["reply"])
        sign.assert_not_called()
        history = [{"them": args["text"]}, {"you": reply["reply"], "data": reply["data"]}]
        result = local_stock_a2a(dict(options, args=dict(args, history=history, text="네, 구매하겠습니다.")), sign)
        self.assertEqual(result["data"], {"checkout_jwt": "jwt"})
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
        for text in content[1:]:
            response = local_stock_a2a(dict(packet, args=dict(args, text=text)), sign)
            self.assertNotIn("checkout_jwt", response.get("data", {}), text)
        sign.assert_not_called()
        self.assertEqual(local_stock_a2a(dict(packet, args=dict(args, text=content[0])), sign)["data"], {"checkout_jwt": "jwt"})
        sign.assert_called_once()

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
        self.assertEqual((response["data"]["type"], response["data"]["price"]), ("shop_offer", 5850))
        self.assertNotEqual(response["data"]["offer_id"], reply["data"]["offer_id"])
        sign.assert_not_called()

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
        self.assertEqual(receipt, ("market-ledger:201", 5433, 120))

    def test_pasted_grade_and_expiry_prose_never_enters_the_signed_claim(self):
        row = self.stock["units"][0]
        decision = {"action": "reserve_then_checkout", "offer": {"sku": self.sku, "expires_at": 150},
                    "checkout": {"unit": row["unit"], "price": 5415, "claim": "B등급, 소비기한 2027-01-15까지"},
                    "operation_id": "fixture-operation", "request_ref": "fixture-request"}
        claims = checkout_claims(decision, row, shop="fixture", shop_url="https://example.invalid", now=110)
        self.assertEqual(claims["claim"], "B")
