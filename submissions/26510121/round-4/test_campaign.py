import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from shop.campaign import campaign_post, campaign_terms, clearance_price
from shop.competition import update_trade_evidence
from shop.negotiation_bridge import (
    checkout_payload, local_campaign_accept, local_campaign_availability, local_campaign_batch, local_campaign_post,
    local_campaign_prices, local_competitive_campaign, local_conversion_campaign, local_public_prices, local_stock_a2a,
    record_verified_settlement, remember_checkout,
)
from shop.policy import Market
from shop.presence import PublicItem, card_description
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
                # The everyday price near expiry (0.60 of list) undercuts the advertised 5,415: the customer pays less.
                self.assertEqual(sign.call_args.args[0]["price"], 5700 * 60 // 100)
                self.assertEqual(sign.call_args.args[0]["unit"], "unit-0")

    def test_competitive_price_uses_paid_comparables_and_the_same_eligible_checkout_units(self):
        sku = self.item.sku
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "campaign.db")
            store.initialize()
            inventory = self.stock(4)
            for row in inventory["units"]:
                row.update(expires_at=2000, name="스파게티 500g × 3팩")
            inventory["units"][2]["cost"] = 3100  # Positive before renewal fees, negative after them.
            inventory["units"][3].update(grade="C", cost=1600)
            shops = [{"name": name, "url": f"https://{name}.invalid"} for name in ("us", "a", "b")]
            valid = [{"seq": index, "round": 4, "ts": 95.5, "kind": "settle",
                      "data": {"sku": sku, "grade": "B", "shop": f"https://{seller}.invalid/",
                               "amount": amount}}
                     for index, seller, amount in ((1, "a", 3550), (2, "a", 3500), (3, "b", 3450))]
            exclusions = [dict(valid[0], seq=4, data=dict(valid[0]["data"], grade="C", amount=2000)),
                          dict(valid[0], seq=5, data=dict(valid[0]["data"], sealed=True, amount=2000)),
                          dict(valid[0], seq=6, data=dict(valid[0]["data"], shop="https://us.invalid", amount=1000))]
            supply = {"kind": "supply", "round": 4, "ts": 70, "data": {
                "shop": "us", "sku": sku, "qty": 4, "total": 10_700, "storage": 440, "fees": 0,
                "units": [row["unit"] for row in inventory["units"]],
            }}
            packet = {"inventory": inventory, "chain": {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420},
                      "observed_at": 100, "now": 100, "shop": "us", "card_url": "https://us.invalid/card",
                      "ledger": [*valid, *exclusions, valid[0]], "shops": {"shops": shops}, "supply_ledger": [supply],
                      "posts": [{"id": 8, "author": "buyer", "role": "buyer", "round": 4,
                                 "ts": 98, "text": f"{sku} 구합니다"},
                                {"id": 9, "author": "rival", "role": "shop", "round": 4,
                                 "ts": 99, "text": f"{sku} 1,000 credits 특가"}]}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                self.assertEqual(local_competitive_campaign(dict(packet, ledger=valid[:2]))["action"], "no_competitive_batch")
                self.assertEqual(local_competitive_campaign(dict(packet, supply_ledger=[]))["action"], "no_competitive_batch")
                check = local_competitive_campaign(packet)
                self.assertEqual((check["action"], check["price"], check["available"]), ("preview", 3449, 2))
                self.assertEqual(check["comparison"]["refs"], [1, 2, 3])
                self.assertEqual((check["buyer_request_refs"], check["rival_notice_ids"]), ([8], [9]))
                self.assertEqual(campaign_terms(store, "4", [sku], 100), {})
                ready = local_competitive_campaign(dict(packet, activate=True))
                self.assertEqual(ready["action"], "ready")
                self.assertIn("3,449 credits", ready["post"]["text"])
                self.assertNotIn("3팩", ready["post"]["text"])
                term = campaign_terms(store, "4", [sku], 100)[sku]
                self.assertEqual(term["unit_ids"], ["unit-0", "unit-1"])
                prices = local_public_prices(inventory, 100)
                self.assertIn("3,449 credits", card_description([self.item], 100, active_prices=prices))
                # After the campaign ends the card falls back to the everyday list-anchored price, never the campaign's.
                after = local_public_prices(inventory, ready["valid_until"])
                self.assertTrue(after and all(row["price"] != 3449 for row in after))
                changed_grade = dict(inventory, units=[dict(row, grade="C") for row in inventory["units"]])
                self.assertTrue(all(row["grade"] == "C" for row in local_public_prices(changed_grade, 100)))
                sign = Mock(return_value="jwt")
                request = dict(packet, shop_url="https://us.invalid", args={
                    "task_id": "sale", "history": [], "data": None, "text": "3,449 credits에 스파게티 한 묶음 구매할게요.",
                })
                self.assertEqual(local_stock_a2a(request, sign)["data"], {"checkout_jwt": "jwt"})
                self.assertLessEqual(sign.call_args.args[0]["price"], 3449)

    def test_trade_evidence_cache_keeps_the_original_receipts_and_reads_only_new_pages(self):
        unit = {"seq": 1, "ts": 10, "kind": "supply", "round": 4,
                "data": {"shop": "us", "sku": self.item.sku, "qty": 1, "units": ["u"], "total": 2500,
                         "storage": 12, "fees": 0, "tx_hash": "discard-transaction-details"}}
        settle = {"seq": 2, "ts": 100.5, "kind": "settle", "round": 4,
                  "data": {"shop": "other", "sku": self.item.sku, "grade": "B", "amount": 4000,
                           "buyer": "discard-buyer-identity"}}
        fetch = Mock(side_effect={"/api/ledger?after=-1": [settle], "/api/ledger?after=0": [unit, settle]}.__getitem__)
        saved = update_trade_evidence(fetch, {}, own_shop="us", now=100)
        self.assertEqual((saved["cursor"], len(saved["sales"]), len(saved["supply"])), (2, 1, 1))
        self.assertNotIn("discard-", repr(saved))
        next_event = dict(settle, seq=3, ts=90_000)
        fetch = Mock(side_effect={"/api/ledger?after=-1": [next_event], "/api/ledger?after=2": [next_event]}.__getitem__)
        refreshed = update_trade_evidence(fetch, saved, own_shop="us", now=90_000)
        self.assertEqual((refreshed["cursor"], len(refreshed["sales"]), len(refreshed["supply"])), (3, 1, 1))
        self.assertEqual([entry.args[0] for entry in fetch.call_args_list],
                         ["/api/ledger?after=-1", "/api/ledger?after=2"])
        fetch = Mock(side_effect=[[dict(next_event, seq=5)], [dict(next_event, seq=5)]])
        with self.assertRaises(ValueError):
            update_trade_evidence(fetch, refreshed, own_shop="us", now=90_001)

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
