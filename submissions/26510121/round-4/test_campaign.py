from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from shop.campaign import campaign_post, clearance_price
from shop.negotiation_bridge import local_campaign_post, local_campaign_price, local_campaign_prices
from shop.policy import Market
from shop.presence import PublicItem
from shop.store import Store


class CampaignTests(unittest.TestCase):
    def setUp(self):
        self.market = Market("4", 100, 500, 700, 100, 210, 100_000, 0, 10_000)
        self.item = PublicItem("G3314c8d9", "스파게티 500g × 3팩", 2, 100, 120, "inventory:fixture", 5700, "B")
        self.context = {"card_url": "https://example.invalid/card", "event_ref": "village:fixture",
                        "sale_active": True, "valid_until": 310}

    def test_timed_clearance_does_not_lose_money_and_uses_the_best_safe_tier(self):
        terms = {"now": 110, "regular_price": 5700, "valid_until": 200}
        self.assertEqual(clearance_price(self.market, **terms, landed_cost=3000), 4845)
        self.assertEqual(clearance_price(self.market, **terms, landed_cost=4700), 5130)
        self.assertIsNone(clearance_price(self.market, **terms, landed_cost=5300))

    def test_promotions_need_fresh_stock_and_real_discount_and_respect_forum_gap(self):
        self.assertIsNone(campaign_post("flash", [self.item], 110, **self.context))
        context = dict(self.context, live_prices={self.item.sku: 5415})
        post = campaign_post("flash", [self.item], 110, **context)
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
            terms = {"market": market, "now": 100, "event_ref": "promotion:1", "sku": sku,
                     "regular_price": 5700, "price": 5415, "landed_cost": 3000, "valid_until": 119}
            post = {"market": market, "now": 110, "kind": "flash", "items": [asdict(self.item)], **self.context}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertIsNone(local_campaign_post(post))
                self.assertTrue(local_campaign_price(terms))
                self.assertEqual(local_campaign_prices({"epoch": "4", "skus": [sku], "now": 110}), {sku: 5415})
                self.assertEqual(local_campaign_post(post)["expires_at"], 119)
                self.assertIsNone(local_campaign_post(dict(post, now=119)))
