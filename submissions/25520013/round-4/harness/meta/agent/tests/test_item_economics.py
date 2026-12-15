"""Fixtures for the product and deployment economics."""
import unittest

import digest
import scoring
from item_economics import DAY, HOUR, measure

NOW = 10 * DAY


class EconomicsTest(unittest.TestCase):
    def test_mixed_grade_lot_stockout_margin_and_public_cash(self):
        def event(seq, hours, kind, **data):
            return dict(seq=seq, ts=NOW + hours * HOUR, kind=kind, data=data)

        events = [
            event(1, -47, "settle", shop="lee-sungsoo", amount=5000),
            event(2, -23, "join", name="Other", url="https://other.test/"),
            event(3, -22, "settle", shop="https://other.test", sku="rice", name="Rice", grade="A", amount=2000),
            event(4, -20, "supply", shop="lee-sungsoo", sku="rice", qty=2, total=1800, units=["a", "b"]),
            event(5, -16, "settle", shop="lee-sungsoo", sku="rice", unit="a", grade="A", amount=2400),
            event(6, -10, "expire", shop="lee-sungsoo", units=["b"], skus=["rice"]),
            event(7, -8, "settle", shop="https://other.test", sku="rice", grade="A", amount=2200),
            event(8, 0, "settle", shop="https://other.test", sku="rice", grade="A", amount=100000),
        ]
        book = [
            dict(ts=NOW - DAY, balance=10000),
            dict(ts=NOW - 20 * HOUR, bought=[
                dict(unit="a", sku="rice", cost=1100, grade="A"),
                dict(unit="b", sku="rice", cost=700, grade="B"),
            ]),
            dict(ts=NOW - 60, balance=10360),
        ]
        data = measure(events + [events[4]], NOW, NOW - 2 * DAY, book, [], NOW - 60, {}, ["Other", "lee-sungsoo"])
        row, = data["products"]
        self.assertEqual(row["demand"], 3)
        self.assertEqual(row["own_sales"], 1)
        self.assertEqual(row["competitor_prices"], {"A": {"median": 2100, "n": 2}})
        self.assertEqual(row["unit_costs"], {"A": {"median": 1100, "n": 1}, "B": {"median": 700, "n": 1}})
        self.assertEqual(row["stockout_h"], 14)
        self.assertEqual(row["margin"], 1066)
        self.assertAlmostEqual(row["cash_per_h"], 366 / 24)
        self.assertEqual(data["own"]["book_cash"], 360)
        self.assertEqual(data["own"]["cash"], 366)
        self.assertEqual(data["previous"]["revenue"], 5000)
        self.assertEqual(data["top"][0]["revenue"], 4200)
        self.assertIn("2,100(2)/?/?", "\n".join(digest.s_products({"economics": data})))
        self.assertEqual(scoring.metrics({"economics": data}, {})["cash_sales_24h"], 874.5)

    def test_deploy_check_requires_a_full_post_deploy_window(self):
        dep = dict(version="v1.65", status="kept", restarted_at=NOW - DAY + 60)
        sample = dict(ts=NOW, book_ts=NOW - 120, active_version="v1.65", economics_from=NOW - DAY,
                      window_from=NOW - 3 * HOUR)
        check = dict(metric="cash_sales_24h")
        self.assertEqual(scoring.deploy_measurement_problem(dep, sample, check),
                         "measurement includes time before the deployment")
        self.assertIsNone(scoring.deploy_measurement_problem(
            dep, dict(sample, economics_from=dep["restarted_at"]), check
        ))

    def test_partial_window_and_unpriced_sales(self):
        ev = [dict(seq=1, ts=NOW - 1, kind="settle", data={"shop": "lee-sungsoo", "sealed": True})]
        self.assertEqual(measure(ev, NOW, NOW - HOUR, [], [], None, {}, []), {})
        result = measure(ev, NOW, NOW - DAY, [], [], None, {}, [])
        self.assertEqual(result["own"]["unpriced"], 1)
        self.assertIsNone(result["own"]["cash"])
        self.assertIsNone(result["own"]["score"])
        self.assertIsNone(result["previous"])
        self.assertFalse(result["products"])
        self.assertIsNone(scoring.metrics({"economics": result}, {})["cash_sales_24h"])
