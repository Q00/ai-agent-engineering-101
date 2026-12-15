import sqlite3
import unittest

from promo_forum_stage import dispatch


class PromoForumTest(unittest.TestCase):
    def test_preview_never_calls_sender(self):
        with sqlite3.connect(":memory:") as db:
            result = dispatch(db, "생수 문의 환영", 1000, now=1000, send=self.fail)
            self.assertEqual(result["state"], "preview")

    def test_dedup_and_cooldown(self):
        sent = []
        def send(text):
            sent.append(text)
            return len(sent)
        with sqlite3.connect(":memory:") as db:
            def run(text, t):
                return dispatch(db, text, t, now=t, send=send, active=True)["state"]
            self.assertEqual(run("생수  문의 환영", 1000), "posted")
            self.assertEqual(run("계란 문의 환영", 1359), "cooldown")
            self.assertEqual(run("생수 문의 환영", 1360), "duplicate")
            self.assertEqual(run("계란 문의 환영", 1360), "posted")
            self.assertEqual(len(sent), 2)

    def test_no_retry_after_ambiguous_response(self):
        with sqlite3.connect(":memory:") as db:
            result = dispatch(db, "문의 환영", 1000, now=1000, send=lambda _: None, active=True)
            self.assertEqual(result["state"], "unconfirmed")
            self.assertEqual(dispatch(db, "문의 환영", 2000, now=2000, send=self.fail, active=True)["state"], "duplicate")

    def test_review_blocks_stale_or_unverified_claim(self):
        with sqlite3.connect(":memory:") as db:
            with self.assertRaises(ValueError):
                dispatch(db, "1초 응답", 1000, now=1000)
            with self.assertRaises(ValueError):
                dispatch(db, "문의 환영", 1000, now=1361)
