"""Published card refresh, ordinary price changes and the observed expiry-cost window."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import harness_check as harness
import demand_signal
import scenario_check as sc


class MarketPriceTest(unittest.TestCase):
    now = 1_800_000_000
    rice = "G08f8a849"
    tea = "G0746760c"
    # Four sales at 14,700 or below, median 15,204. The fourth is q30 at n=12.
    amounts = [13500, 14000, 14400, 14700, 15000, 15204, 15204, 15400, 16000, 17000, 17500, 18000]

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(harness, "R", self.root))
        (self.root / "ops").mkdir()
        (self.root / "benchmark.json").write_text(json.dumps({"top15": [{"sku": self.rice}]}))
        self.units = {}

    def listing(self, sku, costs, price=15434, grade="B", **extra):
        ids = [f"{sku}-{grade}-{i}" for i in range(len(costs))]
        for uid, cost in zip(ids, costs):
            self.units[uid] = {"sku": sku, "grade": grade, "cost": cost, "supplied_at": self.now - 3600}
        (self.root / "ops/shelf_units.json").write_text(json.dumps({"units": self.units}))
        return {"sku": sku, "name": "독도사랑 새청무 쌀 5kg" if sku == self.rice else "동서 둥굴레차",
                "grade": grade, "price": price, "units": ids, "expires_at": self.now + 300 * 3600, **extra}

    def sales(self, sku, amounts, grade="B", age=1200, **extra):
        return [{"kind": "settle", "ts": self.now - age, "data": {
            "sku": sku, "grade": grade, "amount": p, "shop": "other", **extra}} for p in amounts]

    def test_five_public_sales_are_not_twelve_same_grade_samples(self):
        cat = [self.listing(self.rice, [10800])]
        ledger = (self.sales(self.rice, [15000] * 5) + self.sales(self.rice, [7000] * 20, grade="C")
                  + self.sales(self.rice, [3000] * 4, age=-1) + self.sales(self.rice, [6000] * 6, age=43201)
                  + self.sales(self.rice, [4000] * 8, sealed=True) + self.sales(self.rice, [0, -1, True]))
        row, = harness.price_targets(self.now, ledger, cat)
        self.assertEqual((row["market_12h"], row["median"], row["target"]), (5, 15000, 14550))
        self.assertIsNone(row.get("q30"))

    def test_twelve_same_grade_sales_anchor_rice_tea_and_water_even_on_market_day(self):
        (self.root / "ops/village_radar.json").write_text(json.dumps({"ts": self.now, "market_day": True}))
        skus = (self.rice, self.tea, "G00b8acf0", "G3c4127d8")
        cat = [self.listing(sku, [9084, 9511, 8926, 11904]) for sku in skus]
        ledger = [e for sku in skus for e in self.sales(sku, self.amounts)]
        ledger += self.sales(self.rice, [18000] * 4, grade="A", shop=harness.SHOP_URL)
        rows = harness.price_targets(self.now, ledger, cat)
        self.assertEqual({r["sku"]: r["target"] for r in rows}, dict.fromkeys(skus, 14700))
        self.assertEqual(harness.hero_prices(self.now, ledger, cat), ["독도사랑 새청무 쌀 B 15434→14700"])

    def test_expensive_new_unit_invalidates_buffer_and_forced_mixed_lot_discount(self):
        ledger = self.sales(self.rice, self.amounts)
        cat = [self.listing(self.rice, [9084, 9511, 8926, 11904])]
        harness.price_targets(self.now, ledger, cat)
        mixed = [self.listing(self.rice, [9084, 9511, 8926, 11904, 14733])]
        row, = harness.price_targets(self.now + 60, ledger, mixed)
        self.assertTrue(row["target"] is None or row["target"] >= 15168, row)
        self.assertEqual((row["q30"], row["q30_eligible_units"]), (14700, 4))
        self.assertEqual(harness.hero_prices(self.now + 60, ledger, mixed), [])
        self.assertIsNone(row["target"])
        self.assertIsNone(harness.price_correction([row]))
        self.assertEqual(demand_signal.listed_targets(self.root / "ops/price_targets.json", self.now + 60), {})
        with patch.object(sc, "_load", return_value={"targets": [row]}):
            self.assertIsNone(sc.h4_price_targets(self.now + 60))
        self.assertEqual(sc.underpriced_staples([dict(row, why="인기")], mixed, self.now + 60), [])

    def test_unknown_cost_cannot_authorize_a_harness_correction(self):
        cat = [self.listing(self.rice, [8900])]
        cat[0]["units"].append("not-in-the-cache")
        ledger = self.sales(self.rice, self.amounts)
        self.assertFalse([r for r in harness.price_targets(self.now, ledger, cat) if r["target"]])
        self.assertEqual(harness.hero_prices(self.now, ledger, cat), [])

    def test_ambiguous_batch_or_unlisted_arrival_cannot_authorize_a_correction(self):
        tea = self.listing(self.tea, [2400], 2987)
        rice = self.listing(self.rice, [9000], stock=1)
        ledger = self.sales(self.rice, self.amounts)
        for invalid in (dict(rice, stock=2), dict(rice, units=rice["units"] * 2)):
            self.assertEqual(harness.price_targets(self.now, ledger, [invalid]), [])
        stock = {self.rice: 2, self.tea: 1}
        self.assertEqual(harness.price_inventory([rice, tea], stock, []), [tea])
        stock[self.rice] = 1
        restock = [{"sku": self.rice, "target_held": 3, "held_now": 1}]
        self.assertEqual(harness.price_inventory([rice, tea], stock, restock), [tea])
        self.assertEqual(harness.price_inventory([rice, tea], stock, []), [rice, tea])
        self.assertEqual(harness.price_inventory([rice, tea], {}, []), [])

    def test_inferior_tea_is_cheaper_even_if_its_own_median_is_higher(self):
        cat = [self.listing(self.tea, [1547], 4053, grade="C"), self.listing(self.tea, [2461, 1878], 2987)]
        ledger = self.sales(self.tea, [2869] * 4 + [2908] * 8) + self.sales(self.tea, [4225] * 6, "C")
        rows = {r["grade"]: r for r in harness.price_targets(self.now, ledger, cat)}
        self.assertLess(rows["C"]["target"], rows["B"]["target"])
        self.assertGreaterEqual(rows["C"]["target"], rows["C"]["floor"])

    def test_endgame_tea_c_respects_both_posted_and_planned_b_and_whole_lot_floor(self):
        close = time.strftime("%Y-%m-%d %H:%M", time.localtime(self.now + 18 * 3600))
        (self.root / "owner_limits.json").write_text(json.dumps({"round_end_estimate": close}))
        for posted_b, costs, median_c in ((2987, [1547], 4225), (2500, [1547], 4225),
                                          (2987, [1547], 2700), (2987, [1547, 3000], 4225)):
            with self.subTest(posted_b=posted_b, costs=costs, median_c=median_c):
                ledger = self.sales(self.tea, [2869] * 12) + self.sales(self.tea, [median_c] * 6, "C")
                cat = [self.listing(self.tea, costs, 4500, grade="C"),
                       self.listing(self.tea, [1900], posted_b)]
                rows = {r["grade"]: r for r in harness.price_targets(self.now, ledger, cat)}
                c = rows["C"]
                reference = min(posted_b, rows["B"]["target"])
                if c["floor"] >= reference:
                    self.assertIsNone(c["target"])
                    self.assertEqual(harness.price_changes([c]), [])
                else:
                    self.assertEqual(c["target"], int(reference * 0.92))
                    self.assertGreaterEqual(c["target"], c["floor"])

    def test_hero_does_not_request_changes_the_applicator_will_defer(self):
        ledger = self.sales(self.rice, self.amounts)
        cat = [self.listing(self.rice, [9000], 15000, price_changed_at=self.now - 3599)]
        self.assertEqual(harness.hero_prices(self.now, ledger, cat), [])
        self.assertEqual(harness.hero_prices(self.now + 1, ledger, cat), ["독도사랑 새청무 쌀 B 15000→14700"])
        cat[0]["price"] = 14999
        self.assertEqual(harness.hero_prices(self.now + 1, ledger, cat), [])

    def test_popular_price_audit_waits_until_the_applicator_can_change_the_price(self):
        ledger = self.sales(self.rice, [15000] * 5)
        cat = [self.listing(self.rice, [9000], 13000, price_changed_at=self.now - 3599)]
        for at, expected in ((self.now, []), (self.now + 1, [(self.rice, "B", 13000, 14550)])):
            with self.subTest(age=at - cat[0]["price_changed_at"]):
                rows = harness.price_targets(at, ledger, cat)
                self.assertIn("인기", rows[0]["why"])
                self.assertEqual(rows[0]["target"], 14550)
                self.assertEqual(sc.underpriced_staples(rows, cat, at), expected)

    def test_below_median_price_survives_the_next_refresh_without_another_change_request(self):
        ledger = self.sales(self.rice, self.amounts)
        cat = [self.listing(self.rice, [9000], 14700, price_changed_at=self.now - 3600)]
        rows = harness.price_targets(self.now, ledger, cat)
        self.assertEqual(harness.price_changes(rows), [])
        self.assertIn("G08f8a849 B 14700→14700", harness.price_correction(rows) or "")
        cat[0]["price"] = 14800
        rows = harness.price_targets(self.now, ledger, cat)
        self.assertEqual(harness.price_changes(rows), [])
        self.assertIn("G08f8a849 B 14800→14800", harness.price_correction(rows) or "")

    def test_withdraw_both_grade_targets_if_one_unit_moves_into_a_cheaper_batch(self):
        b = self.listing(self.tea, [1878, 2461], 2793)
        c = self.listing(self.tea, [1547], 2569, "C")
        r = self.listing(self.rice, [9500])
        current = {self.tea: 3, self.rice: 1}
        for item, hours in ((b, 60), (c, 30)):
            for uid in item["units"]:
                self.units[uid]["expires_at"] = self.now + hours*3600
        def rows():
            (self.root / "ops/shelf_units.json").write_text(json.dumps({"units": self.units}))
            return harness.price_inventory([b, c, r], current, [], now=self.now,
                                           market_catalog=[dict(sku=self.tea, shelf_hours=100)])
        moved = b["units"][1]
        self.assertEqual(rows(), [b, c, r])
        self.units[moved]["expires_at"] = self.now+45*3600-1
        self.assertEqual(rows(), [r])
        self.units[moved]["expires_at"] += 1
        self.assertEqual(rows(), [b, c, r])
        b["units"][1] = b["units"][0]
        self.assertEqual(rows(), [r])

    def test_old_stock_cannot_turn_an_underpriced_listing_into_a_loss_target(self):
        cat = [self.listing("Gslow", [14900], 14200)]
        for unit in self.units.values():
            unit["supplied_at"] = self.now - 90000
        (self.root / "ops/shelf_units.json").write_text(json.dumps({"units": self.units}))
        rows = harness.price_targets(self.now, self.sales("Gslow", self.amounts), cat)
        self.assertFalse([r for r in rows if r["target"] and r["target"] < r["floor"]])


class PriceContractsTest(unittest.TestCase):
    now = 1800000000

    def item(self, sku, name, price):
        return {"sku": sku, "name": name, "grade": "B", "units": ["u-" + sku], "price": price,
                "expires_at": self.now + 7 * 86400}

    def test_other_product_having_the_old_price_does_not_mask_stale_card(self):
        tea = dict(self.item("tea", "둥굴레차", 2503), stock=1)
        rice = dict(self.item("rice", "쌀 5kg", 2503), stock=1)
        card = {"description": "둥굴레차 B등급 2503원", "products": [tea, rice]}
        catalog = [dict(tea, price=2538), rice]
        with patch.object(sc, "_load", return_value=card):
            self.assertEqual(sc.g5_card_prices({"catalog": catalog})["n"], 1)
            card["products"][0] = catalog[0]
            self.assertEqual(sc.g5_card_prices({"catalog": catalog})["n"], 1)
            card["description"] = "둥굴레차 B등급 2538원"
            self.assertIsNone(sc.g5_card_prices({"catalog": catalog}))

    def test_card_opens_with_regular_stock_and_handles_clearance_only(self):
        regular = self.item("tea", "둥굴레차", 2538)
        clearance = dict(self.item("rice", "쌀", 9900), grade="C")
        def judge(desc, products):
            with patch.object(sc, "_load", return_value={"description": desc, "products": products}):
                return sc.g4_card_first_grade({"catalog": [regular, clearance]})
        marked = "떨이 · 쌀 C등급 9900원 (남은 10시간)"
        self.assertIsNone(judge("둥굴레차 B등급 2538원 · " + marked, [regular, clearance]))
        self.assertIsNone(judge(marked, [clearance]))
        self.assertIsNotNone(judge(marked, [regular, clearance]))
        self.assertIsNotNone(judge("떨이 · 쌀 C등급 9900원", [clearance]))
        self.assertIsNotNone(judge("쌀 C등급 9900원 (남은 10시간)", [clearance]))
        self.assertIsNotNone(judge("둥굴레차 B등급 2538원 · 둥굴레차 B등급 2538원", [regular]))

    def price(self, age, price, cost=500, unit="u-tea", **overrides):
        item = dict(self.item("tea", "둥굴레차", price), units=[unit], price_changed_at=self.now-age-150, **overrides)
        return sc.price_observation(self.now-age, [item], 150, {unit: {"cost": cost, "kind": "food"}})

    def judge(self, *rows):
        with patch.object(sc, "_jsonl", return_value=rows):
            return sc.p1_price_churn({"now": self.now})

    def test_regular_changes_and_exact_boundaries(self):
        before = self.price(5000, 1000)
        on_time = self.price(3700, 1020)
        exact_hour = self.price(100, 1100)
        self.assertEqual(self.judge(before, on_time, exact_hour)["status"], "pass")
        self.assertEqual(self.judge(before, on_time, self.price(101, 1100))["n"], 1)
        self.assertEqual(self.judge(before, self.price(100, 1019))["n"], 1)

    def test_expiry_timesale_and_floor_corrections_are_exempt(self):
        start = self.price(600, 1000)
        for middle in [self.price(300, 1010, time_sale=True), self.price(300, 1010, expires_at=self.now+2000),
                       self.price(300, 1010, cost=780)]:
            with self.subTest(middle=middle):
                res = self.judge(start, middle)
                self.assertEqual(res["metrics"]["exempt_changes"], 1)
                self.assertEqual(res["status"], "pass")

    def test_gaps_replacements_and_legacy_observations_do_not_prove_churn(self):
        start = self.price(1200, 1000)
        end = self.price(10, 1010)
        for rows in [(start, {"ts": self.now-600, "p": {}, "terms": {}}, end),
                     (start, self.price(10, 1010, unit="new")), ({"ts": self.now-600, "p": start["p"]}, end)]:
            with self.subTest(rows=rows):
                self.assertEqual(self.judge(*rows)["status"], "skip")

    def test_expiry_to_revenue_ratio_zero_and_window(self):
        def event(age, kind, **data):
            return {"ts": self.now - 100 - age, "kind": kind, "data": data}
        loss = event(7000, "expire", shop="Hermes Shop", cost=500)
        other = event(10, "settle", shop="other", amount=25000)
        sale = event(100, "settle", shop=sc.SHOP_URL, amount=2000)
        old = event(90000, "expire", shop="Hermes Shop", cost=98000)
        future = event(-100, "settle", shop=sc.SHOP_URL, amount=8000)
        ctx = {"now": self.now, "report": {"replies": {"clock_skew_s": 100}},
               "ledger": [loss, old, future, other, sale]}
        r = sc.e8_expiry_cost(ctx)
        self.assertEqual(r["metrics"], {"expiry_cost": 500, "settlement_amount": 2000, "observed_hours": 1.9})
        self.assertIn("25.0%", r["action"])
        ctx["ledger"] = [loss]
        self.assertIn("관측 매출 0", sc.e8_expiry_cost(ctx)["action"])


if __name__ == "__main__":
    unittest.main()
