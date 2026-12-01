from pathlib import Path
import tempfile
import unittest

from promo_clearance_handoff import atomic
from promo_regular_catalog import TITLE, WARRANTY, filter_replies, regular_drafts

YOGURT, HEADSET, NEW = "G700ccf38", "G831b99a0", "G01234567"


def row(sku, group, name, hours, qty=1):
    return dict(sku=sku, group=group, name=name, min_hours_left=hours, quantity=qty,
                available_quantity=qty, spec=[])


Y = row(YOGURT, "유제품", "그릭요거트 450g", 6, 2)
H = row(HEADSET, "가전", "무선 이어폰", None)
N = row(NEW, "채소", "새로 입고된 로메인 300g", 70)
NOW = 1796090610


def render(rows, stock, now=NOW):
    return regular_drafts(
        dict(rows=rows), stock, "헤더", "마무리", lambda _: True, lambda _, n, __: n, {}, now,
        notices=lambda _: ["손님님, 찾으시던 그릭요거트 450g 준비됐어요.",
                           "테스트-abcd님, 찾으시던 그릭요거트 450g 준비됐어요.",
                           "테스트님, 찾으시던 없는상품 준비됐어요."])[0]


class RegularCatalogTest(unittest.TestCase):
    def test_regular_full_list_and_refreshed_restock(self):
        text, manifest, shown = render([Y, H], {YOGURT: 2, HEADSET: 1})
        self.assertEqual(text.splitlines()[:2], ["헤더", TITLE])
        self.assertIn("유제품: 그릭요거트 450g 2개", text)
        self.assertEqual(text.count("보증"), 1)
        self.assertIn(WARRANTY, text)
        self.assertNotRegex(text, r"마감특가|6시간|abcd|없는상품")
        self.assertIn("손님님,", text)
        self.assertEqual(set(manifest), set(shown))
        with self.assertRaisesRegex(ValueError, "reconciled"):
            render([Y, H], {YOGURT: 2, HEADSET: 1, NEW: 1})
        new, manifest, shown = render([Y, H, N], {YOGURT: 2, HEADSET: 1, NEW: 1}, NOW + 900)
        self.assertIn(N["name"], new)
        self.assertEqual(manifest[NEW], 1)
        self.assertEqual(set(manifest), set(shown))
        self.assertNotEqual(render([Y, H], {YOGURT: 2, HEADSET: 1}, NOW + 900)[0], text)

    def test_compaction_keeps_each_product_and_rejects_money(self):
        rows = [row(f"G{i:08x}", "채소", f"신규품목{i}" + "한국산친환경로메인" * 6, 55) for i in range(25)]
        rows[0]["name"] += " 10,000원"
        stock = {r["sku"]: 1 for r in rows}
        text, manifest, shown = render(rows, stock)
        self.assertLessEqual(len(text), 900)
        self.assertNotIn("10,000원", text)
        self.assertEqual(set(manifest), set(shown))
        self.assertTrue(all(label in text for label in shown.values()))

    def test_withhold_clearance_b_only_and_fail_closed_on_stale(self):
        items = [dict(kind="B", sku=YOGURT, text="요거트 재고"),
                 dict(kind="B", sku=NEW, text="로메인 재고"),
                 dict(kind="B", sku=NEW, text="마감특가 재고"),
                 dict(kind="A", sku=YOGURT, text="문의 감사합니다")]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "catalog.json"
            atomic(path, dict(generated_at=NOW, rows=[Y, N]))
            self.assertEqual(filter_replies(items, path, NOW), [items[1], items[3]])
            self.assertEqual(filter_replies(items, path, NOW + 900), [items[3]])


if __name__ == "__main__":
    unittest.main()
