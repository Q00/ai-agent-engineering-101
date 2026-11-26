from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from promotion_watch import campaign_waiting, due_at, operator_text
from shop.store import Store


class PromotionWatchTests(unittest.TestCase):
    def test_due_honors_both_public_posts_and_recent_local_nudges(self):
        posts = [{"author": "seochanit", "role": "shop", "round": 4, "ts": 900},
                 {"author": "other", "role": "shop", "round": 4, "ts": 990},
                 {"author": "seochanit", "role": "buyer", "round": 4, "ts": 995}]
        self.assertEqual(due_at(posts, 1000, 800), 1203)
        self.assertEqual(due_at(posts, 1000, 980), 1283)
        self.assertIsNone(due_at([{"ts": 990}] * 100, 1000, 980))

    def test_regular_stock_qualifies_and_discount_copy_keeps_the_requested_format(self):
        message = operator_text(12)
        self.assertIn("유통기한이 넉넉한 재고도", message)
        self.assertIn("[마감임박]", message)
        self.assertIn("고유 구매자와 정산", message)

    def test_next_slot_retries_the_original_discount_until_publicly_confirmed(self):
        sku = "G3314c8d9"
        with TemporaryDirectory() as temp:
            state = Path(temp) / "state.sqlite"
            store = Store(state)
            store.initialize()
            ref = f"conversion:{sku}:100"
            store.observe("4", f"campaign_price:{sku}", ref, 100, 100,
                          {"event_ref": ref, "price": 5415, "valid_until": 1300, "unit_ids": ["u1", "u2"]})
            ordinary = {"author": "seochanit", "role": "shop", "round": 4, "text": f"{sku} 판매 안내"}
            self.assertEqual(campaign_waiting([ordinary], sku, 110, state), (sku, "conversion"))
            self.assertIn(f"sku={sku}", operator_text(12, (sku, "conversion")))
            posted = dict(ordinary, text=f"[마감임박] {sku} 5,415 credits · 할인 종료 01-01 09:21 KST")
            self.assertIsNone(campaign_waiting([ordinary, posted], sku, 111, state))
            self.assertIsNone(campaign_waiting([], sku, 1300, state))
            store.observe("4", "campaign_price:other", "competitive:other:B:100", 100, 100,
                          {"event_ref": "competitive:other:B:100", "price": 3150, "valid_until": 500,
                           "unit_ids": ["u3", "u4"]})
            self.assertEqual(campaign_waiting([ordinary], None, 110, state), ("other", "competitive"))
