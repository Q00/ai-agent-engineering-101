from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import objective_watch
from shop.objective import ALERT_THRESHOLD, FAMILIES, learn, update


def frame(step, change=True):
    base = [f"shop-{i:02d}" for i in range(24)] + ["seochanit"]
    n = step % len(base) if change else 0
    order = base[n:] + base[:n]
    keys = {term.removeprefix("-") for terms in FAMILIES.values() for term in terms}
    return {"at": 1000 + step * 300, "cursor": 201 + step, "order": order,
            "joined": {name: i for i, name in enumerate(base)},
            "features": {name: {key: i if key in {"expiry_share", "storage"} else len(order) - i for key in keys}
                         for i, name in enumerate(order)}}


class ObjectiveWatchTests(unittest.TestCase):
    def test_identical_order_cannot_trigger_threshold(self):
        state = {}
        for step in range(8):
            stats = update(state, frame(step, change=False))
        self.assertEqual(stats["instant"]["rate"], 1.0)
        self.assertEqual(stats["checks"], 0)
        self.assertIsNone(stats["alert"])

    def test_fit_is_scored_before_target_enters_training_and_weights_sum_to_one(self):
        state = {}
        update(state, frame(0))
        original = learn
        counts = []

        def spy(history, terms):
            counts.append(len(history))
            return original(history, terms)

        with patch("shop.objective.learn", side_effect=spy):
            report = update(state, frame(1))
        self.assertEqual(counts, [1] * len(FAMILIES) + [2])
        self.assertAlmostEqual(sum(report["weights"].values()), 1.0)
        self.assertTrue(all(weight >= 0 for weight in report["weights"].values()))
        with self.assertRaisesRegex(ValueError, "out-of-order"):
            update(state, frame(1))

    def test_independent_threshold_publishes_once_and_survives_restart(self):
        desktop = Mock(return_value=True)
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory) / "state.json"
            public_status = Path(directory) / "status.json"
            with patch("objective_watch.live_boards", return_value=(1, 1, {}, {})), patch(
                "objective_watch.collect_features", side_effect=[frame(step) for step in range(8)]
            ):
                for step in range(8):
                    stats = objective_watch.sample(state, public_status, desktop)
                    if step < 5:
                        self.assertIsNone(stats["alert"])
                desktop.assert_called_once()
            saved = objective_watch.read_json(public_status)
            self.assertGreaterEqual(saved["validated"]["rate"], ALERT_THRESHOLD)
            self.assertTrue(saved["alert"]["desktop_requested"])
            self.assertEqual(saved["alert"]["checks"], 5)

    def test_market_receipts_and_inventory_pull_from_paired_public_sources(self):
        state = {"finance": {"cursor": 5, "shops": {}, "aliases": {"https://shop.invalid": "seochanit"}}}
        legacy = {"shops": [{"name": "seochanit", "profit": 100, "book": 500, "stock_cost": 400},
                            {"name": "peer", "profit": 0, "book": 10, "stock_cost": 10}]}
        rank = {"shops": [{"name": "seochanit", "rank": 1}, {"name": "peer", "rank": 2}]}
        raw = [{"seq": 6, "round": 4, "kind": "supply", "ts": 800,
                "data": {"shop": "seochanit", "total": 200, "storage": 2, "fees": 5}},
               {"seq": 7, "round": 4, "kind": "settle", "ts": 900,
                "data": {"shop": "https://shop.invalid", "sealed": "hash"}}]
        with patch("objective_watch.get", return_value=raw) as pull:
            report = objective_watch.collect_features(state, 1000, 7, legacy, rank)
            again = objective_watch.collect_features(state, 1001, 7, legacy, rank)
        pull.assert_called_once_with("/api/ledger?after=5")
        row = report["features"]["seochanit"]
        self.assertEqual((row["cash"], row["book"], row["receipts"], row["sales_6h"]), (100, 500, 307, 1))
        self.assertEqual(again["features"]["seochanit"], row)


if __name__ == "__main__":
    unittest.main()
