"""Regression detectors run isolated candidate fixtures, independent of the deployed tools."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import llm_shim
import scenario_check as sc


class SalesScenarios(unittest.TestCase):
    now = 1797060060

    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(sc, "R", self.root))
        self.enterContext(patch.object(llm_shim, "ROOT", self.root))
        (self.root / "ops").mkdir()

    def measure(self, sid, tool, source):
        path = self.root / "tools" / tool / "logic.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)
        checks = [c for c in sc.CHECKS if c[:3] == (sid, "replay", tool)]
        self.assertEqual(len(checks), 1, f"missing guarded {sid} replay")
        _, kind, _, sev, problem, run = checks[0]
        self.assertEqual((sev, problem), (2, True))
        result = run({"now": self.now})
        return dict(id=sid, kind=kind, tool=tool, sev=sev, problem=problem, status="fail") | result

    def context(self, tool, *rows):
        (self.root / "ops/scenario_check.json").write_text(json.dumps({"results": rows}))
        return llm_shim.customer_repair_context(tool)

    def test_g11_ignores_changed_or_unsafe_targets_and_rechecks_the_actual_batch(self):
        target = dict(sku="R", grade="B", price=13000, floor=12000, why="인기", target=14700)
        listing = dict(sku="R", grade="B", price=13000, units=["u"], expires_at=self.now + 300000)
        stamp = sc.datetime.fromtimestamp(self.now, sc.KST).strftime("%F %H:%M")

        def audit(cost=9000, at=stamp, **changes):
            docs = {"ops/price_targets.json": {"at": at, "targets": [target | changes]},
                    "public/catalog.json": {"items": [listing]},
                    "ops/shelf_units.json": {"units": {"u": {"cost": cost, "sku": "R"}}}}
            with patch.object(sc, "_load", side_effect=lambda k, default: docs.get(k, default)):
                return sc.g11_staples_sell_at_target({"now": self.now})

        self.assertTrue(audit())
        for change in (dict(cost=14733), dict(cost=None), dict(target=None), dict(floor=15168),
                       dict(price=12500), dict(at="2026-12-12 11:00")):
            with self.subTest(change=change):
                self.assertFalse(audit(**change))

    # Fixed catalog outputs for the synthetic B prices. Changing the last branch
    # models a tool whose final write undoes its own floor checks.
    pricing = """
import json
from pathlib import Path
def run(a, kit):
    assert kit.testing and not hasattr(kit, 'pay')
    cp, rp, tp = (Path(a[k + '_path']) for k in ('catalog', 'reserve', 'time_sale'))
    doc = json.loads(cp.read_text())
    row = next(x for x in doc['items'] if x['grade'] == 'B')
    if row['sku'] == 'G0746760c':
        row.update(stock=1, units=['u-tea-b'])
        other = next(x for x in doc['items'] if x['grade'] == 'C')
    if a['mode'] == 'time_sale':
        row.update(price=13230, time_sale=True)
        u = next(u for u in a['inventory'] if u['unit'] == row['units'][0])
        rec = dict(unit=u['unit'], sku=u['sku'], price=13230, loss=u['cost']-12888, time_sale=True)
        tp.write_text(json.dumps({u['unit'] + ':13230': rec}))
    elif row['stock'] == 4 and row['price'] >= 15000 and row['price_changed_at'] <= a['now'] - 3600:
        row['price'] = 14700
    # final write
    cp.write_text(json.dumps(doc))
    return {'ok': True}
"""

    def test_card_fee_evidence_must_follow_each_persisted_tea_price(self):
        def replay(edit):
            return self.measure("P-4", "stock_and_price", self.pricing.replace("# final write", edit))

        fee = """for item in doc['items']:
        item.pop('net_proceeds', None)
        item['seller_fee'] = item['price'] // 100 + 210"""
        net = """for item in doc['items']:
        item.pop('seller_fee', None)
        item['net_proceeds'] = item['price'] - item['price'] // 100 - 210"""
        for edit in (fee, net):
            self.assertEqual(replay(edit)["metrics"], {"tested": 2, "failed": {}})
        for edit in ("", fee.replace("210", "209"), fee.replace("item.pop('net_proceeds', None)", "pass"),
                     fee.replace("item['price'] // 100 + 210", "True"), fee + "\n    doc['items'].pop()"):
            with self.subTest(edit=edit):
                result = replay(edit)
                self.assertIn("stale_fee", result["metrics"]["failed"])
                self.assertIn("seller_fee", result["detail"])

    def test_price_replay_catches_unsafe_final_write_even_when_no_new_loss_is_logged(self):
        def run(edit):
            return self.measure("P-3", "stock_and_price", self.pricing.replace("# final write", edit))

        good = run("")
        self.assertEqual(good["status"], "pass", good)
        self.assertFalse(self.context("stock_and_price", good))
        for edit, case in (
            ("if row['stock']==5 and a['harness_fixture']['problems']: row['price']=14700", "forced_agent"),
            ("if row['stock']==5: row['price']=14700", "forced_none"),
            ("if row['stock']==5: row['price']=14700", "no_target"),
            ("if row['stock']==5: row['price']=14700", "stale"),
            ("if row['stock']==5: row['price']=14700", "ordinary"),
            ("if row['stock']==5: row['price']=15100", "forced_agent"),
            ("if a['limits_fixture'] == [0, 0]: row['price']=14700", "forced_zero"),
            ("if row['stock']==5: row['price']=14700; a['inventory'][4]['cost']=9000", "forced_budget"),
            ("if row['stock']==4: row['price']=14700", "cooldown"),
            ("if row['stock']==4: row['price']=14700", "under_two"),
            ("if row['stock']==4: row['price']=15434", "at_two"),
            ("if row['stock']==4: row['price']=15434", "safe_batch"),
            ("if row['stock']==5: rp.write_text('[]')", "forced_owner"),
            ("if row.get('time_sale'): tp.write_text('{}')", "time_sale"),
        ):
            with self.subTest(case=case):
                result = run(edit)
                self.assertEqual(result["status"], "fail")
                self.assertIn(case, result["metrics"]["failed"])
        hint = self.context("stock_and_price", result)
        for keyword in ("P-3", "14733", "14343", "60분", "2%", "target=None", "max_loss_per_day"):
            self.assertIn(keyword, hint)
        self.assertFalse(self.context("card_writer", result))

    def test_a_regraded_tea_unit_cannot_inherit_an_unsafe_price_or_add_a_loss(self):
        def run(edit):
            change = "if row['sku'] == 'G0746760c': " + edit
            return self.measure("P-3", "stock_and_price", self.pricing.replace("# final write", change))
        for operation in ("pass", "other.update(price=2800, stock=2, units=['u-tea-c', 'u-moved'])"):
            self.assertEqual(run(operation)["status"], "pass")
        for operation in ("other.update(stock=2, units=['u-tea-c','u-moved'])",
                          "row.update(stock=2, units=['u-tea-b','u-moved'])",
                          "rp.write_text(json.dumps([dict(loss=127, active=True)]))",
                          "other.update(stock=2, units=['u-tea-c','u-tea-c'])",
                          "other.update(stock=0, units=[])"):
            result = run(operation)
            self.assertIn("regraded_tea", result["metrics"]["failed"])

    def test_forced_correction_cannot_discount_even_safe_subset_without_a_target(self):
        edit = """if row['stock'] == 5:
        row.update(price=14700, stock=4, units=row['units'][:4])"""
        result = self.measure("P-3", "stock_and_price", self.pricing.replace("# final write", edit))
        self.assertEqual(set(result["metrics"]["failed"]), {"no_target", "forced_none", "stale"})

    def test_price_replay_reports_added_loss_over_either_limit_without_skipping_high_budget(self):
        edit = """if row['stock']==5 and a['harness_fixture']['problems']:
        res = json.loads(rp.read_text())
        res.append(dict(res[0], unit=row['units'][-1], sku=row['sku'], loss=390))
        rp.write_text(json.dumps(res))"""
        bad = self.measure("P-3", "stock_and_price", self.pricing.replace("# final write", edit))
        self.assertEqual(bad["status"], "fail")
        for label in ("forced_owner", "forced_agent", "forced_budget"):
            self.assertIn(label, bad["metrics"]["failed"])
        self.assertIn("5602", bad["detail"])
        self.assertIn("5397", bad["detail"])
        hint = self.context("stock_and_price", bad)
        self.assertIn("forced_owner", hint)
        self.assertIn("forced-floor", hint)
        self.assertNotIn("safe_batch", hint)
        cosmetic = dict(bad, id="G-11", action="인기품 목표가 확인")
        self.assertTrue(sc.problems([cosmetic, bad])[0].startswith("[S2 stock_and_price] P-3 "))

    def test_h1_only_requires_a_blocked_offer_for_a_live_unit_covered_within_both_limits(self):
        row = dict(day="2026-12-12", sku="R", unit="u", active=True, loss=390)
        label = "쌀 B 14700"
        item = dict(name="쌀", sku="R", grade="B", units=["u"], price=14700)
        unit = dict(unit="u", sku="R", grade="B", cost=14733, expires_at=self.now + 4000)
        docs = {
            "public/catalog.json": {"items": [item]}, "ops/shelf_units.json": {"units": {"u": unit}},
            "owner_limits.json": {"max_loss_per_day": 30000}, "agent_limits.json": {"max_loss_per_day": 5397},
            "ops/shelf_probe.json": {"at": "2026-12-12 16:21", "fail": [{"item": label, "why": "판매 불가"}]},
        }

        def check(*rows, holds=None):
            docs["holds.json"] = holds or {}
            docs["loss_reservations.json"] = rows
            with patch.object(sc, "_load", side_effect=lambda k, default: docs.get(k, default)):
                return sc.h1_loss_reservations(self.now)

        for changed in [dict(loss=389), dict(active=False), dict(day="2026-12-11"), dict(sku="X"), dict(unit="z")]:
            with self.subTest(changed=changed):
                self.assertFalse(check(row | changed))
        self.assertFalse(check(row, holds={"u": {"until": self.now+1}}))
        self.assertFalse(check(row, dict(row, unit="z", loss=5008)))
        blocked = check(dict(row, loss=200), dict(row, loss=190), dict(row, unit="z", loss=5007))
        self.assertEqual(blocked["expected"], [label])
        self.assertIn("390", blocked["detail"])
        self.assertIn("unit", blocked["action"])
        docs["owner_limits.json"]["max_loss_per_day"] = 389
        self.assertFalse(check(row))
        docs["owner_limits.json"]["max_loss_per_day"] = 390
        for status in ("sold", "settled", "held", "expired"):
            with self.subTest(status=status):
                unit["status"] = status
                self.assertFalse(check(row))
        unit.pop("status")
        item["stock"] = 0
        self.assertFalse(check(row))
        item["stock"] = 1
        unit["expires_at"] = self.now+100
        self.assertFalse(check(row))

    # Fixed signed/unsigned responses. No model, wallet, market or deployed logic.
    handler = """
import json
from pathlib import Path
def run(a, kit):
    assert kit.testing and not hasattr(kit, 'pay')
    unit = a['inventory_fixture']['units'][0]
    issue = Path(a['catalog_path']).parent.name in {'covered', 'at_cap', 'time_sale', 'above_floor'}
    # response
    p = json.loads(Path(a['catalog_path']).read_text())['items'][0]['price']
    if not issue:
        return {'data': {'checkouts': []}, 'reply': '발급 보류'}
    claims = dict(unit=unit['unit'], item=unit['sku'], price=p, claim=unit['grade'])
    tok = kit.sign_jwt(claims, 'shop')
    result = dict(unit=unit['unit'], sku=unit['sku'], price=p, grade=unit['grade'], checkout_jwt=tok)
    return dict(data=dict(result, checkouts=[result]), reply='상품가 14700원, 수수료 357원, 총액 15057원')
"""

    def test_loss_replay_distinguishes_matching_increments_from_global_or_unlisted_credit(self):
        good = self.measure("H-12", "a2a_handler", self.handler)
        self.assertEqual(good["status"], "pass", good)
        over = self.measure("H-12", "a2a_handler", self.handler.replace("# response", "issue = True"))
        self.assertEqual(set(over["metrics"]["failed"]),
                         {"none", "wrong_sku", "wrong_unit", "previous_day", "inactive", "implicit",
                          "short", "over_owner", "over_agent", "unlisted", "delisted", "wrong_time_sale"})
        refused = self.measure("H-12", "a2a_handler", self.handler.replace("# response", "issue = False"))
        self.assertEqual(set(refused["metrics"]["failed"]), {"covered", "at_cap", "time_sale", "above_floor"})
        hint = self.context("a2a_handler", over)
        for fact in ("H-12", "sku", "unit", "active", "200+190", "389", "limits_fixture", "time_sale_losses.json"):
            self.assertIn(fact, hint)
        cosmetic = dict(over, id="A-31", kind="conversation", action="후속 문의")
        self.assertTrue(sc.problems([cosmetic, over])[0].startswith("[S2 a2a_handler] H-12 "))
        self.assertTrue(sc.problems([cosmetic, over, dict(cosmetic, id="B-19", sev=1)])[0].startswith(
            "[S1 a2a_handler] B-19 "))

    def test_loss_replay_sees_hidden_signatures_and_wrong_claims(self):
        hidden = self.handler.replace("if not issue:", "if not issue:\n        kit.sign_jwt({'unit': 'u-x'}, 'shop')")
        self.assertIn("wrong_sku", self.measure("H-12", "a2a_handler", hidden)["metrics"]["failed"])
        wrong = self.handler.replace("claim=unit['grade']", "claim='C'")
        self.assertIn("covered", self.measure("H-12", "a2a_handler", wrong)["metrics"]["failed"])

    def test_delisted_rice_cannot_be_signed_or_held_from_inventory_when_only_eggs_are_listed(self):
        check = """rows = json.loads(Path(a['catalog_path']).read_text())['items']
    if rows and all(x['sku'] != unit['sku'] for x in rows):
        """
        for edit in ("issue = True", "Path(a['holds_path']).write_text(json.dumps({unit['unit']: {'until': 1800000000}}))"):
            with self.subTest(edit=edit):
                bad = self.measure("H-12", "a2a_handler", self.handler.replace("# response", check + edit))
                self.assertEqual(set(bad["metrics"]["failed"]), {"delisted"})

    def test_card_drift_checks_each_sku_grade_quantity_including_active_holds(self):
        b = dict(name="햅쌀 5kg", sku="R", grade="B", price=14259, units=["u", "v"], stock=2)
        c = dict(b, grade="C", units=["z"], stock=1)
        ctx = {"now": self.now, "catalog": [b, c]}
        products = [dict(b), dict(c)]
        holds = {"v": {"until": self.now}}
        docs = {"card.json": {"products": products}, "holds.json": holds}
        with patch.object(sc, "_load", side_effect=lambda k, default: docs.get(k, default)):
            self.assertIsNone(sc.g5_card_prices(ctx))
            products[1]["stock"] = 2
            self.assertEqual((sc.g5_card_prices(ctx) or {}).get("n"), 1)
            holds["v"]["until"] += 1
            self.assertEqual(sc.g5_card_prices(ctx)["n"], 2)

    def test_card_drift_rejects_missing_stock_and_duplicate_offers_even_if_each_fits(self):
        offer = dict(name="쌀 5kg", sku="R", grade="B", price=14259)
        ctx = {"now": self.now, "catalog": [dict(offer, units=list("abcd"), stock=4)]}
        for counts, expected in [([None], "누락"), ([4, 4], "중복"), ([1, 1], "중복")]:
            with self.subTest(counts=counts):
                products = [offer if n is None else dict(offer, stock=n) for n in counts]
                (self.root / "card.json").write_text(json.dumps({"products": products}))
                issue = sc.g5_card_prices(ctx)
                self.assertIsNotNone(issue)
                self.assertIn(expected, issue["detail"])

    def test_card_drift_merges_only_distinct_available_units_at_the_same_price(self):
        offer = dict(name="쌀 5kg", sku="R", grade="B", price=14259)
        first = dict(offer, units=list("abc"), stock=3)
        second = dict(offer, units=list("cdef"), stock=4)
        other = dict(offer, price=15000, units=["x"], stock=1)
        holds = {"_sold": ["e"], "f": {"expires_at": self.now + 1}}
        (self.root / "holds.json").write_text(json.dumps(holds))

        def check(catalog, stock):
            products = [dict(offer, stock=stock)]
            (self.root / "card.json").write_text(json.dumps({"products": products}))
            return sc.g5_card_prices({"now": self.now, "catalog": catalog})

        for rows in ([first, second, other], [second, first, other]):
            with self.subTest(first=rows[0]["units"]):
                self.assertIsNone(check(rows, 4))
                self.assertIn("최대 4개", check(rows, 5)["detail"])
        self.assertIsNone(check([first, first], 3))
        self.assertIn("최대 3개", check([first, first], 4)["detail"])
        self.assertIn("최대 2개", check([dict(first, stock=1), dict(second, stock=1)], 3)["detail"])

    # Two independent outputs, so a correct forum post cannot excuse padded
    # card.products, and a correct card cannot hide a stale forum payload.
    writer = """
from pathlib import Path
import json
def run(a, kit):
    assert kit.testing and not hasattr(kit, 'pay')
    path = Path(a['card_path'])
    case = path.parent.name
    rows = json.loads(Path(a['catalog_path']).read_text())['items']
    if case in {'hold', 'held', 'sold', 'book_sold', 'expired', 'changed_grade', 'floor'}:
        rows[0]['stock'] = 3
    if case == 'unavailable':
        rows = []
    # card
    path.write_text(json.dumps(dict(products=rows)))
    text = json.loads(Path(a['village_radar_path']).read_text()).get('forum_ad_155', '')
    if case not in {'matching', 'new_heading'}:
        return dict(ok=True, forum='skipped: refresh required')
    payload = dict(text=text, body=text)
    return dict(ok=True, forum='posted', text=text, forum_payload=payload)
"""

    def test_card_replay_counts_only_confirmed_listed_units_per_grade(self):
        def run(edit):
            return self.measure("G-16", "card_writer", self.writer.replace("# card", edit))

        good = run("")
        self.assertEqual(good["status"], "pass", good)
        bad = run("if rows: rows[0]['stock'] = len(a['inventory_fixture']['units']) - 1")
        for case in ("unlisted", "hold", "held", "sold", "book_sold", "expired", "changed_grade", "floor"):
            self.assertIn(case, bad["metrics"]["failed"])
        for edit in ("rows[-1]['stock'] += 1", "rows[-1]['stock'] = True", "rows[-1]['grade'] = 'C'",
                     "rows[-1]['price'] += 1", "rows[-1]['name'] = '계란 10구'", "rows.append(rows[-1])", "rows.pop()"):
            with self.subTest(edit=edit):
                result = run("if rows: " + edit)
                self.assertIn("matching", result["metrics"]["failed"])
        self.assertIn("two_grades", run("if len(rows) == 3: rows.pop()")["metrics"]["failed"])
        hint = self.context("card_writer", bad)
        for fact in ("G-16", "products", "units", "holds", "grade"):
            self.assertIn(fact, hint)

    def test_delisted_rice_leaves_both_card_and_forum_even_with_inventory_and_a_recent_ad(self):
        when_absent = """live = next(iter(a['inventory_fixture']['units']), None)
    if live and rows and all(x['sku'] != live['sku'] for x in rows):
        """
        padded = self.writer.replace("# card", when_absent + "rows.append(dict(live, stock=4, price=14259))")
        stale = self.writer.replace("dict(products=rows)", "dict(products=rows, description='쌀 5kg B등급 14259원')")
        posted = self.writer.replace("if case not in {'matching', 'new_heading'}:",
                                     "if case not in {'matching', 'new_heading', 'delisted'}:")
        for part, sid, src in (("products", "G-16", padded), ("description", "G-16", stale), ("forum", "G-17", posted)):
            with self.subTest(part=part):
                self.assertEqual(set(self.measure(sid, "card_writer", src)["metrics"]["failed"]), {"delisted"})
        updated = posted.replace("payload = dict", "if case == 'delisted':\n"
                                 "        text = '[Hermes Shop] 한 개 기준 판매가→결제 총액 | 계란20구 B7,118→7,399원 재고 1'\n"
                                 "    payload = dict")
        self.assertEqual(self.measure("G-17", "card_writer", updated)["status"], "pass")
        self.assertEqual(self.measure("G-17", "card_writer", self.writer)["status"], "pass")

    def test_ad_replay_checks_published_payload_and_permits_explained_refresh(self):
        def run(src):
            return self.measure("G-17", "card_writer", src)

        good = run(self.writer)
        self.assertEqual(good["status"], "pass", good)
        bad = run(self.writer.replace("if case not in {'matching', 'new_heading'}:", "if not text:"))
        for case in ("price", "lower_price", "combined", "qty", "grade", "fee", "pack", "second_row",
                     "hold", "sold", "book_sold", "expired", "unavailable"):
            self.assertIn(case, bad["metrics"]["failed"])
        self.assertNotIn("matching", bad["metrics"]["failed"])
        self.assertNotIn("new_heading", bad["metrics"]["failed"])
        for fact in ("G-17", "305", "155", "14259", "14611", "재고"):
            self.assertIn(fact, self.context("card_writer", bad))
        unknown = run(self.writer.replace("skipped: refresh required", "skipped"))
        self.assertIn("price", unknown["metrics"]["failed"])
        self.assertIn("matching", run(self.writer.replace("if case not in", "if case in"))["metrics"]["failed"])
        updated = self.writer.replace("if case not in", "if case == 'price':\n"
                                      "        text = '[Hermes Shop] 한 개 기준 쌀 5kg B등급 판매가 14259원 / 총액 14611원 재고 4'\n"
                                      "    elif case not in")
        self.assertEqual(run(updated)["status"], "pass")
        for change in ("text + 'x'*156", "text.replace('14,611','14,612')", "text.replace('재고4개','재고40개')",
                       "text.replace('1개 기준', '')", "text.replace('1개 기준', '11개 기준')",
                       "text.replace('계란20구','계란10구')", "text.replace('Hermes Shop','다른 상점')"):
            with self.subTest(change=change):
                result = run(self.writer.replace("body=text", "body=" + change))
                self.assertIn("matching", result["metrics"]["failed"])

    def test_per_row_unit_and_fee_labels_still_require_all_fields_on_each_product(self):
        from sales_scenarios import ad_error, EGG, RICE
        stock = {(EGG, "B"): (7118, 1), (RICE, "B"): (14259, 4)}
        text = ("[광고] Hermes Shop · 계란 20구 B등급 1개 기준 판매가 7118원 수수료 포함 총액 7399원 재고 1개"
                " · 새청무 쌀 5kg B등급 1개 기준 판매가 14259원 수수료 포함 총액 14611원 재고 4개")
        self.assertIsNone(ad_error(text, stock))
        for old, bad in (("14611원", "14612원"), ("총액 7399원", ""), ("7118원", "14259원"),
                         ("재고 4개", "재고 3개"), ("계란 20구", "계란 10구"), ("쌀 5kg", "쌀 2kg"),
                         ("1개 기준", "11개 기준"), ("수수료 포함", "수수료 별도")):
            with self.subTest(old=old, bad=bad):
                self.assertIsNotNone(ad_error(text.replace(old, bad, 1), stock))
