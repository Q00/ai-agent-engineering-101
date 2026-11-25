import json
import unittest

from compare_windows import align, edges, interval, load_radar, metrics
from live_capture import rest_point, windows


class WindowTests(unittest.TestCase):
    def test_predicted_or_joined_open_is_not_a_complete_window(self):
        t = [(80, 100, 280, False), (105, 100, 280, True),
             (285, 400, 580, False), (405, 400, 580, True)]
        self.assertFalse(windows(t[1:]))
        self.assertEqual(len(windows(t)), 1)
        t.extend([(360, 400, 580, False), (586, 700, 880, False)])
        spans = windows(t)
        self.assertEqual(len(spans), 2)
        self.assertEqual(interval(280, spans), "outside")
        self.assertEqual(interval(400, spans), "window_2")
        self.assertFalse(edges(spans[0], t[1:])["confirmed"])
        self.assertTrue(edges(spans[1], t)["confirmed"])

    def test_skew_round_type_and_inconsistent_flag_are_not_edges(self):
        x = dict(open=True, now=110, opens_at=100, closes_at=280, round=4)
        self.assertIsNotNone(rest_point(111, x))
        for received, extra in [(150, {}), (111, {"round": 3}), (111, {"open": 1}),
                                (111, {"open": False}), (111, {"closes_at": 100})]:
            self.assertIsNone(rest_point(received, {**x, **extra}))

    def test_matching_is_one_to_one_then_minimum_lag(self):
        z = lambda items: [(n, ()) for n in items]
        self.assertEqual(align(z([0, 15]), z([14, 26])), [(0, 0), (1, 1)])
        self.assertEqual(align(z([1, 9, 21]), z([10, 22])), [(1, 0), (2, 1)])
        self.assertFalse(align(z([1]), z([17])))

    def test_radar_repeated_timestamp_stale_and_missing_not_zero(self):
        x = {"read_at": 125, "ts": 122, "shop_match": True, "now": 121, "open": True,
             "opens_at": 100, "closes_at": 280, "stock_skus": 0, "stock_units": 0,
             "weekday": "수", "part": "낮", "weather": "맑음", "market_day": True, "payday": False}
        rows = [x, {**x, "read_at": 128}, {**x, "ts": 300, "read_at": 450},
                {**x, "ts": 128, "read_at": 129, "stock_units": None}]
        groups, _, q = load_radar(map(json.dumps, rows))
        self.assertEqual(q["unique_fresh_updates"], 2)
        self.assertEqual(q["checks"]["late_or_future_reads"], 1)
        self.assertEqual(q["checks"]["repeated_file_reads"], 1)
        self.assertEqual(groups["stock"], [(122, (0, 0))])

    def test_unpaired_or_missing_is_not_agreement(self):
        diffs = []
        group = metrics([(1, (2, 4)), (50, (2, 3))], [(2, (2, 3))],
                        ("skus", "units"), diffs, "stock", "outside")
        self.assertEqual(group["field_equal"], {"skus": 1, "units": 0})
        self.assertEqual((group["paired"], group["all_equal"], group["unpaired_mj"]), (1, 0, 1))
        self.assertEqual(diffs[0]["differences"], {"units": [4, 3]})
