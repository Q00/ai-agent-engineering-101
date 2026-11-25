from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from shop.negotiation_bridge import checkout_claims, local_direct_accept, local_direct_market, local_direct_offer, record_verified_settlement
from shop.policy import Market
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

    def test_pasted_grade_and_expiry_prose_never_enters_the_signed_claim(self):
        row = self.stock["units"][0]
        decision = {"action": "reserve_then_checkout", "offer": {"sku": self.sku, "expires_at": 150},
                    "checkout": {"unit": row["unit"], "price": 5415, "claim": "B등급, 소비기한 2027-01-15까지"},
                    "operation_id": "fixture-operation", "request_ref": "fixture-request"}
        claims = checkout_claims(decision, row, shop="fixture", shop_url="https://example.invalid", now=110)
        self.assertEqual(claims["claim"], "B")
