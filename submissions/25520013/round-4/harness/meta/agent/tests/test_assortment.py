import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from harness import assortment


class AssortmentTests(unittest.TestCase):
    def test_held_rice_does_not_become_purchase_demand_and_real_stockout_uses_benchmark(self):
        now = 100000
        rice, alias, herb, detergent = "G08f8a849", "G11111111", "G22222222", "G33333333"
        with TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "data"
            data.mkdir()
            catalog = [
                {"sku": rice, "name": "새청무 쌀 5kg", "kind": "food"},
                {"sku": alias, "name": "국산 쌀 5kg", "kind": "food"},
                {"sku": herb, "name": "반찬천국 취나물", "kind": "food"},
                {"sku": detergent, "name": "얼룩 제거 세탁세제", "kind": "goods"},
            ]
            (data / "catalog.json").write_text(json.dumps(catalog))
            (data / "trend.json").write_text(json.dumps({"prices": {
                code: {"B": {"p25": 2000}} for code in (rice, alias, herb)
            }}))
            (data / "stock.json").write_text(json.dumps({"units": [
                {"sku": rice, "grade": "B", "unit": str(number)} for number in range(4)
            ]}))
            events = [
                {"ts": now - 30, "from": "rice", "text": "쌀 5kg 재고가 있나요",
                 "q": {rice: 4, alias: 0}, "skus_offered": []},
                {"ts": now - 20, "from": "herb", "text": "오늘 취나물 있나요",
                 "q": {herb: 0}, "skus_offered": []},
                {"ts": now - 10, "from": "detergent", "text": "세탁세제 있어요?",
                 "q": {detergent: 0}, "skus_offered": []},
            ]
            (data / "demand.jsonl").write_text("\n".join(map(json.dumps, events)) + "\n")
            self.assertEqual(assortment.demand_class(events[0], rice), "held")
            rows = {row["label"]: row for row in assortment.candidates(root, now)}
            self.assertEqual(set(rows), {"취나물", "세제"})
            self.assertEqual(rows["취나물"]["sku"], herb)
            self.assertIsNone(rows["세제"]["sku"])
            (data / "book.jsonl").write_text(json.dumps({
                "ts": now - 600, "sold": [{"sku": rice, "unit": "sold", "grade": "B"}],
            }) + "\n")
            self.assertIn("B 4개 · 최근 24h 판매 1개 · 약 96시간분",
                          assortment.native_prices_coverage(root, now)[0])

    def test_outcome_flags_spend_and_stock_cover_without_a_price_assumption(self):
        now = 100000
        with TemporaryDirectory() as temp:
            root = Path(temp)
            data = root / "agent/data"
            data.mkdir(parents=True)
            meta = root / "meta"
            meta.mkdir()
            states = [
                {"ts": now - 43200, "units": 18, "balance": 900000, "sold": []},
                {"ts": now - 21600, "units": 19, "balance": 950000, "sold": [{}] * 4},
                {"ts": now - 500, "units": 35, "balance": 650000, "sold": [{}]},
            ]
            (data / "book.jsonl").write_text("\n".join(map(json.dumps, states)) + "\n")
            ledger = {"market_checked_at": now, "market_since": now - 28800,
                      "settles": [[now-500, 20000]], "supplies": [[now-400, 300000]]}
            (meta / "wd.json").write_text(json.dumps(ledger))
            result = assortment.trading_outcome(root, now)
            self.assertTrue(result["spend_and_cover_alarm"])
            self.assertEqual(result["sales"], 1)
            self.assertEqual(result["cash_change"], -300000)
            self.assertEqual(result["buy_spend"], 300000)
            self.assertEqual(result["stock_cover_hours_previous"], 28.5)
            self.assertEqual(result["stock_cover_hours"], 210)
            ledger["settles"][0][1] = None
            (meta / "wd.json").write_text(json.dumps(ledger))
            self.assertFalse(assortment.trading_outcome(root, now)["spend_and_cover_alarm"])

    def test_unsold_trial_requires_new_inquiry_and_no_current_stock(self):
        from pathlib import Path
        now = 100000
        sku, unrelated = "G15151515", "G16161616"
        with TemporaryDirectory() as directory:
            shop = Path(directory)
            data = shop / "data"
            (data / "standing_buy").mkdir(parents=True)
            stock = data / "stock.json"
            trials = data / "standing_buy/trial_buys.jsonl"
            trials.write_text(json.dumps({"ts": now-200, "sku": sku, "unit": "trial-1", "grade": "B",
                                          "floor": 10600}) + "\n")
            eligible = [{"label": "세제", "sku": None, "trial_choices": {sku: now-300},
                         "candidates": [{"sku": sku, "name_score": 2, "comparison_missing": True}]},
                        {"label": "분류가 확실하지 않은 품목", "sku": None,
                         "trial_choices": {unrelated: now-100}}]
            self.assertEqual(assortment.eligible_trials(shop, now, eligible), set())
            book = data / "book.jsonl"
            book.write_text(json.dumps({"ts": now-100, "sold": [{"unit": "trial-1"}]}) + "\n")
            self.assertEqual(assortment.eligible_trials(shop, now, eligible), {sku})
            self.assertEqual(assortment.trial_summary(shop, now), (1, 1))
            book.write_text("")
            eligible[0]["trial_choices"][sku] = now-100
            self.assertEqual(assortment.eligible_trials(shop, now, eligible), {sku})
            stock.write_text(json.dumps({"units": [{"unit": "trial-1", "sku": sku}]}))
            self.assertEqual(assortment.eligible_trials(shop, now, eligible), set())
