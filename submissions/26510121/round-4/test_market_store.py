import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
import tempfile
import unittest
from pathlib import Path

import market_store as ms


class MarketStoreTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = ms.connect(Path(folder.name) / "m.sqlite")
        self.addCleanup(self.db.close)

    def test_sales_under_every_tunnel_url_are_ours(self):
        rows = [
            {"seq": 1, "ts": 10, "round": 4, "kind": "join", "data": {"role": "shop", "name": "seochanit", "url": "https://old.invalid/"}},
            {"seq": 2, "ts": 20, "round": 4, "kind": "settle", "data": {"shop": "https://old.invalid", "sku": "Ga", "amount": 5000, "buyer": "b1"}},
            {"seq": 3, "ts": 30, "round": 4, "kind": "join", "data": {"role": "shop", "name": "seochanit", "url": "https://new.invalid"}},
            {"seq": 4, "ts": 40, "round": 4, "kind": "settle", "data": {"shop": "https://new.invalid/", "sku": "Gb", "amount": 6000, "buyer": "b2"}},
            {"seq": 5, "ts": 50, "round": 4, "kind": "settle", "data": {"shop": "https://rival.invalid", "sku": "Gc", "amount": 7000, "buyer": "b3"}},
        ]
        ms.ingest_ledger(self.db, rows)
        self.assertEqual(ms.own_urls(self.db), {"seochanit", "https://old.invalid", "https://new.invalid"})
        self.assertEqual([r[2] for r in ms.own_settles(self.db, 0)], ["Ga", "Gb"])

    def test_collector_pages_from_its_cursor_and_never_duplicates(self):
        pages = {"/api/ledger?after=0": [{"seq": i, "ts": i, "round": 4, "kind": "order", "data": {}} for i in range(1, 501)],
                 "/api/ledger?after=500": [{"seq": 501, "ts": 501, "round": 4, "kind": "order", "data": {}}],
                 "/api/ledger?after=501": []}
        self.assertEqual(ms.collect_ledger(self.db, fetch=pages.__getitem__), 501)
        self.assertEqual(ms.collect_ledger(self.db, fetch=pages.__getitem__), 0)
        self.assertEqual(self.db.execute("select count(*) from events").fetchone()[0], 501)

    def test_snapshots_keep_the_latest(self):
        ms.snapshot(self.db, "village", {"day": 1}, now=100)
        ms.snapshot(self.db, "village", {"day": 2}, now=200)
        self.assertEqual(ms.latest(self.db, "village"), {"day": 2})


if __name__ == "__main__":
    unittest.main()
