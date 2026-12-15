"""Offline coverage for the competitive table, digest and decision record."""
import json
from pathlib import Path
import tempfile
import unittest

import competitor
import digest
import scoring


END = 200000
BOARD = [{"rank": None, "name": "Unranked"}, {"rank": 2, "name": "our-neighbor"}, {"rank": 1, "name": "Leader"}]


def event(seq, kind, **data):
    return {"seq": seq, "ts": END - 100, "kind": kind, "data": data}


def sample():
    ours = competitor.OURS
    events = [
        dict(event(1, "join", name="Leader", url="https://old"), ts=END - competitor.DAY - 1),
        event(2, "supply", shop=ours, sku="rice", qty=2, total=20),
        event(3, "supply", shop=ours, sku="rice", qty=1, total=16),
        event(4, "supply", shop="Leader", sku="rice", qty=2, total=24),
        event(5, "settle", shop=ours, sku="rice", name="쌀" * 100, grade="B", amount=500),
        event(6, "settle", shop="https://old", sku="rice", grade="B", amount=700),
        event(7, "settle", shop="https://new", sku="rice", grade="B", amount=800),
        event(8, "settle", shop="https://new", sku="rice", grade="A", amount=900),
        event(9, "settle", shop="https://new", sealed="opaque", sku="rice", grade="B", amount=1000),
        event(10, "settle", shop="Outside", sku="rice", grade="B", amount=600),
    ]
    return competitor.measure(events + [events[6]], END, BOARD,
                              [{"name": "Leader", "url": "https://new", "stock": {"rice": 3}},
                               {"name": ours, "stock": {}}])


class CompetitorTest(unittest.TestCase):
    def test_prices_supply_aliases_stock_and_sealed(self):
        data = sample()
        self.assertIsNone(data["leader"]["cash_gap"])
        self.assertEqual(data["sealed_sales"], {"Leader": 1})
        row, = competitor.priorities(data)
        self.assertEqual((row["grade"], row["shop"], row["own"]["sales"], row["rival"]["sales"]),
                         ("B", "Leader", 1, 2))
        self.assertEqual(row["rival"]["mean_price"], 750)
        self.assertEqual(row["rival"]["median_price"], 750)
        self.assertEqual(row["own"]["estimated_unit_cost"], 12)
        self.assertEqual(row["rival"]["stock_sku_units"], 3)
        self.assertEqual(row["own"]["stock_sku_units"], 0)
        self.assertAlmostEqual(row["estimated_cash_contribution_gap"], 247.5)
        self.assertIn("Outside", {r["shop"] for r in data["products"]})

    def test_requires_24_hour_coverage(self):
        self.assertEqual(competitor.measure([event(1, "settle")], END, [], []), {})

    def test_digest_byte_budget(self):
        with tempfile.TemporaryDirectory() as c:
            Path(c, "measure.json").write_text(json.dumps({"competition": sample()}))
            Path(c, "queue.json").write_text(json.dumps({"entries": [{"version": "v1.1", "what": "가" * 10000}]}))
            result = digest.compact(c, END, "live")
            self.assertLess(len(result.encode("utf-8")), 6000)
            self.assertIn("rice B / Leader", result)
            self.assertIn("1→2", result)
            self.assertIn("가격 미상 우리 0건 / 1위 1건", result)

    def test_decision_record_validates_measured_gap(self):
        data = sample()
        raw = {"cash_gap": None, "visible_cash_gap": round(data["leader"]["visible_cash_gap"]),
               "items": [{"sku": "rice", "grade": "B"}], "response": "24시간 판매와 추정 마진 비교"}
        gaps = []
        self.assertEqual(scoring.record_gap(raw, data, gaps)["response"], raw["response"])
        self.assertEqual(gaps, [])
        scoring.record_gap(dict(raw, cash_gap=0, items=[]), data, gaps)
        self.assertEqual(len(gaps), 2)
        _, gaps = scoring.record({"gap": raw, "check": {"metric": "share_3h_pct", "after_hours": 6}},
                                 {}, END, competition=data)
        self.assertTrue(any("uses a 3 h outcome" in gap for gap in gaps))
