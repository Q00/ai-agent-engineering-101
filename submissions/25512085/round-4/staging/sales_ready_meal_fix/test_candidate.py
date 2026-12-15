import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_candidate as b


class ReadyMeal(unittest.TestCase):
    @staticmethod
    def ask(raw, text):
        stock = [
            {"sku": "G0033fd0a", "name": "만두 한 팩", "grade": "A"},
            {"sku": "G180066f2", "name": "만두 12개", "grade": "A"},
            {"sku": "Gca37a3a4", "name": "우동 한 팩", "grade": "A"},
        ]
        with tempfile.TemporaryDirectory() as d:
            old = Path.cwd()
            try:
                os.chdir(d)
                p = Path("app/market-control/sales_static_tables.json")
                p.parent.mkdir(parents=True)
                p.write_bytes((b.ROUND / p).read_bytes())
                ns = {"__file__": str(b.SOURCE)}
                exec(compile(raw, "logic.py", "exec"), ns)
                with patch.dict(ns, {
                    "_sellable_units": lambda rows, *_: rows, "_hours_left": lambda *_: 48,
                    "_condition_failure": lambda *_: (False, ""),
                    "_nut_stock": lambda *_: None, "_nut_info": lambda *_: [],
                    "_quote_inventory": lambda skus, rows, *_: [u["name"] for u in rows if u["sku"] in skus],
                    "_sell_impl": lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("unexpected checkout")),
                }):
                    return ns["_ready_meal_reply"](text, stock, {}, "fixture", "task", None,
                                                  {}, {}, 1800000000, {}, True)
            finally:
                os.chdir(old)

    def test_old_no_pack_raises(self):
        with self.assertRaisesRegex(UnboundLocalError, "dish"):
            self.ask(b.SOURCE.read_bytes(), "즉석식품 중 만두 있나요?")

    def test_dish_and_pack_independent(self):
        candidate = b.fixed(b.SOURCE.read_bytes())
        for query, includes, excludes in [
            ("즉석식품 있나요?", ["만두 한 팩", "우동 한 팩"], []),
            ("즉석식품 중 만두 있나요?", ["만두 한 팩", "만두 12개"], ["우동 한 팩"]),
            ("즉석식품 소포장 만두 있나요?", ["만두 한 팩"], ["만두 12개", "우동 한 팩"]),
            ("즉석식품 중 피자 있나요?", ["피자"], ["만두 한 팩", "우동 한 팩"]),
        ]:
            with self.subTest(query=query):
                result = self.ask(candidate, query)
                self.assertFalse((result.get("data") or {}).get("checkout_jwt"))
                for word in includes:
                    self.assertIn(word, result["reply"])
                for word in excludes:
                    self.assertNotIn(word, result["reply"])


if __name__ == "__main__":
    unittest.main()
