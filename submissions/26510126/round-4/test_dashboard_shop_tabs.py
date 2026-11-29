"""Run with python -B -m unittest test_dashboard_shop_tabs."""
import json
import tempfile
import unittest
from pathlib import Path

from dashboard_r4 import buy_data, ledger_data, reverse_jsonl, sale_fee, sale_floor, shelf_data


class ShopTabsTest(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.src = Path(workspace.name)
        (self.src / "logs").mkdir()

    def write_rows(self, name, rows):
        (self.src / "logs" / name).write_text("\n".join(map(json.dumps, rows)), encoding="utf-8")

    def test_receipts_recover_legacy_sale_and_compute_daily_profit(self):
        self.write_rows("ledger.jsonl", [
            dict(seq=1, ts=100, kind="supply", data=dict(shop="thisjonghoon", sku="x", units=["u"], total=600)),
            dict(seq=2, ts=200, kind="settle", hash="abcdefghijk",
                 data=dict(shop="https://old-shop.example", sku="x", unit="u", amount=1011)),
            dict(seq=3, ts=300, kind="settle",
                 data=dict(shop="other", sku="x", unit="another", amount=1200)),
            dict(seq=4, ts=400, kind="expire", data=dict(shop="thisjonghoon", units=["v"], cost=50)),
        ])
        data, costs, medians = ledger_data(self.src, 500, {}, [])
        self.assertEqual([4, 2, 1], [r["seq"] for r in data["receipts"]])
        self.assertEqual("abcdefgh", data["receipts"][1]["hash"])
        self.assertEqual(220.11, sale_fee(1011))
        self.assertEqual(190.89, data["receipts"][1]["profit"])
        self.assertEqual(140.89, data["days"][0]["profit"])
        self.assertEqual(600, costs["u"])
        self.assertEqual(1105.5, medians["x"])

    def test_shelf_orders_by_expiry_and_matches_units(self):
        (self.src / "prices.json").write_text('{"x":{"grade":"A","price":800}}')
        (self.src / "checkout_locks.json").write_text('{"u":{}}')
        (self.src / "cutover.json").write_text('{"held":["v"]}')
        rows = [dict(sku="x", unit="v"), dict(sku="x", unit="w", expires_at=80000),
                dict(sku="x", unit="u", expires_at=200, grade="A")]
        data = shelf_data(self.src, 100, {"x": "품목"}, rows, {"u": 600}, {"x": 1000})
        self.assertEqual(["u", "w", "v"], [r["unit"] for r in data["units"]])
        self.assertEqual(819, sale_floor(600))
        self.assertEqual(819, data["units"][0]["floor"])
        self.assertEqual(81.9, data["units"][0]["market_pct"])
        self.assertTrue(data["units"][0]["locked"])
        self.assertTrue(data["units"][-1]["held"])
        self.assertEqual(1, data["expiring"])

    def test_latest_window_and_history(self):
        def entry(ts, status, **quote):
            return dict(ts=ts, action="wholesale_buy", args=dict(sku="x"),
                        observation=json.dumps(dict(result=dict(status=status, quote_response=quote))))
        self.write_rows("react.jsonl", [entry(100, 429, opens_at=300, closes_at=400),
                                        entry(110, 429, opens_at=200, closes_at=280),
                                        entry(210, 402, total=600)])
        ledger = {"receipts": []}
        data = buy_data(self.src, 220, {}, ledger)
        self.assertEqual({"opens_at": 200, "closes_at": 280}, data["window"])
        self.assertEqual(["quote", "closed", "closed"], [r["result"] for r in data["history"]])
        self.assertIsNone(buy_data(self.src, 281, {}, ledger)["window"])

    def test_reverse_reader_handles_block_boundaries_and_partial_append(self):
        path = self.src / "logs" / "test.jsonl"
        rows = [{"name": "재고" * 40000}, {"seq": 2}]
        self.write_rows(path.name, rows)
        with path.open("a") as stream:
            stream.write('\n{"incomplete":')
        self.assertEqual(rows[::-1], list(reverse_jsonl(path)))


if __name__ == "__main__":
    unittest.main()
