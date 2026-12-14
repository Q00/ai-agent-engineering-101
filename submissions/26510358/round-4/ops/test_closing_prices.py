"""The owner can quote a verified shelf, never an unknown partial shipment."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import harness_check as desk


class ClosingPriceTest(unittest.TestCase):
    now = 1797249000
    sku = "G08f8a849"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(desk, "R", self.root))
        (self.root / "ops").mkdir()
        (self.root / ".kit").mkdir()
        self.units = {uid: dict(sku=self.sku, unit=uid, cost=cost, expires_at=self.now+hours*3600)
                      for uid, cost, hours in (("low", 8926, 365), ("mid", 11904, 445),
                                                ("high", 14733, 493), ("older", 9117, 194))}
        self.history = {"seq": 119, "rows": [
            [self.now-100000, "supply", {"sku": self.sku, "qty": 4, "units": list(self.units)}]]}
        self.listed = [dict(sku=self.sku, name="새청무 쌀 5kg", grade=grade, price=price, stock=len(ids),
                            units=ids, price_changed_at=self.now-7200, warranty_hours=24,
                            expires_at=self.units[ids[0]]["expires_at"])
                       for grade, price, ids in (("B", 14700, ["low", "mid"]), ("C", 12958, ["older"]))]
        self.ledger = [dict(seq=n+100, ts=self.now-43199+n*100 if n < 14 else self.now-180+n,
                            kind="settle", data=dict(sku=self.sku, grade="B", amount=amount, shop=f"s{n%3}"))
                       for n, amount in enumerate([13900]*2+[14700]*12+[11000, 12000, 13546, 13546, 13900, 14100])]
        self.options = dict(stock={self.sku: 4}, restock=[], market_catalog=[dict(sku=self.sku, shelf_hours=720)])
        self.save("owner_limits.json", {"round_end_estimate": "2026-12-14 23:59"})
        self.save("holds.json", {"_sold": [], "_cursor": 119})

    def save(self, filename, value):
        (self.root / filename).write_text(json.dumps(value))

    def quote(self, **changes):
        self.save(".kit/desk_ledger.json", self.history)
        self.save("ops/shelf_units.json", {"units": self.units})
        return desk.closing_rice_target(self.now, self.ledger, self.listed, **(self.options | changes))

    def test_verified_unlisted_expensive_unit_cannot_join_the_markdown(self):
        self.assertEqual(desk.price_inventory(self.listed, self.options["stock"], []), [])
        row = self.quote()
        self.assertEqual((row["grade"], row["price"], row["target"]), ("B", 14700, 13546))
        self.assertEqual((row["eligible"], row["excluded"], row["market_12h"]), (2, 1, 20))
        self.assertTrue(11904 < row["floor"] <= row["target"] < 14733)
        self.assertEqual(row["loss"], 0)
        self.assertIn("G08f8a849 B 14700→13546", desk.price_correction([row]))
        self.assertIn("max_loss_per_day=0", desk.price_correction([row]))
        self.assertNotIn("high", json.dumps(row))
        rows = desk.price_targets(self.now, self.ledger, [], closing=row)
        self.assertEqual(rows, [row])
        self.assertEqual(json.loads((self.root / "ops/price_targets.json").read_text())["targets"], rows)

    def test_reject_incoming_held_or_sold_stock_and_uncertain_grade(self):
        self.assertIsNone(self.quote(stock={self.sku: 5}))
        self.assertIsNone(self.quote(restock=[dict(sku=self.sku, held_now=4, target_held=5)]))
        self.assertIsNone(self.quote(market_catalog=[]))
        self.save("holds.json", {"low": {"expires_at": self.now+500}})
        self.assertIsNone(self.quote())
        self.save("holds.json", {"_sold": ["low"]})
        self.assertIsNone(self.quote())
        self.save("holds.json", {})
        self.history["rows"].append([self.now-10, "settle", {"sku": self.sku, "unit": "mid"}])
        self.assertIsNone(self.quote())
        self.history["rows"].pop()
        self.units["low"]["expires_at"] = self.now+325*3600
        self.assertIsNone(self.quote())

    def test_missing_cost_wrong_batch_cheap_omission_or_duplicate_aborts(self):
        self.units["high"]["cost"] = 11000
        self.assertIsNone(self.quote())
        self.units["high"]["cost"] = 14733
        self.units["mid"]["cost"] = 14733
        self.assertIsNone(self.quote())
        self.units["mid"]["cost"] = 11904
        self.listed[0]["units"] = ["low", "low"]
        self.assertIsNone(self.quote())
        self.listed[0]["units"] = ["low", "mid"]
        del self.units["high"]["cost"]
        self.assertIsNone(self.quote())

    def test_no_price_chase_under_two_percent_or_within_an_hour_or_under_explicit_hold(self):
        self.listed[0].update(price_changed_at=self.now-3599)
        self.assertIsNone(self.quote())
        self.listed[0].update(price_changed_at=self.now-3600, price=13700)
        self.assertEqual(self.quote()["target"], 13700)
        self.listed[0].update(price=14700)
        self.save("ops/price_targets.json", {"targets": [dict(sku=self.sku, grade="B", target=None)]})
        self.assertIsNone(self.quote())

    def test_an_expired_reservation_on_a_different_product_cannot_block_the_rice_review(self):
        check = dict(unit="tea", hold_until=self.now-1)
        row = dict(expires_at=self.now-.1, checkout=check)
        self.save("holds.json", {"tea": row})
        self.assertIsNotNone(self.quote())
        self.assertEqual(json.loads((self.root / "holds.json").read_text()), {"tea": row})
        for bad in (dict(row, expires_at=self.now+.1), dict(row, expires_at=float("nan")),
                    dict(row, checkout=dict(check, unit="other")), dict(row, checkout={}),
                    dict(row, checkout=dict(check, hold_until=self.now+2)), {}, None):
            with self.subTest(bad=bad):
                self.save("holds.json", {"tea": bad})
                self.assertIsNone(self.quote())

    def test_insufficient_or_sealed_evidence_cannot_set_a_price(self):
        for event in self.ledger[-6:]:
            event["data"]["sealed"] = True
        self.assertIsNone(self.quote())
        for event in self.ledger[-6:]:
            event["data"].update(sealed=False, grade="C")
        self.assertIsNone(self.quote())
        for event in self.ledger[-6:]:
            event["data"].update(grade="B", shop="same")
        self.assertIsNone(self.quote())

    def test_stop_on_missing_or_stale_ledger_or_after_close(self):
        self.history["seq"] = 50
        self.assertIsNone(self.quote())
        self.history["seq"] = 119
        self.ledger.pop(3)
        self.assertIsNone(self.quote())

    def test_no_trade_guidance_outside_the_closing_window(self):
        self.save("owner_limits.json", {"round_end_estimate": "2026-12-14 20:40"})
        self.assertIsNone(self.quote())
        self.save("owner_limits.json", {"round_end_estimate": "2026-12-15 23:59"})
        self.assertIsNone(self.quote())

    def test_limit_markdown_and_preserve_the_cheaper_grade(self):
        for sale in self.ledger[-6:]:
            sale["data"]["amount"] = 9000
        self.assertEqual(self.quote()["target"], 13524)
        self.listed[1]["price"] = 13650
        self.assertGreater(self.quote()["target"], 13650)
        self.listed[1]["price"] = 16000
        self.assertIsNone(self.quote())

    def test_do_not_recommend_on_changes_since_desk_sync(self):
        self.ledger.append(dict(seq=120, ts=self.now-1, kind="settle",
                                data={"shop": desk.SHOP_URL, "sku": self.sku, "unit": "low"}))
        self.assertIsNone(self.quote())

    def test_discard_an_inconsistent_or_inactive_row(self):
        for bad in ({"sellable": False}, {"active": False}, {"stock": 3}, {"time_sale": True},
                    {"price_changed_at": None}, {"expires_at": self.now+10}):
            with self.subTest(bad=bad), patch.dict(self.listed[0], bad):
                self.assertIsNone(self.quote())


class ClosingTeaTest(unittest.TestCase):
    now, sku = 1797255600, "G0746760c"

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(desk, "R", self.root))
        (self.root / "ops").mkdir()
        self.save("owner_limits.json", {"round_end_estimate": "2026-12-14 23:59"})
        self.save("holds.json", {"_sold": []})
        self.units = {uid: dict(unit=uid, sku=self.sku, cost=cost, expires_at=self.now+hours*3600)
                      for uid, cost, hours in (("first", 1547, 53), ("second", 2461, 312))}
        self.item = dict(sku=self.sku, name="동서 둥굴레차 50T 60g", grade="C", price=3776,
                         price_changed_at=self.now-9000, stock=2, units=list(self.units), warranty_hours=24,
                         expires_at=self.units["first"]["expires_at"], seller_fee=247, net_proceeds=3529)
        self.events = [dict(kind="expire", ts=self.now-43200, data={})]
        for i in range(15):
            self.sale("B", 2673, f"b{i%4}", 20000-i)
        for i, p in enumerate((2392, 3100, 4580, 4580, 4580, 4580, 3052)):
            self.sale("C", p, f"c{min(i,2)}", 7200-i if i<6 else 1400)
        self.events.append(dict(kind="expire", ts=self.now-10, data={}))
        for seq, event in enumerate(self.events):
            event["seq"] = 100+seq

    def save(self, filename, obj):
        (self.root / filename).write_text(json.dumps(obj))

    def sale(self, grade, price, shop, age):
        self.events.append(dict(kind="settle", ts=self.now-age, data=dict(
            sku=self.sku, grade=grade, amount=price, shop=shop)))

    def row(self):
        self.save("ops/shelf_units.json", {"units": self.units})
        verified = desk.price_inventory([self.item], {self.sku: 2}, [], now=self.now,
                                        market_catalog=[dict(sku=self.sku, shelf_hours=720)])
        rows = desk.price_targets(self.now, self.events, verified)
        return (rows or [{}])[0]

    def test_recent_public_c_tea_sale_and_wider_b_comparison_protect_both_units(self):
        row = self.row()
        self.assertEqual(row["target"], 2960)
        self.assertEqual((row["floor"], row["loss"], row["market_12h"], row["median_b"]), (2940, 0, 7, 2673))
        regular = row["target"]*95//100
        self.assertGreaterEqual(regular-regular//100-210-2461, 113)
        self.assertIn("G0746760c C 3776→2960", desk.price_correction([row]))
        # A single fire sale cannot pull the correction below a buffered cost.
        self.events[-2]["data"]["amount"] = 1200
        self.assertGreaterEqual(self.row()["target"], 2940)

    def test_stale_sealed_concentrated_or_missing_evidence_cannot_trigger_the_new_rule(self):
        for event, changes in ((self.events[-2], {"ts": self.now-4000}),
                               (self.events[-2]["data"], {"sealed": True}),
                               (self.events[-2]["data"], {"shop": desk.SHOP_URL}),
                               (self.events[-7]["data"], {"shop": "c2"}),
                               (self.events[5], {"seq": 500}),
                               (self.events[-1], {"ts": self.now-320})):
            with self.subTest(changes=changes), patch.dict(event, changes):
                self.assertNotIn("median_b", self.row())
        for event in self.events[1:16]:
            event["data"]["amount"] = 4100
        self.assertNotIn("median_b", self.row())

    def test_no_tea_campaign_on_new_prices_holds_unsafe_cost_or_after_close(self):
        for change in ({"price_changed_at": self.now-3599}, {"net_proceeds": 3450}, {"stock": 3},
                       {"time_sale": True}, {"active": False}, {"sellable": False}):
            with self.subTest(change=change), patch.dict(self.item, change):
                self.assertNotIn("median_b", self.row())
        for holds in ({"first": {"expires_at": self.now+3}}, {"_sold": ["second"]}):
            self.save("holds.json", holds)
            self.assertNotIn("median_b", self.row())
        self.save("holds.json", {})
        with patch.dict(self.units["second"], cost=3900):
            self.assertNotIn("median_b", self.row())
        for end in ("2026-12-14 22:00", "2026-12-15 01:00"):
            self.save("owner_limits.json", {"round_end_estimate": end})
            self.assertNotIn("median_b", self.row())

    def test_hold_the_observed_price_only_when_a_settlement_explains_the_exact_stock_gap(self):
        sale = dict(shop=desk.SHOP_URL, sku=self.sku, unit="first", grade="C", amount=3776,
                    shop_fee=247, expires_at=self.item["expires_at"])
        self.events[-1].update(kind="settle", data=sale)
        self.save("ops/shelf_units.json", {"units": self.units})
        def hold(stock=1, incoming=()):
            return desk.settled_tea_offer(self.now, self.events, [self.item], stock={self.sku: stock},
                                          restock=incoming, market_catalog=[dict(sku=self.sku, shelf_hours=720)])
        self.assertEqual(desk.price_inventory([self.item], {self.sku: 1}, []), [])
        quote = hold()
        self.assertEqual((quote["price"], quote["target"], quote["eligible"], quote["loss"]), (3776, 3776, 1, 0))
        self.assertEqual(quote["sale_seq"], self.events[-1]["seq"])
        self.assertNotIn("first", json.dumps(quote))
        self.assertEqual(self.item["units"], ["first", "second"])
        rows = desk.price_targets(self.now, self.events, [], settled=quote)
        self.assertEqual(rows, [quote])
        self.assertFalse(desk.price_changes(rows))
        for bad in (dict(shop="other"), dict(unit="unknown"), dict(sealed=True), dict(amount=3700),
                    dict(expiry=1, expires_at=self.now), dict(shop_fee=210), dict(grade="B")):
            with self.subTest(bad=bad), patch.dict(sale, bad):
                self.assertIsNone(hold())
        self.assertIsNone(hold(0))
        self.assertIsNone(hold(2))
        self.assertIsNone(hold(incoming=[dict(sku=self.sku, held_now=1, target_held=2)]))
        self.save("holds.json", {"second": {"expires_at": self.now+150}})
        self.assertIsNone(hold())
        self.save("holds.json", {"_sold": ["second"]})
        self.assertIsNone(hold())
        self.save("holds.json", {"_sold": ["first"]})
        self.units["second"]["cost"] = 3800
        self.save("ops/shelf_units.json", {"units": self.units})
        self.assertIsNone(hold())
