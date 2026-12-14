"""Public posts use market time. ReAct records and cooldowns use the shop's clock."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import harness_check as desk
import llm_shim as shim
import scenario_check as checks


class PostingHistoryTest(unittest.TestCase):
    now = 50_000

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root / "logs").mkdir()
        self.log = root / "logs/react.jsonl"
        self.enterContext(patch.object(desk, "R", root))
        self.enterContext(patch.object(shim, "ROOT", root))
        self.enterContext(patch("demand_signal.read_cache", return_value={}))

    def record(self, action, age, result, thread=None):
        step = dict(action=action, ts=self.now-age, observation=json.dumps({"result": result}),
                    args={"thread": thread})
        with self.log.open("a") as f:
            print(json.dumps(step), file=f)

    def preview(self, *extra):
        original = dict(id=17, role="buyer", text="계란 찾고 있어요.", ts=self.now-1500)
        item = dict(name="계란 20구", grade="B", price=3000, units=["a"], expires_at=self.now+20000)
        with patch.object(desk, "get", side_effect=[[original], list(extra)]):
            return desk.forum_leads(self.now-220, [item], host_now=self.now)

    def test_paid_amount_or_sku_containing_429_is_not_a_throttle(self):
        self.record("card_writer", 100, {"forum": "posted", "text": "14,429원"})
        self.assertEqual(shim.forum_slot(self.now), (self.now+205, self.now-100))
        self.record("card_writer", 20, {"forum": "skipped: no verified stock", "price": 4290})
        self.assertEqual(shim.forum_slot(self.now), (self.now+205, self.now-100))

    def test_same_reply_on_both_clocks_counts_once_and_ad_resets_the_streak(self):
        self.record("forum_reply", 500, {"data": {"post": 77}}, thread="20")
        copy = dict(id=77, role="shop", author=desk.SHOP_NAME, thread=20, ts=self.now-715)
        self.assertEqual(len(self.preview(copy)), 1)
        self.record("forum_reply", 850, {"data": {"post": 75}}, thread=21)
        self.assertFalse(self.preview(copy))
        self.record("card_writer", 305, {"forum": "posted"})
        self.assertEqual(len(self.preview(copy)), 1)

    def test_reply_in_older_snapshot_and_nested_replies_are_not_lost(self):
        row = dict(id="17", role="buyer", text="계란 찾고 있어요.", ts=self.now-1500)
        self.assertEqual(self.preview(dict(row, reply_count=3))[0]["replies"], 3)
        self.assertFalse(self.preview(dict(row, replies=[{"author": desk.SHOP_NAME}])))
        self.assertFalse(self.preview(dict(id=99, thread="17", ts=self.now-700, author=desk.SHOP_NAME)))

    def test_traffic_guidance_does_not_recommend_an_early_post_or_a_blind_retry(self):
        traffic = dict(sample=300, shops=8, observed_at=self.now, ours=0, top_median=18)
        for leads in ([], [{"thread": 17}]):
            with self.subTest(leads=leads), patch.object(checks, "_load", return_value={}):
                check = checks.i11_traffic({"now": self.now, "report": dict(traffic=traffic, forum_leads=leads)})
                self.assertIn("305초", str(check))
                self.assertIn("재확인", str(check))
                self.assertNotIn("같은 답글 1번", str(check))

    def test_ad_gap_requires_two_real_ads_and_a_current_median_eligible_offer(self):
        root = self.log.parents[1]
        ads = [dict(id=i, role="shop", author=desk.SHOP_NAME, ts=self.now-i*500, text="쌀 5kg") for i in (1, 2)]
        egg = dict(sku="egg", name="계란 20구", units=["unit"], price=7745, grade="B",
                   expires_at=self.now+20000, stock=1)
        ledger = [dict(kind="settle", ts=self.now-i, data=dict(sku="egg", grade="B", amount=7745))
                  for i in range(105)]
        with patch.object(checks, "R", root):
            def gap(**changes):
                return desk.forum_ad_gaps(self.now, ledger, ads, [dict(egg, **changes)])
            self.assertIn("계란", gap())
            self.assertIsNone(gap(grade="C"))
            self.assertIsNone(gap(price=7746))
            self.assertIsNone(gap(expires_at=self.now+10800))
            (root / "holds.json").write_text(json.dumps({"unit": {"expires_at": self.now+5}}))
            self.assertIsNone(gap())
            (root / "holds.json").write_text("{}")
            ads[0]["thread"] = 1
            self.assertIsNone(gap())
            ads[0]["thread"] = None
            for row in ledger:
                row["ts"] -= 43201
            self.assertIsNone(gap())
