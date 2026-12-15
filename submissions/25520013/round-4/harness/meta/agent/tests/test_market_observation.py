import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from harness import health, market_observation as observation
from market_metrics import OURS


NOW = 1500000000
FIRST = "first"
EIGHTH = "eighth"
SKU = "G08f8a849"


def event(seq, kind, time, shop=OURS, **data):
    return dict(seq=seq, ts=time, kind=kind, data=dict(shop=shop, **data))


class MarketObservationTest(unittest.TestCase):
    def test_rank_gaps_handle_public_and_sealed_sales(self):
        events = [
            event(1, "supply", NOW - 120, sku=SKU, qty=3),
            event(2, "settle", NOW - 80, sku=SKU, amount=14000),
            event(3, "supply", NOW - 60, FIRST, sku="G1", qty=25),
            event(4, "settle", NOW - 50, "https://first.example", sealed=True),
            event(5, "settle", NOW - 49, EIGHTH, amount=23000),
        ]
        board = [dict(rank=rank, name=name) for rank, name in [(1, FIRST), (8, EIGHTH), (11, OURS)]]
        shops = [dict(url="https://first.example", name=FIRST)]
        balances = {FIRST: {"credits": 90000}, EIGHTH: {"credits": 60000}, OURS: {"credits": 40000}}
        result = observation.throughput(events, board, shops, balances, NOW, True)
        self.assertEqual(result["own"]["rank"], 11)
        self.assertEqual((result["own"]["bought"], result["own"]["breadth"]), (3, 1))
        first, eighth = result["peers"]
        self.assertEqual((first["wallet_gap"], first["sales"], first["unpriced_sales"]), (50000, 1, 1))
        self.assertIsNone(first["revenue_gap"])
        self.assertEqual((eighth["wallet_gap"], eighth["revenue_gap"]), (20000, 9000))

    def test_stockouts_market_price_and_exact_unit_turnover(self):
        start = NOW - 4 * 3600
        events = [
            event(1, "supply", start, sku=SKU, qty=3, units=["u1", "u2", "u3"]),
            event(2, "settle", start + 7200, sku=SKU, amount=16000, unit="u1"),
            event(3, "settle", start + 7200, FIRST, sku=SKU, amount=14000),
            event(4, "settle", start + 7300, FIRST, sealed=True),
        ]
        book = [{"ts": start + 7205, "sold": [dict(sku=SKU, unit="u1", cost=11000, supplied_at=start)]}]
        stock = [dict(sku=SKU, unit="u2", cost=11000, supplied_at=start, grade="B")]
        result = observation.turnover(events, book, stock, NOW)[0]
        self.assertEqual((result["sold"], result["sold_hours"], result["sold_hours_n"]), (1, 2, 1))
        self.assertEqual((result["held"], result["held_hours"], result["unresolved"]), (1, 4, 1))
        self.assertEqual((result["realized_margin"], result["realized_margin_n"]), (4630, 1))
        quotes = [{"ts": NOW - 200, "items": {SKU: dict(quoted=2)}}]
        demand = [{"ts": NOW - 2000, "from": "test", "q": {SKU: 0}}] * 2
        rows, sealed = observation.demand_table(events, demand, stock, [dict(sku=SKU, kind="food")],
                                               quotes, [], {}, NOW)
        result = rows[0]
        self.assertEqual((result["market_bought"], result["market_sales"], sealed), (3, 2, 1))
        self.assertEqual((result["own_unfilled"], result["median"], result["price_n"]), (1, 15000, 2))
        self.assertEqual((result["held"], result["quote"]["quoted"], result["floor_margin"]), (1, 2, 303.7))

    def test_supply_overlap_and_published_meta_replay(self):
        spans = [NOW - t * 3600 for t in (3, 2, 1)]
        events = [event(i, "supply", ts + 30, sku=SKU, qty=4, total=10000)
                  for i, ts in enumerate(spans)]
        data = dict(look=[dict(opens_at=ts, effective_end=ts + 90, opened=True) for ts in spans],
                    react=[dict(ts=ts + 30, action="buy", args={"items": [{"sku": SKU}]}) for ts in spans],
                    book=[dict(ts=ts - 60, balance=100000) for ts in spans],
                    sleep_spans=[(ts - 60, ts + 15) for ts in spans])
        windows = observation.supply_resources(data, events, NOW, True)
        self.assertEqual([(r["sleep_s"], r["model_quote_requests"], r["balance_pct"], r["budget_pct"])
                          for r in windows], [(15, 1, 10.0, 40.0)] * 3)
        data = dict(as_of=NOW, coverage=True, windows=windows,
                    goal=dict(own=dict(name=OURS, bought=69, sales=39, breadth=10),
                              peers=[dict(name=FIRST, rank=1, bought=462, sales=561, breadth=41)]))
        result = observation.diagnose(data, NOW)
        self.assertTrue(result["flag"])
        self.assertFalse(observation.diagnose(data, NOW + 3600)["flag"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "agent/toolsrc/look/logic.py"
            source.parent.mkdir(parents=True)
            source.write_text("EVIDENCE_FEEDBACK = True\nMARKET_OBSERVATIONS = True\n")
            folder = root / "meta/agent/cache"
            folder.mkdir(parents=True)
            observations = root / "agent" / observation.OBSERVATION
            observations.parent.mkdir()
            observations.write_text(json.dumps(data))
            state = health.tick(root, NOW)
            self.assertIn("throughput_gap_with_observed_behavior", state["active_cases"])
            events = [json.loads(line) for line in (folder.parent / "decisions.jsonl").read_text().splitlines()]
            self.assertEqual(events[-1]["case"], "throughput_gap_with_observed_behavior")
            self.assertEqual(events[-1]["followup"]["status"], "published")


if __name__ == "__main__":
    unittest.main()
