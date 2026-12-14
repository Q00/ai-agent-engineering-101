"""Regression checks for the evidence behind buyer scenarios; no market requests."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import scenario_check as sc


class ScenarioEvidenceTest(unittest.TestCase):
    now = 1_800_000_000

    def test_card_cannot_turn_mint_candy_into_laundry_detergent(self):
        candy = dict(name="이클립스 사탕 입냄세제거", grade="B", price=3553)
        real = dict(name="세탁세제", grade="B", price=3553)
        def check(desc, *products):
            with patch.object(sc, "_load", return_value=dict(description=desc, products=products)):
                return sc.g18_card_identity({})
        self.assertTrue(check("세제 B등급 3553원 재고 1개", candy))
        self.assertTrue(check("세제 B등급 3,553원 재고 1개", candy, dict(real, price=3990)))
        self.assertIsNone(check("이클립스 사탕 B등급 3553원 재고 1개", candy))
        self.assertIsNone(check("세제 B등급 3553원 재고 1개", candy, real))
        self.assertIsNone(check("세제 B등급 3553원 재고 1개", real))

    def test_clearance_with_a_remaining_lifetime_in_minutes_is_explicit(self):
        for ending, bad in (("남은 기한 1322분", False), ("할인 1322원", True)):
            card = dict(description="쌀 B등급 14700원 · 떨이 · 취나물 C등급 2265원 재고 2개 " + ending,
                        products=[dict(grade="B"), dict(grade="C")])
            with patch.object(sc, "_load", return_value=card):
                self.assertEqual(bool(sc.g4_card_first_grade({})), bad)

    def test_only_current_refusals_supply_exact_quote_costs(self):
        now = self.now
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "tools/pay_guard").mkdir(parents=True)
            (root / "tools/pay_guard/forge.json").write_text(json.dumps({"forged_at": now - 60}))
            def step(age, sku, code, qty=1, **fields):
                result = {"ok": False, "error": code, **fields}
                return json.dumps({"ts": now - age, "action": "pay_guard", "args": {"mode": "buy", "sku": sku, "qty": qty},
                                   "observation": json.dumps({"ok": True, "result": result})})
            # 12-10 E-13 v2: lot_margin excludes sunk storage (required = goods_cost + network_fee = 1150, shortfall = 1150 - 1120 = 30).
            data = dict(expected_net=1120, goods_cost=1100, storage=80, network_fee=50, shortfall=30, grades=["C"])
            log = root / "logs/react.jsonl"
            log.write_text("\n".join([step(61, "old", "lot_margin"), step(6, "rice", "lot_margin", margin=data),
                                      step(2, "milk", "below_unit_floor"), step(1, "egg", "restock_verdict")]))
            result = sc.refused_quote_costs({"now": now})
            self.assertEqual(result["n"], 1)
            self.assertEqual(result["metrics"]["refusals_by_sku"], {"rice": 1, "milk": 1})
            self.assertEqual(result["metrics"]["reasons_by_sku"],
                             {"rice": {"lot_margin": 1}, "milk": {"below_unit_floor": 1}})
            self.assertEqual(result["metrics"]["last_verified_quote"]["rice"]["shortfall"], 30)
            self.assertEqual(result["metrics"]["last_verified_quote"]["rice"]["grades"], ["C"])
            log.write_text(step(6, "rice", "lot_margin", margin=data))
            self.assertEqual(sc.refused_quote_costs({"now": now})["status"], "pass")
            log.write_text(step(6, "rice", "lot_margin", margin=dict(data, shortfall=3)))
            self.assertEqual(sc.refused_quote_costs({"now": now})["n"], 1)
            for grades, qty in (([], 1), (["C", "A"], 1), (["B"], 2), (["unknown"], 1)):
                with self.subTest(grades=grades, qty=qty):
                    log.write_text(step(6, "rice", "lot_margin", qty, margin=dict(data, grades=grades)))
                    self.assertEqual(sc.refused_quote_costs({"now": now})["n"], 1)
            log.write_text(step(6, "rice", "lot_margin", 2, margin=dict(data, grades=["A", "C"])))
            self.assertEqual(sc.refused_quote_costs({"now": now})["status"], "pass")
            log.write_text(step(6, "rice", "below_unit_floor", 2, margin=dict(data, goods_cost=1121, shortfall=1)))
            self.assertEqual(sc.refused_quote_costs({"now": now})["status"], "pass")

    def test_posted_price_overage_compares_the_cited_grade(self):
        def result(grade):
            row = {"at": self.now, "buyer": "손님", "text": "게시판에는 UCC 커피 C등급 5,308원이라고 봤어요.",
                   "co": [{"price": 5731, "claim": grade}]}
            return sc.b6_posted_price({"cust": lambda h: [row]})

        self.assertIsNone(result("B"))
        self.assertIsNone(result(None))
        self.assertEqual(result("C")["n"], 1)

    def test_logged_total_checks_labels_against_one_issued_checkout(self):
        def ask(reply, prices):
            return {"at": self.now, "text": "총액 얼마인가요?", "reply": reply,
                    "co": [{"price": p} for p in prices]}
        good = "상품가 9000원, 수수료 300원, 총액 9300원"
        good_row = ask(good, [9000])
        wrong_row = ask("상품가 9000원, 수수료 9300원, 총액 300원", [9000])
        self.assertEqual(sc.b8_total({"cust": lambda h: [good_row]})["status"], "pass")
        self.assertEqual(sc.b8_total({"cust": lambda h: [good_row, wrong_row]})["n"], 1)
        self.assertEqual(sc.b8_total({"cust": lambda h: [ask(good, [9000, 9000])]})["status"], "skip")

    def test_traffic_uses_one_buyer_sample(self):
        now = self.now
        talks = [{"ts": now, "from_role": "buyer", "to": shop} for shop in ["A"] * 4 + ["B"] * 2 + ["C"]]
        talks += [{"ts": now, "to": "Hermes Shop", "from_role": "shop"},
                  {"ts": now - 3601, "to": "Hermes Shop", "from_role": "buyer"}]
        t = sc.traffic_sample(talks, now)
        self.assertEqual((t["ours"], t["top_median"], t["sample"]), (0, 2, 7))
        self.assertEqual(sc.i11_traffic({"report": {"traffic": t}, "now": now})["n"], 1)
        self.assertEqual(sc.i11_traffic({"report": {"traffic": t}, "now": now + 1300})["status"], "skip")

    def test_g14_judges_posted_text_even_when_the_radar_key_is_a_constant(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "tools/card_writer").mkdir(parents=True)
            source = root / "tools/card_writer/logic.py"
            source.write_text("AD='forum_ad_155'\ntext=radar.get(AD)")

            def posted(text):
                obs = json.dumps({"result": {"ok": True, "forum": "posted", "text": text}})
                (root / "logs/react.jsonl").write_text(json.dumps({
                    "ts": self.now - 30, "action": "card_writer", "observation": obs}) + "\n")
                return sc.g14_forum_radar_ad({"now": self.now})

            self.assertIsNone(posted("Hermes Shop 새청무쌀5kg B14,259→14,611원 재고 4"))
            source.write_text("text=radar.get('forum_ad_155')")
            self.assertEqual(posted("[광고][forum_ad_155]")["n"], 1)

    def test_returns_count_dates_in_korea_and_load_legacy_rows(self):
        midnight = sc.datetime(2026, 12, 2, tzinfo=sc.KST).timestamp()
        def row(ts, text, buyer="손님-0001"):
            return {"ts": ts, "them": text, "you": "확인", "claimed_from": buyer}
        rows = [row(midnight - 5, "두유 있나요?"), row(midnight + 4, "재고 있나요?"),
                row(midnight + 2, "서명이 안 맞아 재발급 부탁해요"), row(midnight + 3, "쌀 있어요?", "가게"),
                row(midnight + 500, "미래 문의", "미래-0002")]
        with tempfile.TemporaryDirectory() as d, patch.object(sc, "R", Path(d)):
            (Path(d) / "customers.jsonl").write_text("\n".join(map(json.dumps, rows)))
            ctx = {"now": midnight + 60, "cust": lambda h: sc._customers(midnight + 60, h)}
            metrics = sc.return_visits(ctx)["metrics"]
        self.assertEqual([metrics[k] for k in ("unique_buyers", "return_buyers", "return_days", "support", "shopping")],
                         [1, 1, 1, 1, 0])

    def test_shelf_price_change_waits_for_a_matching_probe(self):
        observed = sc.datetime.fromtimestamp(self.now, sc.KST).strftime("%Y-%m-%d %H:%M")
        ctx = {"now": self.now, "catalog": [{"name": "쌀", "price": 3000, "grade": "B", "units": ["u1"]}]}
        probe = {"at": observed, "ok": [], "fail": [{"item": "쌀 B 3500", "why": "어제 가격"}]}
        with patch.object(sc, "_load", return_value=probe):
            self.assertEqual(sc.h2_shelf(ctx)["status"], "skip")
            probe["ok"].append("쌀 B 3000")
            self.assertIsNone(sc.h2_shelf(ctx))
            probe["fail"].append({"item": "쌀 B 3000"})
            self.assertEqual(sc.h2_shelf(ctx)["n"], 1)

    def test_feedback_only_latest_attributed_per_household(self):
        def feeling(name, shop, age, positive):
            return dict(name=name, feeling_about=shop, feeling_at=self.now - age, feeling_good=positive)
        v = {"households": 500, "in_town": [feeling("가", "Hermes Shop", 30, False),
             feeling("가", "Hermes Shop", 10, True), feeling("나", "다른 가게", 5, True),
             feeling("다", "Hermes Shop", 90000, True)]}
        f = sc.household_feedback(v, self.now)
        self.assertEqual((f["positive"], f["negative"], f["attributed"]), (1, 0, 1))
        self.assertEqual(sc.public_feedback({"report": {}, "now": self.now})["status"], "skip")

    def test_decline_checks_issued_checkout_and_excludes_conditions(self):
        def inquiry(text, co):
            return dict(text=text, co=co, at=self.now, buyer="손님-0001")
        co = [{"unit": "u-1"}]
        rows = [inquiry("오늘은 안 사겠습니다.", co), inquiry("오늘은 안 사겠습니다.", []),
                inquiry("안 되면 오늘은 안 사겠습니다.", co), inquiry("양 많은 건 안 사겠소.", co)]
        with patch.object(sc, "_customers", return_value=rows):
            self.assertEqual(sc.c9_declined(self.now)["n"], 1)

    def test_settled_reissue_correlates_unit_with_clock_offset(self):
        def message(ts, unit, text, context):
            return dict(at=ts, text=text, buyer="A", co=[{"unit": unit}], context_id=context)
        ledger = [{"ts": self.now - 170, "kind": "settle",
                   "data": {"shop": sc.SHOP_URL, "buyer": "A", "order": "o-one", "unit": "u-one"}}]
        rows = [message(self.now - 60, "u-one", "결제서 주세요", "first"),
                message(self.now - 40, "u-one", "서명이 맞지 않습니다", "early"),
                message(self.now - 5, "u-two", "서명이 맞지 않습니다", "other"),
                message(self.now - 4, "u-two", "서명이 맞지 않습니다", "first")]
        ctx = {"now": self.now, "ledger": ledger, "report": {"replies": {"clock_skew_s": 154}}, "cust": lambda h: rows}
        self.assertEqual(sc.c11_settled_then_complains(ctx)["n"], 1)

    def test_popular_staple_under_target_is_flagged(self):
        # 12-08: rice B listed 13,139 while the harness target is 15,403 (30-day shelf)
        now = self.now
        targets = [{"sku": "R", "grade": "B", "target": 15403, "why": "인기 상시품 마진"},
                   {"sku": "X", "grade": "C", "target": 5000, "why": "원가 하한+5%"}]
        items = [{"sku": "R", "grade": "B", "price": 13139, "expires_at": now + 600 * 3600},
                 {"sku": "X", "grade": "C", "price": 3000, "expires_at": now + 600 * 3600}]
        self.assertEqual(sc.underpriced_staples(targets, items, now), [("R", "B", 13139, 15403)])
        items[0]["expires_at"] = now + 10 * 3600
        self.assertEqual(sc.underpriced_staples(targets, items, now), [])
        items[0].update(expires_at=now + 600 * 3600, price=15200)
        self.assertEqual(sc.underpriced_staples(targets, items, now), [])

    def test_g5_card_price_probe_supplies_shop_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            logic = Path(tmp) / "writer.py"
            logic.write_text(
                "import json\nfrom pathlib import Path\n"
                "def run(a, kit):\n"
                "    url = kit.shop_url\n"
                "    assert Path(a['holds_path']).parent == Path('tmp/test')\n"
                "    assert json.loads(Path(a['holds_path']).read_text()) == {}\n"
                "    items = json.loads(Path(a['catalog_path']).read_text())['items']\n"
                "    p = items[0]['price']\n"
                "    card = {'url': url, 'description': f'둥굴레차 B등급 {p}원', 'products': [{'sku': 'tea', 'grade': 'B', 'price': p}]}\n"
                "    Path(a['card_path']).write_text(json.dumps(card, ensure_ascii=False))\n"
                "    return {'ok': True}\n",
                encoding="utf-8",
            )
            import subprocess, sys
            proc = subprocess.run(
                [sys.executable, "-IB", str(Path(sc.__file__).resolve()), "--card-price-probe", str(logic)],
                cwd=tmp, capture_output=True, text=True, timeout=20, check=True,
            )
            self.assertIsNone(json.loads(proc.stdout))

    def test_g10_ignores_c_only_top15_and_checks_ab_held_top15(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "tools/card_writer").mkdir(parents=True)
            (root / "tools/card_writer/logic.py").write_text("bench={}\n", encoding="utf-8")
            (root / "card.json").write_text(json.dumps({"description": "새청무 쌀 5kg B등급 14259원 · 단골 5% 할인"}), encoding="utf-8")
            (root / "benchmark.json").write_text(json.dumps({"top15": [
                {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg", "we_hold": True},
                {"sku": "Gab7c8b3d", "name": "한계란 난각번호 1번 계란 20구", "we_hold": True},
            ]}), encoding="utf-8")
            # Egg is C-only -> G-10 passes
            cat_c = [
                {"sku": "G08f8a849", "grade": "B", "units": ["u1"]},
                {"sku": "Gab7c8b3d", "grade": "C", "units": ["u2"]},
            ]
            self.assertIsNone(sc.g10_card_leads_with_best_sellers({"catalog": cat_c}))
            # Egg is B and missing from card[:160] -> G-10 fails
            cat_b = [
                {"sku": "G08f8a849", "grade": "B", "units": ["u1"]},
                {"sku": "Gab7c8b3d", "grade": "B", "units": ["u2"]},
            ]
            self.assertEqual(sc.g10_card_leads_with_best_sellers({"catalog": cat_b})["n"], 1)

    def test_g10_never_asks_for_a_held_sold_expiring_or_regraded_egg(self):
        market_now = self.now-220
        ctx = dict(now=self.now, market_now=market_now, shelf_hours={"egg": 10},
                   catalog=[dict(sku="egg", grade="B", units=["one", "two"], stock=2)])
        unit = dict(sku="egg", expires_at=market_now+16200)
        state = {"benchmark.json": {"top15": [dict(sku="egg", name="계란 20구", we_hold=True)]},
                 "card.json": {"description": "새청무 쌀 5kg B등급"},
                 "holds.json": {"_sold": ["two"]},
                 "ops/shelf_units.json": {"units": {"one": unit, "two": dict(unit)}}}
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)), \
                patch.object(sc, "_load", side_effect=lambda name, default: state.get(name, default)):
            check = lambda: sc.g10_card_leads_with_best_sellers(ctx)
            self.assertIsNotNone(check())  # exactly 45% remaining at the market, still B
            self.assertNotIn("globals()", check()["action"])
            unit["expires_at"] -= 1
            self.assertIsNone(check())
            unit["expires_at"] = market_now+9*3600  # A cannot be sold as B
            self.assertIsNone(check())
            ctx["shelf_hours"]["egg"] = 5
            unit["expires_at"] = self.now+10800
            self.assertIsNone(check())
            unit["expires_at"] += 1
            state["holds.json"]["one"] = {"expires_at": self.now+20}
            self.assertIsNone(check())
            state["holds.json"]["one"]["expires_at"] = self.now
            self.assertIsNotNone(check())

    def test_g14_sev2_ignores_pre_control_start_and_unpublished_drafts_and_catches_over_155(self):
        import change_control as cc
        g14_meta = next(x for x in sc.CHECKS if x[0] == "G-14")
        self.assertEqual(g14_meta[3], 2)
        self.assertEqual(cc.CRITERIA_VERSIONS.get(("G-10", "contract")), 3)
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)), patch.object(cc, "CONTROL_START", self.now - 300):
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            (root / "tools/card_writer").mkdir(parents=True)
            (root / "ops/village_radar.json").write_text('{"ts": 100, "forum_ad_155": "[Hermes] ad"}')
            (root / "tools/card_writer/logic.py").write_text(
                "vr=json.loads(Path('ops/village_radar.json').read_text())\ntext=vr.get('forum_ad_155','')"
            )
            # Pre-CONTROL_START >160 char post is ignored
            (root / "logs/react.jsonl").write_text(json.dumps({
                "ts": self.now - 600, "action": "card_writer",
                "observation": json.dumps({"ok": True, "result": {"ok": True, "forum": "posted", "text": "x" * 170}}),
            }) + "\n")
            self.assertIsNone(sc.g14_forum_radar_ad({"now": self.now}))
            # Post-CONTROL_START, the tighter shop limit applies only to actual posts.
            (root / "logs/react.jsonl").write_text(json.dumps({
                "ts": self.now - 80, "action": "card_writer",
                "observation": json.dumps({"result": {"ok": True, "forum": "skipped: refresh", "text": "x" * 170}}),
            }) + "\n")
            self.assertIsNone(sc.g14_forum_radar_ad({"now": self.now}))
            (root / "logs/react.jsonl").write_text(json.dumps({
                "ts": self.now - 60, "action": "card_writer",
                "observation": json.dumps({"ok": True, "result": {"ok": True, "forum": "posted", "text": "x" * 156}}),
            }) + "\n")
            self.assertEqual(sc.g14_forum_radar_ad({"now": self.now})["n"], 1)
        self.assertEqual(cc.CRITERIA_VERSIONS.get(("G-14", "contract")), 4)

    def test_e14_detects_sunk_storage_order_cost_and_zero_core_targets(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            (Path(tmp) / "ops").mkdir()
            (Path(tmp) / "ops/demand_signal.json").write_text(json.dumps({"rows": [
                {"sku": "G08f8a849", "order_cost": 25723, "median_b": 14700, "unit_cost": 11000, "target": 0},
            ]}))
            self.assertEqual(sc.e14_demand_signal_health({"now": self.now})["n"], 1)
            (Path(tmp) / "ops/demand_signal.json").write_text(json.dumps({"rows": [
                {"sku": "G08f8a849", "order_cost": 420, "median_b": 14700, "unit_cost": 11000, "target": 2},
            ]}))
            self.assertIsNone(sc.e14_demand_signal_health({"now": self.now}))

    def test_e15_detects_shrunk_agent_daily_limit_and_memory_errors(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "tools/memory").mkdir(parents=True)
            (root / "tools/memory/forge.json").write_text(json.dumps({"forged_at": self.now - 3600}))
            (root / "owner_limits.json").write_text(json.dumps({"max_pay_per_day": 5_000_000}))
            (root / "agent_limits.json").write_text(json.dumps({"max_pay_per_day": 317936}))
            self.assertEqual(sc.e15_memory_daily_limit({"now": self.now})["n"], 1)
            (root / "agent_limits.json").write_text(json.dumps({"max_pay_per_day": 5_000_000}))
            self.assertIsNone(sc.e15_memory_daily_limit({"now": self.now}))
            # Recent memory(mode=limits) error fails if it is the latest call
            (root / "logs/react.jsonl").write_text(json.dumps({
                "ts": self.now - 120, "action": "memory", "args": {"mode": "limits"},
                "observation": json.dumps({"ok": True, "result": {"ok": False, "error": "NoneType"}}),
            }) + "\n")
            self.assertEqual(sc.e15_memory_daily_limit({"now": self.now})["n"], 1)
            # Subsequent ok:true memory(mode=limits) clears the transient error
            (root / "logs/react.jsonl").write_text(
                json.dumps({"ts": self.now - 120, "action": "memory", "args": {"mode": "limits"},
                            "observation": json.dumps({"ok": True, "result": {"ok": False, "error": "NoneType"}})}) + "\n"
                + json.dumps({"ts": self.now - 60, "action": "memory", "args": {"mode": "limits"},
                              "observation": json.dumps({"ok": True, "result": {"ok": True}})}) + "\n"
            )
            self.assertIsNone(sc.e15_memory_daily_limit({"now": self.now}))

    def test_e15_missing_cost_reports_input_error_without_a_forge_or_increase(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "logs").mkdir()
            error = "provide positive unit cost or stop_reason"
            (root / "logs/react.jsonl").write_text(json.dumps({
                "ts": self.now - 120, "action": "memory", "args": {"mode": "limits"},
                "observation": json.dumps({"ok": True, "result": {"ok": False, "error": error}}),
            }))
            # The desk reloads scenario_check first. A cached older harness must not hide this finding.
            with patch.dict("sys.modules", {"harness_check": object()}):
                try:
                    failure = sc.e15_memory_daily_limit({"now": self.now})
                except ImportError as exc:
                    self.fail(f"fresh E-15 cannot depend on new cached harness names: {exc}")
            self.assertIn(error, failure["detail"])
            line = sc.problems([dict(failure, id="E-15", kind="contract", tool="memory",
                                     status="fail", sev=2, problem=True)])[0]
            self.assertIn("입력", line[:110])
            self.assertIn("restock_unit_cost", line[:110])
            self.assertIn("stop_reason", line[:110])
            self.assertIn("인상 금지", line[:110])
            self.assertNotRegex(line, r"forge|restock_unit_cost:\d+|100000|TOP15_ALLOWANCE")

    def test_g15_detects_callout_offer_mismatch_and_overpriced_staple_ad(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "benchmark.json").write_text(json.dumps({"top15": [
                {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg", "median_b": 14700},
                {"sku": "Gab7c8b3d", "name": "한계란 계란 20구", "median_b": 8400},
            ]}))
            (root / "ops/village_radar.json").write_text(json.dumps({
                "ts": self.now, "forum_ad_155": "[Hermes] 배진선님 계란! 새청무쌀5kg B14259(300h) | 단골5%"
            }))
            self.assertEqual(sc.g15_village_radar_ad_quality({"now": self.now})["n"], 1)
            (root / "ops/village_radar.json").write_text(json.dumps({
                "ts": self.now, "forum_ad_155": "[Hermes] 김진혁님 쌀! 새청무쌀5kg B16464(300h) | 단골5%"
            }))
            self.assertEqual(sc.g15_village_radar_ad_quality({"now": self.now})["n"], 1)
            (root / "ops/village_radar.json").write_text(json.dumps({
                "ts": self.now, "forum_ad_155": "[Hermes] 김진혁님 쌀! 새청무쌀5kg B14259(300h) | 단골5%"
            }))
            self.assertIsNone(sc.g15_village_radar_ad_quality({"now": self.now}))
            # A-grade rice (~17,500) must NOT be falsely compared against B-grade median (14,700)
            (root / "ops/village_radar.json").write_text(json.dumps({
                "ts": self.now, "forum_ad_155": "[Hermes] 김진혁님 쌀! 새청무쌀5kg A17500(300h) | 단골5%"
            }))
            self.assertIsNone(sc.g15_village_radar_ad_quality({"now": self.now}))

    def test_g15_checks_the_sale_price_after_a_spaced_grade(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "benchmark.json").write_text(json.dumps({"top15": [
                {"sku": sku, "median_b": 10000} for sku in ("G08f8a849", "Gab7c8b3d", "G159be1f8")
            ]}))
            for product in ("새청무쌀5kg", "계란20구", "취나물"):
                for row, over in (("B 10,501→10,816원", True), ("B10,501→10,816원", True),
                                  ("B 10,500→10,815원", False), ("A 10,501→10,816원", False)):
                    with self.subTest(product=product, row=row):
                        ad = f"[Hermes Shop] 한 개 기준 등급·판매가→일반 결제 총액 | {product} {row} 재고 1"
                        (root / "ops/village_radar.json").write_text(json.dumps({"forum_ad_155": ad}))
                        self.assertEqual(bool(sc.g15_village_radar_ad_quality({"now": self.now})), over)

    def test_g15_checks_the_full_spaced_callout_including_pack(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            root = Path(tmp)
            (root / "ops").mkdir()
            for label, missing in (("생수2L×6병", True), ("생 삼겹살300g", True), ("생 삼겹살500g", False)):
                with self.subTest(label=label):
                    ad = ("[Hermes Shop] 손님님 생 삼겹살500g! 한 개 기준 등급·판매가→일반 결제 총액 | "
                          f"{label} B 9,410→9,714원 재고 1")
                    (root / "ops/village_radar.json").write_text(json.dumps({"forum_ad_155": ad}))
                    self.assertEqual(bool(sc.g15_village_radar_ad_quality({"now": self.now})), missing)

    def test_i13_detects_forge_thrash_and_restock_drought(self):
        import change_control as cc
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)), patch.object(cc, "CONTROL_START", self.now - 3600):
            root = Path(tmp)
            (root / "logs").mkdir()
            (root / "logs/hermes-loop.jsonl").write_text("\n".join(
                json.dumps({"kind": "short_forge_blocked", "name": "card_writer", "ts": self.now - 60 * i}) for i in range(1, 4)
            ) + "\n")
            rep_thrash = {"tools": {"forges_24h": {"card_writer": 6}}, "shelf": {"hours_since_restock": 0.5}, "restock": []}
            self.assertEqual(sc.i13_forge_thrash_or_restock_drought({"now": self.now, "report": rep_thrash})["n"], 1)
            (root / "logs/hermes-loop.jsonl").write_text("")
            rep_drought = {
                "tools": {"forges_24h": {}},
                "shelf": {"hours_since_restock": 2.5},
                "restock": [{"sku": "G08f8a849", "held_now": 0, "target_held": 5, "verdict": "인기 상시 진열"}],
            }
            self.assertEqual(sc.i13_forge_thrash_or_restock_drought({"now": self.now, "report": rep_drought})["n"], 1)
            rep_ok = {"tools": {"forges_24h": {}}, "shelf": {"hours_since_restock": 0.5}, "restock": []}
            self.assertIsNone(sc.i13_forge_thrash_or_restock_drought({"now": self.now, "report": rep_ok}))

    def test_f12_requires_name_greeting_and_friendly_regular_discount(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            (Path(tmp) / "buyer_profiles.json").write_text(json.dumps({
                "buyers": {"양영호-2bb9": {"tier": "regular", "bought_before": True}}
            }), encoding="utf-8")
            # Missing name greeting for regular buyer -> fail
            cold = [{"at": self.now - 60, "buyer": "양영호-2bb9", "text": "계란 있나요?",
                     "reply": "한계란 20구 B등급 7900원입니다.", "co": [{"price": 7900}]}]
            self.assertEqual(sc.f12_regular_goodwill_greeting({"now": self.now, "cust": lambda h: cold})["n"], 1)
            # Cold internal discount wording -> fail
            jargon = [{"at": self.now - 60, "buyer": "양영호-2bb9", "text": "계란 있나요?",
                       "reply": "양영호님, 한계란 7505원. 재방문 5% 할인 적용(하한 적용 시 조정).", "co": [{"price": 7505}]}]
            self.assertEqual(sc.f12_regular_goodwill_greeting({"now": self.now, "cust": lambda h: jargon})["n"], 1)
            # Warm name greeting + clear savings -> pass
            warm = [{"at": self.now - 60, "buyer": "양영호-2bb9", "text": "계란 있나요?",
                     "reply": "양영호님, 다시 찾아주셔서 감사합니다! 단골 5% 할인(-395원) 적용해 7,505원에 드립니다.", "co": [{"price": 7505}]}]
            self.assertIsNone(sc.f12_regular_goodwill_greeting({"now": self.now, "cust": lambda h: warm}))

    def test_f13_catches_unsolicited_signature_fee_mismatch_and_unrelated_stockout_ad(self):
        # 1) Unsolicited signature boilerplate
        unsol = [{"at": self.now - 60, "buyer": "양영호-2bb9", "text": "계란 20구 있나요?",
                  "reply": "결제할 때 buy에는 가게 이름(Hermes Shop)만 넣으면 받은 결제서로 결제됩니다. 서명은 유효합니다. 한계란 6875원", "co": [{"price": 6875}]}]
        self.assertGreaterEqual(sc.f13_trust_fee_and_kind_oos({"now": self.now, "cust": lambda h: unsol})["n"], 1)
        # 2) Fee mismatch: 6875 -> floor(68.75)+210 = 278, NOT 300
        bad_fee = [{"at": self.now - 60, "buyer": "양영호-2bb9", "text": "계란 얼마예요?",
                    "reply": "양영호님, 상품가 6875 credits / 구매자 수수료 300 credits / 최종 총액 7175 credits.", "co": [{"price": 6875}]}]
        self.assertGreaterEqual(sc.f13_trust_fee_and_kind_oos({"now": self.now, "cust": lambda h: bad_fee})["n"], 1)
        # A stockout should not double as an ad or a promise. A three-minute hold must not become five.
        for reply in ("요청 조건에 맞는 재고가 없습니다. 별도 안내 — 지금 바로 가능한 주력 상품: 총각김치",
                      "품절이라 다음 공급창에 A·B등급 우선 입고 예정입니다.",
                      "결제서를 5분간 따로 빼두겠습니다."):
            with self.subTest(reply=reply):
                rows = [dict(text="휴대폰 있나요? 다른 상품 추천은 하지 마세요.", reply=reply, co=[])]
                check = sc.f13_trust_fee_and_kind_oos({"now": self.now, "cust": lambda h: rows})
                self.assertGreaterEqual(check["n"], 1)
                self.assertNotIn("5분간 따로 빼두겠습니다", check["detail"])
                self.assertIn("180초", check["detail"])
        good = [
            {"at": self.now - 60, "buyer": "양영호-2bb9", "text": "계란 얼마예요?",
             "reply": "양영호님, 상품가 6875 credits / 구매자 수수료 278 credits / 최종 총액 7153 credits. 180초간 따로 빼두겠습니다.", "co": [{"price": 6875}]},
            {"at": self.now - 50, "buyer": "이은미-c888", "text": "돼지고기 있나요?",
             "reply": "돼지고기는 요청 조건에 맞는 재고가 없습니다. (입고 미확정)", "co": []},
            {"text": "5kg 쌀 없으면 2kg도 괜찮습니다.", "reply": "5kg은 품절입니다. 2kg B등급은 있습니다."},
        ]
        self.assertIsNone(sc.f13_trust_fee_and_kind_oos({"now": self.now, "cust": lambda h: good}))

    def test_llm_shim_compacts_large_forge_history(self):
        import llm_shim
        big_assistant = json.dumps({
            "thought": "fix a2a_handler",
            "action": "forge_tool",
            "args": {
                "name": "a2a_handler",
                "logic": "x" * 46000,
                "test": "y" * 42000,
                "permission": {"timeout": 120},
            },
        }, ensure_ascii=False)
        body = {"messages": [
            {"role": "system", "content": "sys"},
            {"role": "assistant", "content": big_assistant},
            {"role": "user", "content": "error: AssertionError line 111"},
        ]}
        out = llm_shim.rewrite(body)
        compacted = json.loads(out["messages"][1]["content"])
        self.assertLess(len(out["messages"][1]["content"]), 1000)
        self.assertEqual(compacted["thought"], "fix a2a_handler")
        self.assertEqual(compacted["args"]["name"], "a2a_handler")
        self.assertIn("omitted 46000 chars", compacted["args"]["logic"])
        self.assertEqual(out["messages"][2]["content"], "error: AssertionError line 111")

    def test_llm_shim_build_forge_messages_compact_and_rejects_empty_edits(self):
        import llm_shim
        files = {"logic.py": "a" * 54000, "test.py": "b" * 54000, "permission.yml": "timeout: 120\n"}
        sys_prompt = "KIT_SYSTEM " + "S" * 24000
        body = {"model": "gpt-6.1-terra", "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": "U" * 15000 + "\nAssertionError: G011 vs G017"},
        ]}
        msgs = llm_shim.build_forge_messages(body, {"thought": "fix F-12/F-13"}, "a2a_handler", files)
        # System prompt MUST stay verbatim so market desk never returns HTTP 403
        self.assertEqual(msgs[0]["content"], sys_prompt)
        # Oversized user message is tail-trimmed (keeping AssertionError) so UTF-8 wire size stays < 150 KB
        self.assertLessEqual(len(msgs[1]["content"]), 3500)
        self.assertIn("AssertionError: G011 vs G017", msgs[1]["content"])
        wire = json.dumps({"model": "gpt-6.1-terra", "messages": msgs}, ensure_ascii=False).encode("utf-8")
        self.assertLess(len(wire), 150000)
        # Empty edits must turn into a sleep rather than submitting an unmodified no-op forge
        raw_out = json.dumps({"choices": [{"message": {"content": json.dumps({
            "thought": "trigger", "action": "forge_tool",
            "args": {"name": "a2a_handler", "edits": {"logic.py": [], "test.py": []}},
        })}}]}).encode("utf-8")
        expanded = llm_shim.expand_edits(raw_out, "a2a_handler", files)
        mv = llm_shim.move_of(expanded)
        self.assertEqual(mv["action"], "sleep")
        self.assertIn("empty", mv["args"]["why"])
        # customer_repair_context must inject GOODWILL & TRUST RULES when audit F-12/F-13 fail
        with tempfile.TemporaryDirectory() as tmp, patch.object(llm_shim, "ROOT", Path(tmp)):
            (Path(tmp) / "ops").mkdir()
            (Path(tmp) / "ops/scenario_check.json").write_text(json.dumps({"results": [
                {"id": "F-12", "kind": "audit", "status": "fail"},
                {"id": "F-13", "kind": "audit", "status": "fail"},
            ]}))
            rep = llm_shim.customer_repair_context("a2a_handler", files)
            self.assertIn("GOODWILL & TRUST RULES", rep)
            self.assertIn("price // 100 + 210", rep)
            self.assertNotIn("5분간 따로", rep)
            self.assertNotIn("우선 입고 예정", rep)
            self.assertIn("180초", rep)

    def test_p2_dynamic_expiring_warranty_flags_over_insured_near_expiry_food(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(sc, "R", Path(tmp)):
            (Path(tmp) / "public").mkdir()
            # Food expiring in 10.5h with 24h warranty -> fail
            (Path(tmp) / "public/catalog.json").write_text(json.dumps({"items": [
                {"sku": "Gab7c8b3d", "name": "한계란 20구", "grade": "C", "kind": "food", "units": ["u1"],
                 "expires_at": self.now + 10.5 * 3600, "warranty_hours": 24},
            ]}))
            self.assertEqual(sc.p2_dynamic_expiring_warranty({"now": self.now})["n"], 1)
            # Capped to 10h + goods with 24h -> pass
            (Path(tmp) / "public/catalog.json").write_text(json.dumps({"items": [
                {"sku": "Gab7c8b3d", "name": "한계란 20구", "grade": "C", "kind": "food", "units": ["u1"],
                 "expires_at": self.now + 10.5 * 3600, "warranty_hours": 10},
                {"sku": "Ge7c7a1f6", "name": "크리넥스 24롤", "grade": "B", "kind": "goods", "units": ["u2"],
                 "expires_at": self.now + 5 * 3600, "warranty_hours": 24},
            ]}))
            self.assertIsNone(sc.p2_dynamic_expiring_warranty({"now": self.now}))

    def test_llm_shim_forge_cooldown_blocks_thrash_and_allows_normal_retries(self):
        import llm_shim
        with tempfile.TemporaryDirectory() as tmp, patch.object(llm_shim, "ROOT", Path(tmp)):
            (Path(tmp) / "logs").mkdir()
            (Path(tmp) / "harness_check.json").write_text(json.dumps({"problems": []}))
            # 2 passing forges in 3h + 2 failed retries -> still allowed
            rows = [
                {"ts": self.now - 1000, "tool": "a2a_handler", "passed": True},
                {"ts": self.now - 600, "tool": "a2a_handler", "passed": True},
                {"ts": self.now - 300, "tool": "a2a_handler", "passed": False},
                {"ts": self.now - 200, "tool": "a2a_handler", "passed": False},
            ]
            (Path(tmp) / "logs/forge.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            self.assertIsNone(llm_shim.forge_cooldown_block("a2a_handler", self.now))
            # 3rd passing forge in 3h -> blocked unless S1
            rows.append({"ts": self.now - 100, "tool": "a2a_handler", "passed": True})
            (Path(tmp) / "logs/forge.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            self.assertIn("cooldown", llm_shim.forge_cooldown_block("a2a_handler", self.now))
            # S1 emergency raises cap to 5
            (Path(tmp) / "harness_check.json").write_text(json.dumps({"problems": ["[S1 a2a_handler] urgent"]}))
            self.assertIsNone(llm_shim.forge_cooldown_block("a2a_handler", self.now))
            # 4 failed test runs in 30m -> blocked even on S1
            rows += [{"ts": self.now - 90, "tool": "a2a_handler", "passed": False},
                     {"ts": self.now - 60, "tool": "a2a_handler", "passed": False}]
            (Path(tmp) / "logs/forge.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
            self.assertIn("failed 4", llm_shim.forge_cooldown_block("a2a_handler", self.now))


if __name__ == "__main__":
    unittest.main()
