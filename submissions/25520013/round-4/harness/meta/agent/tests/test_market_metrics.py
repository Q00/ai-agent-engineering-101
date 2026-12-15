"""Fixtures for public settlement measurements and demand attribution."""
import math
import unittest

import digest
from market_metrics import HOUR, measure_market


T = 200 * HOUR + 1200
OURS = "lee-sungsoo"


def event(seq, minutes, kind="settle", **data):
    return {"seq": seq, "ts": T + minutes * 60, "kind": kind, "data": data}


def ask(minutes, buyer, stock, offers=(), signed=False):
    return {"ts": T + minutes * 60, "from": buyer, "q": stock, "skus_offered": offers, "order_signed": signed}


class MarketMetrics(unittest.TestCase):
    def test_share_se_and_hourly_unique_buyers_with_sealed_link(self):
        events = [
            event(1, -500, buyer="old", shop=OURS, amount=100),
            event(2, -110, buyer="alice", shop=OURS, amount=300),
            event(3, -100, buyer="alice", shop=OURS, amount=100),
            event(4, -80, buyer="bob", shop="rival", amount=400),
            event(5, -70, "order", order="o1", buyer="carol"),
            event(6, -60, order="o1", shop=OURS, sealed=True),
            event(7, -20, shop=OURS, sealed=True),
            event(8, 0, shop=OURS, buyer="cut", amount=200),
        ]
        data = measure_market(events + [events[2]], [], [], T, T - 12 * HOUR)
        current = data["shares"]["3h"]
        self.assertEqual(current["count"]["ours"], 4)
        self.assertEqual(current["count"]["total"], 5)
        self.assertAlmostEqual(current["count"]["se"], math.sqrt(.8 * .2 / 5))
        self.assertEqual(current["revenue"]["ours"], 400)
        self.assertEqual(current["revenue"]["total"], 800)
        self.assertEqual(current["revenue"]["unpriced"], 2)
        self.assertAlmostEqual(current["revenue"]["se"], math.sqrt(1.5 * (150**2 + 50**2 + 200**2)) / 800)
        self.assertEqual(data["shares"]["12h"]["count"]["total"], 6)
        self.assertEqual(data["unique_buyers"][-1], {"end": T, "ours": 2, "market": 3, "ours_unlinked": 1})
        self.assertEqual(len(data["unique_buyers"]), 10)
        self.assertEqual(len(digest.s_market_metrics({"market_metrics": data})), 3)

    def test_lost_reasons_dedup_own_purchase_pending_and_cutoff(self):
        inquiries = [
            ask(-200, "stockout", {"rice": 0}), ask(-198, "stockout", {"rice": 0}),
            ask(-190, "signed", {"rice": 5}, ("rice",), True),
            ask(-185, "unsigned", {"egg": 2}, ("rice", "egg"), True),
            ask(-180, "noncarry", {"soap": 0}),
            ask(-180, "bought_from_us", {"rice": 1}, ("rice",), True),
            ask(-180, "sealed", {"rice": 1}, ("rice",)),
            ask(-35, "pending", {"rice": 1}, ("rice",)),
            ask(-125, "late", {"rice": 0}),
        ]
        events = [
            event(1, -100, buyer="stockout", shop="rival", sku="rice", amount=150),
            event(2, -90, buyer="signed", shop="rival", sku="rice", amount=200),
            event(3, -90, buyer="unsigned", shop="rival", sku="egg", amount=300),
            event(4, -80, buyer="noncarry", shop="rival", sku="soap", amount=400),
            event(5, -80, buyer="bought_from_us", shop="rival", sku="rice", amount=500),
            event(6, -75, buyer="bought_from_us", shop=OURS, sku="rice", amount=450),
            event(7, -82, "order", buyer="sealed", order="hidden"),
            event(8, -81, order="hidden", shop="rival", sealed=True),
            event(9, -15, buyer="pending", shop="rival", sku="rice", amount=123),
            event(10, -4, buyer="late", shop="rival", sku="rice", amount=900),
        ]
        result = measure_market(events + [events[0]], inquiries,
                                [{"ts": T - 6 * HOUR, "bought": [{"sku": "rice"}]}], T, T - 12 * HOUR)
        lost = result["lost_sales"]
        self.assertEqual(lost["mature_inquiries"], 8)
        self.assertEqual(lost["telemetry_rows"], 8)
        self.assertEqual({k: (v["count"], v["amount"], v["unpriced"]) for k, v in lost["by_reason"].items()},
                         {"stockout": (1, 150, 0), "offered_checkout": (1, 200, 0),
                          "offered_no_checkout": (1, 300, 0), "not_carried": (1, 400, 0),
                          "unclassified": (1, 0, 1)})

    def test_incomplete_window_and_missing_prices_are_visible(self):
        d = measure_market([], [], [], T, T - 4 * HOUR)
        self.assertNotIn("12h", d["shares"])
        self.assertIsNone(d["shares"]["3h"]["revenue"]["share"])
        self.assertIsNone(d["lost_sales"])
