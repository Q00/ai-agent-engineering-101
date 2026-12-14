import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import buyer_profiles as profiles


def event(seq, ts, kind="heartbeat", **data):
    return {"seq": seq, "ts": ts, "kind": kind, "data": data}


class BuyerHistoryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "ops").mkdir()
        self.patch = patch.object(profiles, "R", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.now = 2 * profiles.WEEK
        self.skew = 150
        self.market_now = self.now - self.skew
        self.rows = []
        self.pages = []
        self.empty_after = None
        self.buyer = "단골-aa12"
        self.shop = "https://former-shop.example"

    def settle(self, seq, age, order, amount, **data):
        return event(seq, self.market_now - age, "settle", order=order, amount=amount, buyer=self.buyer,
                     shop=data.pop("shop", self.shop), **data)

    def get(self, path):
        after = int(path.split("=")[-1])
        self.pages.append(after)
        if after == -1:
            return self.rows[-1:]
        if after == self.empty_after:
            return []
        return self.rows[after:after + 500]

    def refresh(self, now=None):
        with patch.object(profiles.market_clock, "_get", self.get), patch.dict(profiles.market_clock.SERVER, skew=self.skew):
            return profiles.run(self.now if now is None else now)

    def test_buyer_before_sixteen_thousand_rows_and_late_and_duplicate_receipts(self):
        self.rows = [event(1, 0, "join", name="Hermes Shop", url=self.shop),
                     self.settle(2, profiles.WEEK, "first", 6),
                     self.settle(3, profiles.WEEK + 1, "expired", 100),
                     self.settle(4, 100, "newest", 9),
                     self.settle(5, 100, "other", 100, shop="https://another-shop.example")]
        self.rows.extend(event(seq, self.market_now) for seq in range(6, 16010))
        initial = self.refresh()
        buyer = initial["buyers"][self.buyer]
        self.assertEqual((buyer["settles"], buyer["spent"], buyer["bought_before"]), (2, 15, True))
        self.assertEqual(initial["purchase_window"]["through_seq"], 16009)
        self.pages.clear()
        self.rows.extend([self.settle(16010, 100, "newest", 9), self.settle(16011, 1000, "late", 7)])
        buyer2 = self.refresh()["buyers"][self.buyer]
        self.assertEqual(self.pages, [-1, 16009])
        self.assertEqual((buyer2["settles"], buyer2["spent"], buyer2["last_bought"]), (3, 22, buyer["last_bought"]))
        self.pages.clear()
        aged = self.refresh(self.now + 1)["buyers"][self.buyer]
        self.assertEqual((aged["settles"], aged["spent"]), (2, 16))
        self.assertEqual(self.pages, [-1])

    def test_incomplete_ledger_never_replaces_a_published_profile(self):
        self.shop = profiles.SHOP_URL
        self.rows = [self.settle(1, 20, "one", 100)]
        original = self.refresh()
        self.rows.append(self.settle(2, 5, "two", 50))
        self.empty_after = 1
        with self.assertRaisesRegex(ValueError, "끊겼"):
            self.refresh()
        self.empty_after = None
        self.rows[1]["seq"] = 3
        with self.assertRaisesRegex(ValueError, "누락"):
            self.refresh()
        path = self.root / "buyer_profiles.json"
        self.assertEqual(json.loads(path.read_text()), original)
        self.rows[1]["seq"] = 2
        self.assertEqual(self.refresh()["buyers"][self.buyer]["spent"], 150)


if __name__ == "__main__":
    unittest.main()
