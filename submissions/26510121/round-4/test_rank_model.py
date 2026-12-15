import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")  # the live signals file must not change expected prices
import random
import unittest

from rank_model import fit


class RankModelTests(unittest.TestCase):
    def test_finds_a_hidden_top_of_board_rule_and_only_adopts_a_clear_gain(self):
        rng = random.Random(1)
        rows = []
        for i in range(40):
            cash = rng.uniform(-1e6, 1e7)
            buyers = rng.randint(0, 300)
            rows.append({"cash": cash, "buyers_24h": buyers, "settles": rng.randint(0, 3000)})
        # the hidden board: cash decides overall, but unique buyers decide among the cash-positive shops
        rows.sort(key=lambda r: (r["cash"] < 0, -r["buyers_24h"] if r["cash"] > 0 else -r["cash"]))
        for rank, row in enumerate(rows, 1):
            row["rank"] = rank
        result = fit(rows, {"cash": 1.0})
        self.assertIn("buyers_24h", result["best"]["weights"])
        self.assertTrue(result["adopt"])
        self.assertGreater(result["best"]["top"], result["current"]["top"] + 0.1)

    def test_too_few_shops_returns_nothing(self):
        self.assertIsNone(fit([{"rank": 1, "cash": 1}], {"cash": 1.0}))


if __name__ == "__main__":
    unittest.main()
