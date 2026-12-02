import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from retail_watch import refresh
from shop.negotiation_bridge import local_direct_accept, local_direct_offer, local_public_prices
from shop.policy import Market
from shop.store import Store


class RetailWatchTests(unittest.TestCase):
    def test_public_refresh_reaches_direct_checkout_and_stale_evidence_never_restores_list_price(self):
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "state.sqlite")
            store.initialize()
            sku = "G08f8a849"
            units = [{"unit": "rice", "sku": sku, "grade": "B", "cost": 12316, "list_price": 20900},
                     {"unit": "too-costly", "sku": sku, "grade": "B", "cost": 15000, "list_price": 20900}]
            directory = {"shops": [{"name": "own", "stock": {sku: 2}}, {"name": "shop-a"}, {"name": "shop-b"}]}
            ledger = [{"seq": seq, "ts": 95, "round": 4, "kind": "settle",
                       "data": {"shop": name, "sku": sku, "grade": "B", "amount": price}}
                      for seq, (name, price) in enumerate((("shop-a", 13000), ("shop-b", 14090), ("shop-a", 15100)), 1)]
            for seq, unit in enumerate(units, 4):
                ledger.append({"seq": seq, "ts": 90, "round": 4, "kind": "supply",
                               "data": {"shop": "own", "sku": sku, "qty": 1, "total": unit["cost"],
                                        "units": [unit["unit"]], "storage": 30, "fees": 10}})
            rules = {"from_round": 4, "market_fee_bps": 100, "network_fee_credits": 420}
            paths = {"/api/shops": directory, "/api/chain": rules,
                     "/api/ledger?after=-1": ledger[-1:], "/api/ledger?after=0": ledger}
            with patch("retail_watch.time.time", return_value=100), patch("builtins.print"):
                refresh(store, paths.__getitem__, {}, "own")
            market = asdict(Market("4", 100, 115, 300, 100, 210, 70000, 0, 0))
            packet = {"market": market, "inventory": {"round": 4, "units": units}, "observed_at": 100,
                      "now": 100, "session": "customer", "sku": sku}
            with patch("shop.negotiation_bridge.prepare_store", return_value=store):
                offer = local_direct_offer(packet)["data"]
                self.assertEqual(offer["price"], 13385)
                self.assertEqual(local_public_prices(packet["inventory"], 100),
                                 [{"sku": sku, "grade": "B", "price": 13385, "valid_until": 280, "retail": True}])
                self.assertEqual(local_direct_offer(dict(packet, budget=12000)), {"defer": True})
                sign = Mock(return_value="fixture-jwt")
                acceptance = {key: value for key, value in packet.items() if key != "sku"}
                result = local_direct_accept(dict(acceptance, shop="own", shop_url="https://fixture.invalid",
                                                  data={"type": "accept_offer", "offer_id": offer["offer_id"]}), sign)
                self.assertEqual(result["data"]["checkout_jwt"], "fixture-jwt")
                self.assertEqual((sign.call_args.args[0]["unit"], sign.call_args.args[0]["price"]), ("rice", 13385))
                # The reserved rice unit drops off the card; only the other unit's own price remains.
                self.assertTrue(all(row["price"] != 13385 for row in local_public_prices(packet["inventory"], 100)))
                late_market = dict(market, observed_at=2000, valid_until=2015, closes_at=2180)
                # Without fresh market evidence the costly unit is still priced from its list price when that pays,
                # never at the full list price and never above 0.80 of it.
                late = local_direct_offer(dict(packet, market=late_market, now=2000, observed_at=2000,
                                               inventory={"round": 4, "units": units[1:]}))["data"]
                self.assertLessEqual(late["price"], 20900 * 80 // 100)
                self.assertGreater(Market(**late_market).net_sale(late["price"]), 15000)


if __name__ == "__main__":
    unittest.main()
