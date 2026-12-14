"""Direct restock and forum regressions for the five milk inquiries on 12-02."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import demand_signal
import harness_check as harness
from pack_demand import pack_fits, resolve_previous_pack


NOW = 1_800_000_000
BULK = "일반 우유 200mL ×24"
SINGLE = "일반 우유 200ml 1팩"
ASKS = [
    "가족이 먹을 우유랑 요거트가 필요합니다.",
    "아이 아침용 우유는 24팩 같은 대용량 말고 작은 묶음이나 낱개로 찾고요, 찌개용 두부 한 팩이랑 고기 500g 안팎도 필요합니다.",
    "두부 1팩 재고가 있나요? 취나물이나 다른 나물, 아이 먹일 24팩 아닌 소량 우유도 찾습니다.",
    "쌀 5kg이나 소포장 쌀 있어요? 아이들 먹일 소포장 일반 우유도요.",
    "남편이랑 먹을 작은 포장 우유나 동료들과 나눠 마실 믹스커피 소포장도 있나요?",
]


def market(names):
    return [{"ts": NOW - 60, "kind": "settle", "data": {"sku": sku, "name": name, "amount": 5000, "grade": "B"}}
            for sku, name in names.items() for _ in range(12 if sku == "Gbulk" else 3)]


class PackDemandTest(unittest.TestCase):
    def test_staple_and_hero_check_cost_at_the_actual_shortage(self):
        names = {"Gtofu": "멸균 상온 두부", "Grice": "쌀 5kg", "Gtea": "홍차", "Gspice": "후추", "Goil": "올리브유"}
        costs = {"Gtofu": 2563, "Grice": 2500, "Gtea": 2450, "Gspice": 2450, "Goil": 2600}
        ledger = [{"kind": "settle", "ts": NOW - 60, "data": {"sku": sku, "shop": harness.SHOP_URL,
                   "name": name, "grade": "B", "amount": 2901}} for sku, name in names.items() for _ in range(100)]
        # These are our own costs, so the 100 sales can establish profitable sell-through.
        ledger += [{"kind": "supply", "ts": NOW - 60, "data": {"sku": sku, "total": cost, "qty": 1,
                  "shop": harness.SHOP_NAME}}
                   for sku, cost in costs.items()]
        forecast = {r["sku"]: r for r in demand_signal.compute(NOW, ledger, cache={})["rows"]}
        catalog = [{"sku": sku, "name": name} for sku, name in names.items()]
        # All four sell well. Tofu still loses on a one-unit purchase even with the staple uplift.
        # At 3 units rice covers its fee. Tea can cover its fee in bulk, but needs just one today.
        with tempfile.TemporaryDirectory() as path, patch.object(harness, "R", Path(path)), patch.object(harness, "DRY", True), \
                patch.object(harness, "staples", return_value=[(s, names[s], 100) for s in ("Gtofu", "Grice", "Goil")]):
            (Path(path) / "benchmark.json").write_text(json.dumps({"top15": [{"sku": s, "name": n} for s, n in names.items()]}))
            shop = {"stock": {"Gtofu": 5, "Gtea": 7}}
            rows = harness.restock(NOW, ledger, catalog, shop=shop, forecast=forecast)
        buys = {r.get("sku", r["item"]): r for r in rows if r.get("target_held", 0) > r.get("held_now", 0)}
        self.assertNotIn("Gtofu", buys)
        self.assertNotIn("Gtea", buys)
        self.assertNotIn("Goil", buys)  # only the 1.03 buy cap, above the intended retail price, covers its costs
        self.assertIn("Grice", buys)
        self.assertIn("Gspice", buys)

    def test_previous_pack_is_opt_in_and_does_not_replace_a_new_request(self):
        hist = [{"them": "쌀 5kg 찾습니다."}]
        ref = "쌀 지난번 규격으로요."
        self.assertIn("쌀 5kg", resolve_previous_pack(ref, hist + [{"them": ref}]))
        for text in ("쌀 있나요?", "쌀 2kg이요, 지난번 규격은 말고요.", "쌀이랑 우유 지난번 규격으로요."):
            self.assertEqual(resolve_previous_pack(text, hist), text)
        self.assertEqual(resolve_previous_pack(ref, [{"them": "쌀 5kg 말고요."}]), ref)
        self.assertEqual(resolve_previous_pack(ref, [{"them": "쌀 2kg 또는 5kg"}, {"you": "쌀 10kg 있어요"}]), ref)

    def test_a_loss_may_switch_a_generic_pack_without_switching_an_explicit_variety(self):
        names = {"first": "새청무 쌀 5kg", "alt": "국산 백미 쌀 5kg", "small": "국산 백미 쌀 2kg"}
        sales = {"first": 100, "alt": 18, "small": 200}
        def pick(phrase):
            return harness.restock_candidate("쌀", {"customer": phrase}, names, sales, costly={"first"})[2]
        self.assertEqual(pick("쌀 5kg 찾아요."), "alt")
        self.assertEqual(pick("새청무 쌀 5kg만 주세요."), "first")
        self.assertEqual(pick("백미 말고 새청무 쌀 5kg 주세요."), "first")

    def restock(self, inquiries, names, reply="우유: 요청 조건에 맞는 재고가 없습니다."):
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            talks = [{"ts": NOW - 120 + i, "text": row[1], "from": row[0], "reply": row[2] if len(row) > 2 else reply}
                     for i, row in enumerate(inquiries)]
            (root / "logs/talk.jsonl").write_text("\n".join(map(json.dumps, talks)))
            catalog = [{"sku": sku, "name": name, "kind": "food", "shelf_hours": 24 if "우유" in name else 720}
                       for sku, name in names.items()]
            # A pack match needs a known stock count and cost evidence to become a buyable trial.
            ledger = market(names) + [{"kind": "supply", "ts": NOW - 60,
                      "data": {"sku": sku, "qty": 1, "total": 3000}} for sku in names]
            forecast = {r["sku"]: r for r in demand_signal.compute(NOW, ledger, catalog, cache={})["rows"]}
            with patch.object(harness, "R", root):
                return harness.restock(NOW, ledger, catalog, shop={"stock": {}}, forecast=forecast)

    def test_five_buyers_do_not_create_case_demand(self):
        buyers = list(zip("abcde", ASKS))
        rows = self.restock(buyers + [(buyer, "우유는요?") for buyer, _ in buyers], {"Gbulk": BULK})
        self.assertFalse(any(r.get("target_held") for r in rows))
        self.assertIn("직접 문의 5명", next(r["verdict"] for r in rows if r["item"] == "우유"))
        row = next(r for r in self.restock(buyers, {"Gsingle": SINGLE, "Gbulk": BULK}) if r.get("missed"))
        self.assertEqual((row["sku"], row["missed_buyers_24h"]), ("Gsingle", 5))

    def test_fresh_path_and_explicit_case_remain_actionable(self):
        buyers = list(zip("abcde", ASKS))
        rows = self.restock(buyers, {"Gbulk": BULK}, reply="입고 확인 중입니다.")
        self.assertFalse(any(r.get("target_held") for r in rows))
        explicit = [(buyer, "두부 1팩과 우유 24팩 묶음도 주세요.") for buyer in "abcde"]
        rows = self.restock(explicit, {"Gbulk": BULK, "Gsingle": SINGLE}, reply="입고 확인 중입니다.")
        row = next(r for r in rows if r.get("direct_asks_24h"))
        self.assertEqual((row["sku"], row["direct_asks_24h"]), ("Gbulk", 5))

    def test_unlabelled_pack_and_excluded_weights(self):
        self.assertFalse(pack_fits("소량 우유", "흰우유 200ml"))
        self.assertFalse(pack_fits("우유 24팩은 원하지 않아요", BULK))
        self.assertTrue(pack_fits("우유 24팩은 원하지 않아요", SINGLE))
        self.assertTrue(pack_fits("우유 낱개 말고 24팩", BULK))
        self.assertFalse(pack_fits("소포장 우유", "흰우유 낱개 포장 24팩"))
        self.assertTrue(pack_fits("가자미 0.5kg만", "가자미 500g"))
        self.assertFalse(pack_fits("가자미 0.5kg만", "가자미 1.4kg"))

    def test_returning_buyer_creates_one_trial_until_matching_offer_or_withdrawal(self):
        names = {"G5": "새청무 쌀 5kg", "G2": "백미 쌀 2kg"}
        wrong = "백미 쌀 2kg / B등급 / 4000 credits"
        correct = "새청무 쌀 5kg / B등급 / 9000 credits"
        talks = [("buyer", "쌀 5kg 구합니다.", wrong), ("buyer", "쌀 다시 들어왔나요?", "확인 중입니다.")]
        def demand(rows):
            return [(r["sku"], r["target_held"], r["missed_buyers_24h"]) for r in self.restock(rows, names) if r.get("missed")]
        self.assertEqual(demand(talks), [("G5", 1, 1)])
        self.assertEqual(demand(talks + [("buyer", "쌀 아직 있어요?", correct)]), [])
        self.assertEqual(demand(talks + [("buyer", "쌀은 이미 샀습니다.", wrong)]), [])
        self.assertEqual(demand([("buyer", "쌀 있나요?", "재고가 없습니다.")]), [])
        self.assertEqual(demand([("buyer", "쌀 2kg 말고요.", "재고가 없습니다.")]), [])
        other = ("other", "쌀 2kg 찾습니다.", "재고가 없습니다.")
        self.assertCountEqual(demand(talks + [other]), [("G2", 1, 1), ("G5", 1, 1)])

    def test_forum_preserves_pack_terms_and_conservative_legacy_data(self):
        names = {"Gbulk": BULK, "Gsingle": SINGLE}
        ledger = market(names) + [{"kind": "supply", "ts": NOW - 60, "data": {"sku": sku, "qty": 1, "total": 3000}}
                                  for sku in names]
        posts = {i: {"id": i, "ts": NOW - 120, "author": i+1, "text": text,
                     "items": [{"item": "우유", "outcome": "looking"}]} for i, text in enumerate(ASKS)}
        posts[8] = {"id": 8, "ts": NOW - 90, "author": "legacy", "items": [{"item": "우유", "outcome": "looking"}]}
        rows = demand_signal.compute(NOW, ledger, cache=posts)["rows"]
        self.assertEqual({r["sku"]: r["forum_unmet_6h"] for r in rows}, {"Gbulk": 1, "Gsingle": 5})
        with tempfile.TemporaryDirectory() as path, patch.object(demand_signal, "CACHE", Path(path)/"cache.jsonl"):
            demand_signal.CACHE.write_text(json.dumps(posts[8]) + "\n")
            page = [{"id": 8, "role": "buyer", "text": "우유 24팩 찾습니다."}]
            self.assertEqual(demand_signal.extract(page)[0]["text"], page[0]["text"])
            self.assertEqual(demand_signal.extract(page), [])

    def test_new_inquiry_refreshes_before_full_report_and_rechecks_live_stock(self):
        with tempfile.TemporaryDirectory() as path, patch.object(harness, "R", Path(path)):
            root = Path(path)
            (root / "ops").mkdir()
            (root / "logs").mkdir()
            log = root / "logs/talk.jsonl"
            report = root / "harness_check.json"
            at = time.strftime("%F %H:%M", time.localtime(NOW))
            report.write_text(json.dumps({"at": at, "restock": [], "rank": 19}))
            name = "새청무 쌀 5kg"
            cache = {"at": NOW, "ledger": market({"G5": name}), "catalog": [{"sku": "G5", "name": name}],
                     "forecast": {}, "talk_stamp": 0}
            msg = {"ts": NOW + 1, "from": "customer", "text": "쌀 5kg 찾아요", "reply": "재고가 없습니다."}
            log.write_text(json.dumps(msg))
            with patch.object(harness, "registered_shop", return_value={}):
                harness.refresh_restock(cache, NOW + 5)
            self.assertEqual(cache["talk_stamp"], 0)
            with patch.object(harness, "registered_shop", return_value={"stock": {}}) as get_stock:
                harness.refresh_restock(cache, NOW + 5)
                harness.refresh_restock(cache, NOW + 6)
                self.assertEqual(get_stock.call_count, 1)
            updated = json.loads(report.read_text())
            self.assertEqual((updated["rank"], updated["restock_at"]), (19, NOW + 5))
            self.assertEqual([r["sku"] for r in updated["restock"] if r.get("missed")], ["G5"])
            log.write_text(json.dumps(dict(msg, ts=NOW+7)))
            with patch.object(harness, "registered_shop", return_value={"stock": {"G5": 1}}):
                harness.refresh_restock(cache, NOW + 8)
            self.assertFalse(any(r.get("missed") for r in json.loads(report.read_text())["restock"]))


if __name__ == "__main__":
    unittest.main()
