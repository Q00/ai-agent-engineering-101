"""Unit tests for ops/village_radar.py — no network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import village_radar as vr
from harness_check import CORE_HOLD


class VillageRadarTest(unittest.TestCase):
    now = 1_800_000_000

    def catalog(self):
        return [
            {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg / 26년산 햅쌀", "grade": "B", "price": 14259,
             "units": ["u-r1"], "expires_at": self.now + 300 * 3600},
            {"sku": "G02f9f99c", "name": "한상궁김치 총각김치 2kg", "grade": "B", "price": 10200,
             "units": ["u-k1"], "expires_at": self.now + 120 * 3600},
            {"sku": "Gab7c8b3d", "name": "한계란 난각번호 1번 계란 20구", "grade": "B", "price": 7145,
             "units": ["u-e1"], "expires_at": self.now + 46 * 3600},
            {"sku": "G4896d826", "name": "이클립스 스피어민트향 금연사탕 입냄세제거", "grade": "B", "price": 5686,
             "units": ["u-c1"], "expires_at": self.now + 400 * 3600},
            {"sku": "Gexp", "name": "곧만료 계란 20구", "grade": "C", "price": 5000,
             "units": ["u-e2"], "expires_at": self.now + 1 * 3600},
        ]

    def write_snapshot(self, items, shelf, holds):
        village = {"in_town": [{"name": "김재희-abcd", "thinking": "쌀 사러 가야지"}]}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "ops").mkdir()
            (root / "public").mkdir()
            (root / "public/catalog.json").write_text(json.dumps({"items": items}))
            (root / "ops/shelf_units.json").write_text(json.dumps({"units": shelf}))
            if holds is not None:
                (root / "holds.json").write_text(json.dumps(holds))
            with patch.object(vr, "R", root), patch.object(vr, "OUT", root / "ops/village_radar.json"):
                return vr.write(self.now, fetch=lambda path: village)

    def test_ad_counts_only_verified_units_at_the_actual_checkout_price(self):
        rice = dict(self.catalog()[0], price=14700)
        unit = {"sku": rice["sku"], "cost": 12000, "expires_at": self.now + 86400}
        records = {
            "ready": {}, "released": {}, "high-cost": {"cost": 14500},
            "expired": {"expires_at": self.now - 10}, "held": {}, "reserved": {}, "sold": {},
            "different": {"sku": "other"}, "wrong-grade": {"grade": "A"}, "no-cost": {"cost": None},
            "too-soon": {"expires_at": self.now + 3 * 3600}, "other-grade": {"grade": "C"},
        }
        shelf = {uid: dict(unit, unit=uid, **values) for uid, values in records.items()}
        rice["units"] = [*list(records)[:-1], "ready", "unknown"]
        cheaper = dict(rice, grade="C", units=["other-grade"], price=13000)
        holds = {"_sold": ["sold"], "held": {"expires_at": self.now + 100},
                 "reserved": {"until": self.now + 120}, "released": {"until": self.now}}
        out = self.write_snapshot([rice, cheaper], shelf, holds)
        ad = out["forum_ad_155"]
        self.assertTrue(ad.startswith("[Hermes Shop]"))
        self.assertIn("한 개 기준 등급·판매가→일반 결제 총액 | ", ad)
        self.assertTrue(ad.endswith("새청무쌀5kg B 14,700→15,057원 재고 2"))
        self.assertNotIn("-abcd", ad)
        self.assertNotRegex(ad, r"5분|보증|단골5%|\d+h")
        self.assertEqual(out["targets"][0]["available"], 2)
        self.assertEqual(out["targets"][0]["checkout_total"], 15057)

    def test_incomplete_or_conflicting_live_records_do_not_generate_an_offer(self):
        rice = self.catalog()[0]
        shelf = {"u-r1": {"unit": "u-r1", "sku": rice["sku"], "cost": 12000, "expires_at": self.now + 86400}}
        for items, units, holds in (
            ([rice], {}, {}), ([rice], shelf, None), ([rice], shelf, {"_sold": "bad"}),
            ([rice], shelf, {"u-r1": {"until": "bad"}}),
            ([rice], {"u-r1": dict(shelf["u-r1"], expires_at=None)}, {}),
            ([rice], {"u-r1": dict(shelf["u-r1"], unit="other")}, {}),
            ([dict(rice, stock=0)], shelf, {}), ([dict(rice, floor_price=15000)], shelf, {}),
            ([rice, dict(rice, grade="A")], shelf, {}),
        ):
            with self.subTest(items=items, units=units, holds=holds):
                out = self.write_snapshot(items, units, holds)
                self.assertEqual(out["targets"], [])
                self.assertNotRegex(out["forum_ad_155"], r"쌀|김재희|원|보증|보류")

    def test_ad_uses_the_pack_in_the_product_name(self):
        items = [
            dict(self.catalog()[0], sku="water", name="몽베스트 무라벨 생수 2L×6병"),
            dict(self.catalog()[1], sku="eggs", name="달걀 농장 계란 10구"),
            dict(self.catalog()[2], sku="coffee", name="UCC 하와이 코나 커피 337ml 12개입"),
        ]
        ad = vr.build_forum_ad_155(items, [], self.now, max_chars=200)
        self.assertLessEqual(len(ad), 155)
        self.assertIn("생수2L×6병", ad)
        self.assertIn("계란10구", ad)
        self.assertIn("커피337ml×12개입", ad)

    def test_callout_promotes_only_the_exact_sku_and_grade_without_private_suffix(self):
        rice5 = self.catalog()[0]
        rice2 = dict(rice5, sku="G3c4127d8", name="국산 백미 쌀 2kg", units=["r2"])
        premium = dict(rice2, grade="A", price=8300, units=["r3"])
        target = {"short_name": "민아-abcd", "item_label": "쌀", "sku": rice2["sku"], "grade": "A"}
        ad = vr.build_forum_ad_155([rice5, rice2, premium], [target], self.now, max_chars=77)
        self.assertIn("민아님", ad)
        self.assertNotIn("-abcd", ad)
        self.assertIn("쌀2kg A 8,300→8,593원 재고 1", ad)
        self.assertNotIn("5kg", ad)
        self.assertLessEqual(len(ad), 77)
        tight = vr.build_forum_ad_155([rice5, rice2, premium], [target], self.now, max_chars=76)
        self.assertNotIn("민아", tight)
        self.assertLessEqual(len(tight), 76)
        for stock in ([rice5], [rice2], []):
            self.assertNotIn("민아", vr.build_forum_ad_155(stock, [target], self.now))

    def test_pack_descriptions_do_not_multiply_servings_by_contents(self):
        cases = [
            ("군산 엄마손 칼국수 3인세트(면3팩+소스동봉)", "칼국수3인세트", "×3팩"),
            ("자반고등어 /1손 (2미) / 대 / 800g 내외", "고등어1손 800g내외", "×800g"),
            ("몽베스트 무라벨 생수 2Lx6병(1팩)", "생수2L×6병", "×1팩"),
            ("정식수입 사토노유키 실큰두부 300g 1팩 상온보관", "실큰두부300g", "×1팩"),
        ]
        for name, expected, misleading in cases:
            with self.subTest(name=name):
                item = dict(self.catalog()[0], name=name)
                ad = vr.build_forum_ad_155([item], [], self.now)
                self.assertIn(expected, ad)
                self.assertNotIn(misleading, ad)

    def test_invalid_catalog_shape_is_not_treated_as_stock(self):
        out = self.write_snapshot(17, {}, {})
        self.assertEqual(out["targets"], [])
        self.assertNotIn("→", out["forum_ad_155"])

    def test_too_short_offer_budget_omits_the_callout_and_never_truncates_an_offer(self):
        ad = vr.build_forum_ad_155(self.catalog(), [], self.now, max_chars=200)
        self.assertLessEqual(len(ad), 155)
        target = {"short_name": "민경", "item_label": "계란", "sku": "Gab7c8b3d"}
        for limit in (0, 15, 40):
            small_ad = vr.build_forum_ad_155(self.catalog(), [target], self.now, max_chars=limit)
            self.assertLessEqual(len(small_ad), limit)
            self.assertNotRegex(small_ad, r"민경|계란|→|보증")

    def demand(self, text, items, profile=None):
        buyer = {"name": "최수민-1234", "thinking": text}
        return vr.compute(self.now, {"in_town": [buyer]}, items, {"buyers": {buyer["name"]: profile or {}}})

    def test_specific_item_never_selects_a_different_product_in_its_category(self):
        cases = [
            ("콩나물 사야지", "취나물"), ("시금치를 찾아요", "취나물"),
            ("녹차 떨어졌네", "둥굴레차 50T"), ("녹차를 마실 건데 차가 없네", "둥굴레차 50T"),
            ("잡곡 쌀이 필요해", "백미 쌀 2kg"), ("현미를 사야지", "새청무 쌀 5kg"),
            ("고등어 있나요", "볶음용 지리멸치 150g"), ("고등어 반찬으로 생선이 필요해", "지리멸치"),
            ("두부가 떨어졌네", "두부과자 300g"), ("두부과자가 필요해", "실큰두부 300g"),
            ("세제를 사자", "금연사탕 입냄세제거"), ("차 방향제가 필요하네", "둥굴레차 50T"),
            ("가까우면 가야지", "칼국수 3인세트"), ("15분이면 다녀올 만하네", "칼국수 3인세트"),
            ("라면 사자", "칼국수 3인세트"), ("반려견 간식 사야지", "옛날과자 2팩"),
            ("계란 사자", "계란 보관함 20구"), ("쌀이 떨어졌네", "쌀과자 2팩"),
        ]
        for text, unrelated in cases:
            with self.subTest(text=text):
                out = self.demand(text, [dict(self.catalog()[0], name=unrelated)])
                self.assertEqual(out["targets"], [])
                self.assertNotIn("최수민", out["forum_ad_155"])

    def test_specific_item_can_match_itself_even_with_a_more_popular_alternative(self):
        for text, requested, other in (
            ("콩나물 사야지", "국산 콩나물 300g", "취나물"),
            ("녹차 떨어졌네", "제주 녹차 50T", "둥굴레차 50T"),
            ("고등어가 필요해", "자반고등어 1손", "지리멸치 150g"),
            ("현미 사야지", "현미 2kg", "백미 쌀 2kg"),
            ("세제 사자", "세탁세제 1L", "금연사탕 입냄세제거"),
            ("두부가 필요해", "실큰두부 300g", "두부과자 300g"),
            ("면도 좀 사자", "칼국수 3인세트", "계란 20구"),
        ):
            with self.subTest(text=text):
                items = [dict(self.catalog()[0], name=other), dict(self.catalog()[1], name=requested)]
                out = self.demand(text, items)
                self.assertEqual([t["product"] for t in out["targets"]], [requested])
                self.assertIn("최수민님", out["forum_ad_155"])

    def test_completed_or_declined_demand_is_skipped_without_losing_another_request(self):
        items = self.catalog()
        for text in (
            "쌀은 이미 샀어요", "계란을 방금 구매했어요", "김치는 결제 완료했어",
            "쌀 사 왔으니 됐어", "계란 필요 없어요", "김치는 안 살래", "쌀은 사지 않을 거야",
            "계란은 충분히 남아 있어요", "쌀은 오늘 안 사도 돼", "계란은 원하지 않아",
            "쌀은 이미 해결했어요", "쌀은 구매 안 해요", "쌀이 집에 충분해요", "쌀은 이미 사서 됐어요",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.demand(text, items)["targets"], [])
        for text in (
            "쌀은 이미 샀고 계란을 사야지", "김치 말고 계란을 찾고 있어",
            "계란은 못 샀어", "계란은 지난번에 샀지만 이제 다 떨어졌네",
        ):
            with self.subTest(text=text):
                self.assertEqual([t["item_label"] for t in self.demand(text, items)["targets"]], ["계란"])

    def test_pack_and_grade_are_bound_to_the_requested_item(self):
        items = self.catalog() + [
            dict(self.catalog()[0], sku="G3c4127d8", name="백미 쌀 2kg", grade="A", units=["rice2"]),
            dict(self.catalog()[0], sku="G3c4127d8", name="백미 쌀 2kg", grade="B", units=["rice2b"]),
        ]
        for text in ("쌀 2kg A등급 필요해", "A등급 2000g 쌀이 필요해", "쌀 5kg 말고 2kg A등급 찾아요"):
            with self.subTest(text=text):
                out = self.demand(text, items)
                self.assertEqual([(t["sku"], t["grade"]) for t in out["targets"]], [("G3c4127d8", "A")])
                self.assertIn("최수민님 백미쌀2kg!", out["forum_ad_155"])
        for text in ("계란 10구 찾아요", "쌀 10kg 사자", "쌀 5kg A등급 필요해", "쌀 3킬로 살 거야",
                     "쌀 5kg B등급 말고"):
            with self.subTest(text=text):
                self.assertEqual(self.demand(text, items)["targets"], [])
        out = self.demand("쌀 3kg이랑 계란 20구 사자", items)
        self.assertEqual([t["item_label"] for t in out["targets"]], ["계란"])

    def test_postpositions_do_not_hide_completed_or_declined_purchases(self):
        for text in ("쌀은 필요가 없어요", "쌀은 필요는 없어요", "계란은 구매를 완료했어요",
                     "김치는 결제를 했습니다", "쌀 말고 5kg짜리 밀가루가 필요해",
                     "쌀은 제외하고 5kg 밀가루를 사고 싶어요", "계란 대신 20구 보관함을 찾아요"):
            with self.subTest(text=text):
                out = self.demand(text, self.catalog())
                self.assertEqual(out["targets"], [])
                self.assertNotIn("최수민", out["forum_ad_155"])
        for text in ("쌀은 필요가 없고 계란이 필요해요", "쌀은 구매를 완료했어요. 계란은 필요합니다",
                     "계란은 구매를 완료하지 못했어요", "계란 10구 말고 20구 부탁해요"):
            with self.subTest(text=text):
                out = self.demand(text, self.catalog())
                self.assertEqual([t["item_label"] for t in out["targets"]], ["계란"])

    def test_water_bottle_count_does_not_match_the_number_of_packs(self):
        water = [dict(self.catalog()[0], name="몽베스트 무라벨 생수 2Lx6병(1팩)")]
        for text in ("생수 500mlx6병 필요해", "생수 1병 필요해", "생수 한 병 찾아요", "생수 6팩 사자"):
            with self.subTest(text=text):
                self.assertEqual(self.demand(text, water)["targets"], [])
        for text in ("생수 2Lx6병 필요해", "생수 한 팩 사자", "생수 6병 찾아요"):
            with self.subTest(text=text):
                self.assertEqual(self.demand(text, water)["matched_count"], 1)

    def test_multiplier_and_roll_length_must_match_the_named_pack(self):
        cases = [
            ("몽베스트 생수 2L×6병(1팩)", "생수 2L×1 찾아요", "생수 2L×6 찾아요"),
            ("몽베스트 생수 2Lx6병(1팩)", "생수 2L X 1 사자", "생수 2L X 6 사자"),
            ("후디스 그릭요거트 400g 2개", "요거트 400g×1 살래", "요거트 400g×2 살래"),
            ("크리넥스 35mX24롤", "휴지 30m 24롤 사야지", "휴지 35m 24롤 사야지"),
            ("크리넥스 35mX24롤", "휴지 30m×24롤 사자", "휴지 35m×24롤 사자"),
            ("크리넥스 24롤", "휴지 30m 24롤 찾아요", "휴지 24롤 찾아요"),
        ]
        for name, wrong, exact in cases:
            with self.subTest(name=name, request=wrong):
                items = [dict(self.catalog()[0], name=name)]
                self.assertEqual(self.demand(exact, items)["matched_count"], 1)
                out = self.demand(wrong, items)
                self.assertEqual(out["targets"], [])
                self.assertNotIn("최수민", out["forum_ad_155"])

    def test_offer_and_callout_show_bare_multiplier_and_length(self):
        for name, text, label in (
            ("후디스 그릭요거트 400g×2", "요거트 필요해", "그릭요거트400g×2"),
            ("후디스 그릭요거트 400g X 2", "요거트 필요해", "그릭요거트400g×2"),
            ("크리넥스 35mX24롤", "휴지 사야지", "크리넥스35m×24롤"),
        ):
            with self.subTest(name=name):
                out = self.demand(text, [dict(self.catalog()[0], name=name)])
                self.assertIn("최수민님 " + label + "!", out["forum_ad_155"])
                self.assertIn(label + " B 14,259→14,611원 재고 1", out["forum_ad_155"])

    def test_quoted_ad_separates_grade_and_stock_from_the_real_pack(self):
        for name, text, label in (
            ("[도드람한돈] 생 삼겹살 구이용 500g", "삼겹살 사자", "생 삼겹살500g"),
            ("냉동 삼겹살 구이용 500g", "삼겹살 사자", "삼겹살500g"),
            ("몽베스트 생수 2Lx6병(1팩)", "생수 사자", "생수2L×6병"),
            ("동서 둥굴레차 50T 60g", "둥굴레차 사자", "둥굴레차50T 60g"),
        ):
            with self.subTest(product=name):
                item = dict(self.catalog()[0], name=name, price=9410, units=["u1", "u2", "u3", "u4"])
                ad = self.demand(text, [item])["forum_ad_155"]
                self.assertIn(f"님 {label}! 한 개 기준 등급·판매가→일반 결제 총액 | ", ad)
                self.assertTrue(ad.endswith(f"| {label} B 9,410→9,714원 재고 4"))
                self.assertNotRegex(ad, r"\d+개")

    def test_mislabelled_target_cannot_call_out_a_buyer_for_an_unrelated_sku(self):
        bad = {"short_name": "선우", "item_label": "생수", "sku": "G4896d826"}
        ad = vr.build_forum_ad_155(self.catalog(), [bad], self.now)
        self.assertNotIn("선우", ad)

    def test_paid_history_precedes_welcome_back_and_never_overrides_an_explicit_pack(self):
        rice = self.catalog()[0]
        small = dict(rice, sku="G3c4127d8", name="백미 쌀 2kg", units=["small"])
        items = [rice, small]
        profiles = {
            "가영-0001": {"settles": 0, "bought_before": True, "welcome_back": True, "skus": []},
            "지호-0002": {"settles": 2, "tier": "lost", "skus": [small["sku"]]},
            "민서-0003": {"settles": 1, "skus": [rice["sku"]]},
        }
        village = {"in_town": [{"name": name, "thinking": "쌀이 떨어졌네"} for name in profiles]}
        out = vr.compute(self.now, village, items, {"buyers": profiles})
        self.assertEqual([(t["short_name"], t["regular"]) for t in out["targets"]],
                         [("지호", True), ("민서", True), ("가영", False)])
        self.assertEqual(out["targets"][0]["sku"], small["sku"])
        self.assertIn("지호님 백미쌀2kg", out["forum_ad_155"])
        out = self.demand("쌀 5kg을 사자", items, profiles["지호-0002"])
        self.assertEqual(out["targets"][0]["sku"], rice["sku"])

    def test_recent_store_complaint_and_declared_preferences_are_respected(self):
        for profile in (
            {"settles": 4, "open_issue": {"kind": "complaint"}},
            {"settles": 4, "mood": {"word": "불만"}}, {"refused": ["쌀은"]}, {"grade_floor": "A"},
        ):
            with self.subTest(profile=profile):
                out = self.demand("쌀 떨어졌어", self.catalog(), profile)
                self.assertEqual(out["targets"], [])
                self.assertNotIn("최수민", out["forum_ad_155"])
        out = self.demand("쌀이랑 계란이 필요해", self.catalog(), {"refused": ["쌀"]})
        self.assertEqual([t["item_label"] for t in out["targets"]], ["계란"])

    def crowded_ad(self, profile, request="계란 20구 필요해", fallback=False):
        rice, _, eggs = self.catalog()[:3]
        rice = dict(rice, units=["r1", "r2", "r3", "r4"])
        crowd = [{"name": f"가{i:02d}-x", "thinking": "쌀 사자", "feeling_good": False,
                  "feeling_about": "타점"} for i in range(13)]
        crowd.append({"name": "재방문-y", "thinking": request})
        profiles = {"재방문-y": profile}
        # Let even a legacy two-SKU profile compete from outside the head.
        if "settles" not in profile:
            profiles.update({h["name"]: {"bought_before": True} for h in crowd[:-1]})
        if fallback:
            crowd.append({"name": "누적-z", "thinking": "쌀 사자"})
            profiles["누적-z"] = {"settles": 2, "skus": ["other"]}
        return vr.compute(self.now, {"in_town": crowd}, [rice, eggs], {"buyers": profiles})

    def test_reserves_one_callout_for_a_matching_paid_sku_beyond_the_top_twelve(self):
        out = self.crowded_ad({"settles": 1, "skus": ["Gab7c8b3d"]}, fallback=True)
        self.assertEqual(out["matched_count"], 15)
        self.assertEqual([t["short_name"] for t in out["targets"]], [f"가{i:02d}" for i in range(12)])
        ad = out["forum_ad_155"]
        self.assertIn("재방문님 계란20구", ad)
        self.assertIn("계란20구 B 7,145→7,426원 재고 1", ad)
        self.assertIn("가00·가01님 새청무쌀5kg", ad)
        self.assertNotRegex(ad, "가02|누적")

    def test_reserves_a_fallback_only_for_two_actual_settlements(self):
        for history in ({"bought_before": True, "skus": ["Gab7c8b3d", "other"]},
                        {"settles": 0, "bought_before": True, "welcome_back": True},
                        {"settles": 1, "skus": ["other"]}, {"settles": True, "skus": ["Gab7c8b3d"]},
                        {"settles": "2", "skus": ["Gab7c8b3d"]}):
            with self.subTest(history=history):
                control = self.crowded_ad(history)["forum_ad_155"]
                self.assertIn("가00·가01·가02님 새청무쌀5kg", control)
                ad = self.crowded_ad(history, fallback=True)["forum_ad_155"]
                self.assertIn("누적", ad)
                self.assertIn("가00", ad)
                self.assertIn("가01", ad)
                self.assertNotRegex(ad, "재방문|가02")

    def test_a_past_payment_cannot_revive_a_refusal_wrong_pack_or_missing_demand(self):
        for request, extra in (("계란 안 사요", {}), ("계란 10구 사자", {}), ("계란 A등급 사자", {}),
                               ("", {}), ("계란 사자", {"refused": ["계란"]}),
                               ("계란 사자", {"open_issue": {"kind": "complaint"}})):
            with self.subTest(request=request, extra=extra):
                paid = dict(extra, settles=3, skus=["Gab7c8b3d"])
                out = self.crowded_ad(paid, request)
                self.assertEqual(out["matched_count"], 13)
                self.assertNotIn("재방문", out["forum_ad_155"])

    def test_already_selected_repeat_does_not_claim_another_slot_or_change_order(self):
        rice = dict(self.catalog()[0], units=["r1", "r2", "r3"])
        first = dict(short_name="가", sku=rice["sku"], grade="B", item_label="쌀")
        paid = dict(first, short_name="나", verified=True, settles=1, prior_sku=True)
        targets = [first, paid, dict(first, short_name="다"), dict(paid, short_name="라")]
        ad = vr.build_forum_ad_155([rice], targets, self.now)
        self.assertIn("가·나·다님 새청무쌀5kg!", ad)
        self.assertNotIn("라", ad)

    def test_one_verified_unit_cannot_cover_two_names_or_borrow_another_grade(self):
        rice = dict(self.catalog()[0], units=["r1", "r2"])
        namul = dict(self.catalog()[1], sku="G159be1f8", name="[반찬천국] 취나물", price=2555)
        premium = dict(namul, grade="A", units=["a1", "a2"])
        first = dict(short_name="앞순위", item_label="취나물", sku=namul["sku"], grade="B", available=20)
        grain = dict(short_name="쌀일", item_label="쌀", sku=rice["sku"], grade="B")
        targets = [first, dict(first, short_name="특등", grade="A"), grain,
                   dict(first, short_name="재방문", verified=True, settles=1, prior_sku=True),
                   dict(grain, short_name="쌀이")]
        ad = vr.build_forum_ad_155([rice, namul, premium], targets, self.now)
        self.assertIn("재방문님 취나물", ad)
        self.assertNotRegex(ad, "앞순위|특등")
        self.assertIn("취나물 B 2,555→2,790원 재고 1", ad)
        self.assertIn("쌀일·쌀이님 새청무쌀5kg", ad)

    def test_ambiguous_display_names_are_skipped_even_when_one_has_no_request(self):
        village = {"in_town": [{"name": "동명-a", "thinking": "쌀 필요해"}, {"name": "동명-b"},
                               {"name": "유일-c", "thinking": "계란 사자"}]}
        out = vr.compute(self.now, village, self.catalog(), {"buyers": {
            "동명-a": {"settles": 3, "skus": ["G08f8a849"]}}})
        self.assertNotIn("동명", out["forum_ad_155"])
        self.assertIn("유일님 계란20구", out["forum_ad_155"])
        saved = json.loads(json.dumps(out["targets"]))
        replay = vr.build_forum_ad_155(self.catalog(), saved, self.now)
        self.assertNotIn("동명", replay)
        self.assertIn("유일님 계란20구", replay)
        ambiguous = [dict(short_name="동명-" + suffix, item_label="쌀", sku="G08f8a849") for suffix in "ab"]
        self.assertNotIn("동명", vr.build_forum_ad_155(self.catalog(), ambiguous, self.now))

    def test_stale_pack_and_overlong_callout_cannot_displace_a_fitting_repeat(self):
        rice = dict(self.catalog()[0], units=["r1", "r2"])
        paid = dict(short_name="재방문", sku=rice["sku"], item_label="쌀", grade="B",
                    product="새청무 쌀 5kg", verified=True, settles=1, prior_sku=True)
        stale = dict(paid, short_name="옛규격", product="새청무 쌀 2kg")
        extra = dict(paid, short_name="아주긴추가이름", settles=0)
        ad = vr.build_forum_ad_155([rice], [stale, paid, extra], self.now, max_chars=84)
        self.assertNotRegex(ad, "옛규격|아주긴")
        self.assertIn("재방문님 새청무쌀5kg!", ad)
        self.assertTrue(ad.endswith("새청무쌀5kg B 14,259→14,611원 재고 2"))
        self.assertLessEqual(len(ad), 84)

    def test_tight_ad_keeps_three_complete_offers_with_spaced_grade_and_pork_label(self):
        rice = dict(self.catalog()[0], units=["r1", "r2", "r3", "r4"])
        pork = dict(self.catalog()[1], sku="G6e208aec", name="[도드람한돈] 생 삼겹살 구이용 500g", price=9410)
        namul = dict(self.catalog()[2], sku="G159be1f8", name="[반찬천국] 취나물", price=2555)
        targets = [
            dict(short_name="일순위", sku=rice["sku"], item_label="쌀", grade="B"),
            dict(short_name="이순위", sku=pork["sku"], item_label="삼겹살", grade="B"),
            dict(short_name="삼순위", sku=rice["sku"], item_label="쌀", grade="B"),
        ]
        ad = vr.build_forum_ad_155([rice, pork, namul], targets, self.now)
        self.assertIn("일순위·삼순위님 새청무쌀5kg,이순위님 생 삼겹살500g!", ad)
        self.assertIn("새청무쌀5kg B 14,259→14,611원 재고 4·생 삼겹살500g B 9,410→9,714원 재고 1·", ad)
        self.assertTrue(ad.endswith("취나물 B 2,555→2,790원 재고 1"))
        self.assertLessEqual(len(ad), 155)
        roomy = vr.build_forum_ad_155([rice, pork, namul], [], self.now)
        self.assertEqual(roomy.count(" · "), 2)

    def test_a_pack_beyond_the_product_preview_survives_replay_but_not_a_pack_change(self):
        prefix = "[제품설명] " + "유기농 " * 9 + "새청무 쌀 "
        rice = dict(self.catalog()[0], name=prefix + "5kg")
        out = self.demand("쌀 5kg 필요해", [rice], {"settles": 1, "skus": [rice["sku"]]})
        self.assertEqual(out["targets"][0]["product"], prefix[:40])
        self.assertIn("님 새청무쌀5kg!", out["forum_ad_155"])
        replay = vr.build_forum_ad_155([rice], out["targets"], self.now)
        self.assertIn("님 새청무쌀5kg!", replay)
        changed = vr.build_forum_ad_155([dict(rice, name=prefix + "2kg")], out["targets"], self.now)
        self.assertNotIn("님", changed)

    def test_shortened_catalog_name_cannot_turn_a_saved_double_pack_into_a_single(self):
        preview = "국산 " * 10 + "그릭요거트 400g"
        yogurt = dict(self.catalog()[0], sku="G5e1cf31d", name=preview + "×2")
        out = self.demand("요거트 400g×2 사자", [yogurt], {"settles": 1, "skus": [yogurt["sku"]]})
        saved = json.loads(json.dumps(out["targets"]))
        self.assertEqual(saved[0]["product"], preview)
        replay = vr.build_forum_ad_155([yogurt], saved, self.now)
        self.assertIn("님 그릭요거트400g×2!", replay)
        single = vr.build_forum_ad_155([dict(yogurt, name=preview)], saved, self.now)
        self.assertNotIn("님", single)
        self.assertIn("그릭요거트400g B 14,259→14,611원 재고 1", single)

    def rotation_catalog(self):
        rice, kimchi, eggs = self.catalog()[:3]
        return [rice, eggs, kimchi,
                dict(rice, sku="G159be1f8", name="[반찬천국] 취나물", price=2555, units=["n"]),
                dict(rice, sku="G00b8acf0", name="몽베스트 생수 2Lx6병(1팩)", price=5864, units=["w"]),
                dict(rice, sku="G0746760c", name="동서 둥굴레차 50T 60g", price=2907, units=["t"])]

    def test_one_unnamed_staple_varies_across_radar_periods_with_two_fixed_callouts(self):
        items = self.rotation_catalog()
        targets = [dict(short_name="가", sku="G08f8a849", grade="B", item_label="쌀",
                        verified=True, settles=1, prior_sku=True),
                   dict(short_name="나", sku="Gab7c8b3d", grade="B", item_label="계란")]
        tails = set()
        for period in range(4):
            now = self.now + period * 180
            ad = vr.build_forum_ad_155(items, targets, now)
            self.assertEqual(ad, vr.build_forum_ad_155(items[::-1], targets, now + 179))
            self.assertLessEqual(len(ad), 155)
            self.assertIn("가님 새청무쌀5kg,나님 계란20구!", ad)
            self.assertIn("새청무쌀5kg B 14,259→14,611원 재고 1 · 계란20구 B 7,145→7,426원 재고 1 · ", ad)
            tails.add(ad.rsplit(" · ", 1)[1])
        self.assertEqual(tails, {"총각김치2kg B 10,200→10,512원 재고 1", "취나물 B 2,555→2,790원 재고 1",
                                 "생수2L×6병 B 5,864→6,132원 재고 1", "둥굴레차50T 60g B 2,907→3,146원 재고 1"})

    def test_rotation_preserves_fit_rice_and_fourth_offer_and_skips_unavailable_or_other_grades(self):
        items = self.rotation_catalog()
        eggs = dict(short_name="나", sku="Gab7c8b3d", grade="B", item_label="계란")
        rice = dict(short_name="가", sku="G08f8a849", grade="B", item_label="쌀")
        namul = dict(short_name="다", sku="G159be1f8", grade="B", item_label="취나물")
        limited = items[:3] + [dict(items[3], stock=0), dict(items[4], grade="C"),
                               dict(items[5], expires_at=self.now + 3600), self.catalog()[3]]
        for period in range(5):
            now = self.now + period * 180
            wide = vr.build_forum_ad_155(items, [], now)
            self.assertEqual(wide.count("원 재고 "), 4)
            pinned = vr.build_forum_ad_155(items, [eggs, namul], now)
            self.assertTrue(pinned.endswith("새청무쌀5kg B 14,259→14,611원 재고 1"))
            tight = vr.build_forum_ad_155(items, [rice, eggs], now, max_chars=139)
            self.assertLessEqual(len(tight), 139)
            self.assertEqual(tight.count("원 재고 "), 3)
            self.assertTrue(tight.endswith("취나물 B 2,555→2,790원 재고 1"))
            stock = vr.build_forum_ad_155(limited, [rice, eggs], now)
            self.assertTrue(stock.endswith("총각김치2kg B 10,200→10,512원 재고 1"))

    def test_prioritizes_competitor_unhappy_and_regulars_and_skips_own_unhappy(self):
        village = {
            "weekday": "금요일", "part": "아침", "weather": "맑음",
            "market_day": True, "payday": False,
            "in_town": [
                {"name": "서선아-f392", "lives_in": "새동네", "feeling_good": False, "feeling_about": "아마-ZONE",
                 "feeling": "좀 찜찜", "thinking": "집에 쌀이 떨어졌겠네"},
                {"name": "김단골-1111", "lives_in": "장터거리", "thinking": "계란 반찬 해먹어야지"},
                {"name": "박신규-2222", "lives_in": "윗마을", "thinking": "김치 사러 가야지"},
                {"name": "이불만-3333", "lives_in": "아랫마을", "feeling_good": False, "feeling_about": "Hermes Shop",
                 "feeling": "답답", "thinking": "쌀이 떨어졌네"},
                {"name": "최우유-4444", "lives_in": "강건너", "thinking": "우유가 다 떨어졌네"},
            ],
        }
        profiles = {"buyers": {"김단골-1111": {"bought_before": True}}}
        out = vr.compute(self.now, village, self.catalog(), profiles)
        names = [t["name"] for t in out["targets"]]
        self.assertEqual(names, ["서선아-f392", "김단골-1111", "박신규-2222"])
        self.assertTrue(out["targets"][0]["competitor_unhappy"])
        self.assertTrue(out["targets"][1]["regular"])
        self.assertIn(("우유", 1), out["unmet_in_town"])
        # Golden 155-char forum ad check
        self.assertLessEqual(len(out["forum_ad_155"]), 155)
        self.assertIn("장날", out["forum_ad_155"])
        self.assertIn("서선아님", out["forum_ad_155"])
        self.assertNotIn("단골5%", out["forum_ad_155"])

    def test_forum_ad_never_exceeds_155_chars_even_with_many_items(self):
        items = self.catalog() + [
            {"sku": f"Gx{i}", "name": f"테스트 상품명 {i} 매우 긴 이름", "grade": "B", "price": 5000 + i,
             "units": [f"u{i}"], "expires_at": self.now + 100 * 3600} for i in range(15)
        ]
        targets = [{"short_name": f"손님{i}", "item_label": "쌀", "sku": "G08f8a849"} for i in range(5)]
        ad = vr.build_forum_ad_155(items, targets, self.now, market_day=False, payday=True)
        self.assertLessEqual(len(ad), 155)
        self.assertIn("월급날", ad)
        self.assertIn("새청무쌀5kg", ad)

    def test_ignores_items_expiring_within_3h(self):
        village = {"in_town": [{"name": "김-1", "thinking": "계란 찾아요"}]}
        only_expiring = [self.catalog()[-1]]
        out = vr.compute(self.now, village, only_expiring, {})
        self.assertEqual(out["targets"], [])

    def test_callout_never_mentions_item_missing_from_155_char_offers(self):
        items = [
            {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg", "grade": "B", "price": 14259,
             "units": ["u-r"], "expires_at": self.now + 440 * 3600},
            {"sku": "G6e208aec", "name": "[도드람한돈] 생 삼겹살 구이용 500g", "grade": "B", "price": 9400,
             "units": ["u-p"], "expires_at": self.now + 500 * 3600},
            {"sku": "G65142db1", "name": "(냉장) 다담 된장/청국장 양념", "grade": "B", "price": 13438,
             "units": ["u-d"], "expires_at": self.now + 400 * 3600},
            {"sku": "G180066f2", "name": "군산 엄마손 칼국수 3인세트", "grade": "B", "price": 5904,
             "units": ["u-n"], "expires_at": self.now + 360 * 3600},
            {"sku": "G527d0404", "name": "[옛날과자 2팩] 왕소라/ 왕고구마/", "grade": "B", "price": 3837,
             "units": ["u-s"], "expires_at": self.now + 320 * 3600},
            {"sku": "Gab7c8b3d", "name": "한계란 난각번호 1번 계란 20구", "grade": "C", "price": 6875,
             "units": ["u-e"], "expires_at": self.now + 12 * 3600},
        ]
        targets = [
            {"short_name": "김진혁", "item_label": "쌀", "sku": "G08f8a849"},
            {"short_name": "배진선", "item_label": "계란", "sku": "Gab7c8b3d"},
        ]
        ad = vr.build_forum_ad_155(items, targets, self.now)
        self.assertLessEqual(len(ad), 155)
        head, body = ad.split("!", 1) if "!" in ad else ("", ad)
        if "계란" in head:
            self.assertIn("계란", body)
        self.assertLess(body.index("계란"), body.index("왕소라") if "왕소라" in body else len(body))
        # C-grade egg with only 4h left (< 6h) must not be called out or prioritized ahead of core A/B
        items_short = [dict(it) for it in items]
        items_short[-1]["expires_at"] = self.now + 4 * 3600
        ad_short = vr.build_forum_ad_155(items_short, targets, self.now)
        self.assertLessEqual(len(ad_short), 155)
        head_s, body_s = ad_short.split("!", 1) if "!" in ad_short else ("", ad_short)
        self.assertNotIn("계란", head_s)

    def test_core_hold_ranks_ahead_of_non_core_snacks(self):
        self.assertCountEqual(vr.PRIORITY_SKUS, CORE_HOLD)
        self.assertIn("G82c2dc86", vr.PRIORITY_SKUS)
        self.assertIn("G1f5bc355", vr.PRIORITY_SKUS)
        items = [
            {"sku": "G527d0404", "name": "[옛날과자 2팩] 왕소라/ 왕고구마/", "grade": "B", "price": 3837,
             "units": ["u-s"], "expires_at": self.now + 320 * 3600},
            {"sku": "G82c2dc86", "name": "Fresh 노르웨이산 자반고등어 1손", "grade": "B", "price": 6336,
             "units": ["u-m"], "expires_at": self.now + 100 * 3600},
            {"sku": "G1f5bc355", "name": "당일수확 GAP인증 쌈채소 모듬 1kg", "grade": "B", "price": 5900,
             "units": ["u-v"], "expires_at": self.now + 80 * 3600},
            {"sku": "G08f8a849", "name": "독도사랑 새청무 쌀 5kg", "grade": "B", "price": 14259,
             "units": ["u-r"], "expires_at": self.now + 300 * 3600},
        ]
        ad = vr.build_forum_ad_155(items, [], self.now)
        self.assertLessEqual(len(ad), 155)
        self.assertIn("새청무쌀5kg", ad)
        self.assertIn("고등어", ad)
        self.assertIn("쌈채소", ad)
        self.assertLess(ad.index("고등어"), ad.index("옛날과자") if "옛날과자" in ad else len(ad))

    def test_doenjang_and_snack_callouts_render_matching_offer_text_for_g15(self):
        items = [
            {"sku": "G65142db1", "name": "(냉장) 다담 된장/청국장/우렁강된장 양념 3개", "grade": "B", "price": 13438,
             "units": ["u-d"], "expires_at": self.now + 400 * 3600},
            {"sku": "G527d0404", "name": "[옛날과자 2팩] 왕소라/ 왕고구마/", "grade": "B", "price": 3837,
             "units": ["u-s"], "expires_at": self.now + 320 * 3600},
        ]
        targets = [
            {"short_name": "오봉수", "item_label": "된장", "sku": "G65142db1"},
            {"short_name": "김간식", "item_label": "과자", "sku": "G527d0404"},
        ]
        ad = vr.build_forum_ad_155(items, targets, self.now)
        self.assertLessEqual(len(ad), 155)
        head, body = ad.split("!", 1)
        self.assertIn("된장", head)
        self.assertIn("된장", body)
        self.assertIn("과자", head)
        self.assertIn("과자", body)


if __name__ == "__main__":
    unittest.main()
