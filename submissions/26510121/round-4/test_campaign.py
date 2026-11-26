from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from shop.campaign import campaign_post, clearance_price
from shop.negotiation_bridge import (
    checkout_payload, local_campaign_accept, local_campaign_availability, local_campaign_batch, local_campaign_post,
    local_campaign_prices, local_conversion_campaign, local_stock_a2a, record_verified_settlement, remember_checkout,
)
from shop.policy import Market
from shop.presence import PublicItem
from shop.store import Conflict, Store


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.market = Market("4", 100, 500, 700, 100, 210, 100_000, 0, 10_000)
        self.item = PublicItem("G3314c8d9", "스파게티 500g × 3팩", 2, 100, 120, "inventory:fixture", 5700, "B")
        self.context = {"card_url": "https://example.invalid/card", "event_ref": "village:fixture",
                        "sale_active": True, "valid_until": 310}

    def stock(self, count):
        units = [{"unit": f"unit-{i}", "sku": self.item.sku, "name": self.item.name, "grade": "B",
                  "cost": 3000, "list_price": 5700, "expires_at": 320 + i} for i in range(count)]
        return {"round": 4, "units": units}

    def test_timed_clearance_does_not_lose_money_and_uses_the_best_safe_tier(self):
        terms = {"now": 110, "regular_price": 5700, "valid_until": 200}
        self.assertEqual(clearance_price(self.market, **terms, landed_cost=3000), 4845)
        self.assertEqual(clearance_price(self.market, **terms, landed_cost=4700), 5130)
        self.assertIsNone(clearance_price(self.market, **terms, landed_cost=5300))

    def test_promotions_need_fresh_stock_and_real_discount_and_respect_forum_gap(self):
        self.assertIsNone(campaign_post("flash", [self.item], 110, **self.context))
        context = dict(self.context, live_prices={self.item.sku: 5415})
        post = campaign_post("flash", [self.item], 110, **context)
        self.assertTrue(post["text"].startswith("[마감임박]"))
        self.assertNotIn("3팩", post["text"])
        self.assertNotIn("2묶음", post["text"])
        self.assertIn("할인 종료", post["text"])
        self.assertIn("5,415 credits (기준가 5,700)", post["text"])
        self.assertIsNone(campaign_post("flash", [self.item], 110, **context, previous_fingerprints=(post["fingerprint"],)))
        self.assertIsNone(campaign_post("flash", [self.item], 122, **context))
        self.assertIsNone(campaign_post("flash", [self.item], 110, **context, last_published_at=105))
        self.assertIsNone(campaign_post("market_day", [self.item], 110, **self.context))
        self.assertIn("장날 행사", campaign_post("market_day", [self.item], 110, **self.context, market_day=True)["text"])

    def test_refund_promise_is_emitted_only_when_funded_and_payable(self):
        packet = {"market": asdict(self.market), "now": 110, "kind": "goodwill", "items": [asdict(self.item)],
                  "refund_readiness": {"payout_ready": False, "service_until": 400_000,
                                       "exposure": 0, "new_offer_prices": [5700, 5700]}, **self.context}
        self.assertIsNone(local_campaign_post(packet))
        packet["refund_readiness"]["payout_ready"] = True
        self.assertIn("72시간 이내 사유와 관계없이", local_campaign_post(packet)["text"])

    def test_promotion_uses_the_same_registered_price_and_its_actual_end(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "campaign.db")
            store.initialize()
            market = asdict(self.market)
            sku = self.item.sku
            inventory = self.stock(3)
            inventory["units"][-1]["cost"] = 5300
            terms = {"market": market, "now": 100, "event_ref": "promotion:1", "sku": sku,
                     "inventory": inventory, "observed_at": 100, "price": 5415, "valid_until": 119}
            post = {"market": market, "now": 110, "kind": "flash", "items": [asdict(self.item)],
                    "inventory": inventory, "inventory_observed_at": 108, **self.context}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertIsNone(local_campaign_post(post))
                self.assertEqual(local_campaign_batch(terms)["available"], 2)
                self.assertEqual(local_campaign_prices({"epoch": "4", "skus": [sku], "now": 110}), {sku: 5415})
                self.assertEqual(local_campaign_post(post)["expires_at"], 119)
                self.assertNotIn("2묶음", local_campaign_post(post)["text"])
                public = local_campaign_availability({"epoch": "4", "inventory": inventory, "now": 110, "text": f"{sku} 재고"})
                self.assertIn("2개, B등급, 할인가 5415", public["reply"])
                self.assertIn("1개, B등급, 기준가 5700", public["reply"])
                self.assertIsNone(local_campaign_post(dict(post, now=119)))

    def test_conversion_campaign_registers_the_advertised_price_in_live_checkout_store(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "campaign.db")
            store.initialize()
            stock = self.stock(3)
            for row in stock["units"]:
                row["expires_at"] = 2000
            stock["units"][2]["cost"] = 5300
            packet = {"inventory": stock, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                      "observed_at": 100, "now": 100, "sku": self.item.sku, "card_url": "https://example.invalid/card"}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                ready = local_conversion_campaign(packet)
                self.assertEqual((ready["action"], ready["available"], ready["price"]), ("ready", 2, 5415))
                text = ready["post"]["text"]
                self.assertTrue(text.startswith("[마감임박]"))
                self.assertIn("5,415 credits", text)
                self.assertNotIn("3팩", text)
                # A 429 retry reuses the original discount window and forum copy.
                retry = local_conversion_campaign(dict(packet, now=101, observed_at=101))
                self.assertEqual(retry["action"], "ready")
                self.assertEqual(retry["valid_until"], ready["valid_until"])
                self.assertEqual(retry["post"]["text"], text)
                self.assertEqual(retry["post"]["fingerprint"], ready["post"]["fingerprint"])
                sign = Mock(return_value="jwt")
                response = local_stock_a2a(dict(packet, shop="fixture", shop_url="https://example.invalid",
                                                args={"task_id": "customer", "history": [], "data": None,
                                                      "text": "5,415 credits에 스파게티 한 묶음 구매할게요."}), sign)
                self.assertEqual(response["data"], {"checkout_jwt": "jwt"})
                self.assertEqual(sign.call_args.args[0]["price"], 5415)
                self.assertEqual(sign.call_args.args[0]["unit"], "unit-0")

    def test_seven_buyers_can_reserve_seven_distinct_packs_at_the_advertised_price(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "campaign.db")
            store.initialize()
            market, sku, inventory = asdict(self.market), self.item.sku, self.stock(7)
            batch = {"market": market, "now": 100, "event_ref": "promo:seven", "sku": sku,
                     "inventory": inventory, "observed_at": 100, "price": 5415, "valid_until": 190}
            packet = {"market": market, "now": 110, "inventory": inventory, "inventory_observed_at": 110,
                      "sku": sku, "accepted_price": 5415, "offer_expires_at": 160, "explicit_acceptance": True,
                      "shop": "fixture", "shop_url": "https://example.invalid"}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertEqual(local_campaign_batch(batch)["available"], 7)
                offers = [dict(packet, session=f"buyer-{i}", offer_id=f"offer-{i}") for i in range(7)]
                with ThreadPoolExecutor(max_workers=7) as workers:
                    accepted = list(workers.map(local_campaign_accept, offers))
                self.assertEqual({row["claims"]["unit"] for row in accepted}, {f"unit-{i}" for i in range(7)})
                self.assertTrue(all(row["claims"]["price"] == 5415 for row in accepted))
                self.assertEqual(local_campaign_accept(offers[0])["operation_id"], accepted[0]["operation_id"])
                self.assertEqual(local_campaign_accept(dict(packet, session="extra", offer_id="offer-8"))["action"], "sold_out")
                operation = accepted[0]["operation_id"]
                self.assertEqual(checkout_payload(operation, 111)["action"], "sign_once")
                self.assertTrue(remember_checkout(operation, "fixture-jwt"))
                self.assertEqual(local_campaign_accept(offers[0]), {"action": "reuse", "checkout_jwt": "fixture-jwt"})
                receipt = {"epoch": "4", "session": "buyer-0", "operation_id": operation, "receipt": "fixture-receipt",
                           "cash_delta": 5151, "confirmed_at": 112}
                with self.assertRaises(Conflict):
                    record_verified_settlement(**dict(receipt, session="wrong-buyer"))
                self.assertTrue(record_verified_settlement(**receipt))
                self.assertFalse(record_verified_settlement(**receipt))
