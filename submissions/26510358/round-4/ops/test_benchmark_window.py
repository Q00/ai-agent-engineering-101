"""Ledger, forum and ranking clocks for the shop comparison."""
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import benchmark as bm


class BenchmarkWindowTest(unittest.TestCase):
    now = 1_800_000_000

    def setUp(self):
        self.events = []
        self.posts = []
        self.shops = [dict(name="quiet", url="q"), dict(name="open", url="o"), dict(name=bm.SHOP_NAME, url="us")]
        self.enterContext(patch.object(bm, "get", self.get))

    def get(self, url):
        query = parse_qs(urlparse(url).query)
        path = urlparse(url).path
        if path == "/api/forum":
            after = int(query.get("since", ["0"])[0])
            rows = [p for p in self.posts if query.get("role", [p["role"]])[0] == p["role"]]
            return [p for p in rows if p["id"] > after][:100] if after else rows[-100:]
        if path == "/api/ledger":
            after = int(query["after"][0])
            return self.events[after:] if after < 0 else [e for e in self.events if e["seq"] > after][:500]
        return {"/api/shops": {"shops": self.shops}, "/api/board": {"shops": [
            dict(name=s["name"], rank=n) for n, s in enumerate(self.shops, 1)]},
            "/api/restock": {"now": self.now}, "/api/catalog": [dict(sku="r", kind="food")]}[path]

    def add(self, shop, age=120, **fields):
        self.events.append(dict(ts=self.now-age, seq=len(self.events)+1, kind="settle",
                                data=dict(shop=shop, **fields)))

    def test_sealed_count_as_settles_and_do_not_become_one_fictitious_repeat_buyer(self):
        for _ in range(4):
            self.add("q", sealed="hidden")
        for price in (100, 200, 300):
            self.add("o", sku="r", grade="B", amount=price, buyer="one")
        self.add("o", sealed="hidden")
        report = bm.run(self.now)
        rows = {s["shop"]: s for s in report["shops"]}
        self.assertIn("quiet", rows)
        self.assertEqual(rows["quiet"]["settles"], 4)
        for key in ("buyers", "avg_price", "repeat_pct", "goods_pct"):
            self.assertIsNone(rows["quiet"][key])
        self.assertEqual(rows["open"]["sealed"], 1)
        self.assertEqual(rows["open"]["avg_price"], 200)
        self.assertEqual(rows["open"]["repeat_pct"], 100)
        self.assertEqual(report["top15"][0]["median_b"], 200)

    def test_full_hour_across_ascending_pages_including_hidden_id_gaps(self):
        for n in range(501):
            self.posts.append(dict(id=20000+n*2, role="shop" if n%20 == 0 else "buyer",
                                   author="quiet" if n%40 == 0 else "open", ts=self.now-5000+n*10))
        self.add("q", age=86399, sku="r", grade="B", buyer="one", amount=100)
        self.add("o", sku="r", grade="B", buyer="two", amount=130)
        with patch.object(bm.time, "time", return_value=self.now+219):
            report = bm.run()
        rows = {s["shop"]: s for s in report["shops"]}
        self.assertIn("quiet", rows)
        self.assertEqual(rows["quiet"]["forum_per_h"], 9)
        self.assertEqual(rows["open"]["forum_per_h"], 9)
        self.assertEqual(rows[bm.SHOP_NAME]["forum_per_h"], 0)

    def test_missing_ledger_chunk_is_an_error(self):
        for _ in range(4):
            self.add("q", sealed="hidden")
        self.events.pop(1)
        with self.assertRaises(ValueError):
            bm.ledger(86400, self.now)
