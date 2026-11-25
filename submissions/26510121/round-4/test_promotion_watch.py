import unittest

from promotion_watch import due_at, operator_text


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
