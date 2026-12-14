import tempfile
import unittest
from pathlib import Path

import rank_review as rr


class RankReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def record(self, ts, names, rnd=4, legacy=()):
        rows = [{"name": name, "rank": i} for i, name in enumerate(names, 1)]
        rr.record(self.root, ts, rnd, rr.SHOP, rows, legacy)

    def test_peer_crossings_partial_recovery_and_round_boundary(self):
        self.record(1000, [rr.SHOP, "A", "B"])
        self.record(1100, ["A", rr.SHOP, "B"])
        self.record(1200, ["A", "B", rr.SHOP])
        self.record(1300, ["B", rr.SHOP, "A"])
        r = rr.review(self.root, 1300, [], None)
        self.assertEqual((r["status"], r["places"], r["worst_rank"], r["overtook"]), ("open", 1, 3, ["A", "B"]))
        self.record(1400, [rr.SHOP, "A", "B"])
        self.assertEqual(rr.review(self.root, 1400, [], None)["status"], "recovered")
        self.record(5050, [rr.SHOP, "A", "B"])
        self.assertEqual(rr.review(self.root, 5050, [], None)["status"], "steady")
        self.record(5100, ["A", "B", rr.SHOP], rnd=5)
        self.assertEqual(rr.review(self.root, 5100, [], None)["status"], "steady")

    def test_legacy_baseline_without_fabricating_peers_and_stale_heartbeat(self):
        self.record(2000, ["A", "B", rr.SHOP], legacy=[[1700, 2], [1750, 1], [1900, 3]])
        r = rr.review(self.root, 2040, [], None)
        self.assertEqual((r["from_at"], r["drop_at"], r["overtook"]), (1750, 1900, None))
        self.assertEqual(rr.review(self.root, 3000, [], None)["status"], "stale")
        self.record(3020, ["A", "B", rr.SHOP])
        self.assertEqual(rr.review(self.root, 3020, [], None)["status"], "open")

    def test_window_uses_clock_fees_unit_cost_and_separate_expiry(self):
        self.record(1000, [rr.SHOP, "A"])
        self.record(1100, ["A", rr.SHOP])
        def event(ts, kind, **data):
            return dict(ts=ts, kind=kind, data=data)
        ledger = [event(800, "join"), event(900, "supply", shop=rr.SHOP, units=["sold"], total=7799, qty=1),
                  event(905, "settle", shop="other", amount=1),
                  event(992, "settle", shop=rr.URL, amount=8129, unit="sold"),
                  event(1050, "expire", shop=rr.SHOP, cost=4267), event(1100, "join")]
        r = rr.review(self.root, 1101, ledger, 10)
        self.assertEqual((r["before"]["market_settles"], r["before"]["settles"]), (1, 0))
        d = r["during"]
        self.assertEqual((d["market_settles"], d["settles"], d["known_sales_total"],
                          d["sales_after_fees_and_cost"], d["expired_cost"]), (1, 1, 8129, 39, 4267))
        self.assertIsNone(rr.review(self.root, 1101, ledger[2:], 10)["before"])
        ledger.append(event(1055, "settle", shop=rr.URL, sealed=True))
        self.assertIsNone(rr.review(self.root, 1101, ledger, 10)["during"]["sales_after_fees_and_cost"])
        ledger.append(event(1140, "settle", shop=rr.URL, unit="sold", amount=8200, shop_fee=300))
        after = rr.review(self.root, 1200, ledger, 10)["after"]
        self.assertEqual((after["from"], after["until"], after["settles"], after["sales_after_fees_and_cost"]),
                         (1100, 1150, 1, 101))

    def test_no_new_rank_or_no_clock_evidence(self):
        self.record(900, ["A"])
        self.assertEqual(rr.review(self.root, 901, [], 0)["status"], "unavailable")
        self.record(1000, [rr.SHOP, "A"])
        self.record(1100, ["A", rr.SHOP])
        self.assertIsNone(rr.review(self.root, 1150, [], None)["during"])


if __name__ == "__main__":
    unittest.main()
