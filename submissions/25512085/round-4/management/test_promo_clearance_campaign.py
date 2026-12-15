from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import promo_clearance_campaign as campaign
from promo_clearance_handoff import KST, TITLE, atomic, load

SKU = "G0011e806"
NOW = int(datetime(2026, 12, 1, 6, tzinfo=KST).timestamp())


def post(i, text, **fields):
    return dict({"id": i, "text": text, "ts": NOW - i, "thread": None,
                 "author": "테스트-abcd", "role": "buyer"}, **fields)


class CampaignTests(unittest.TestCase):
    def test_schedule(self):
        self.assertEqual(campaign.slot_at(NOW - 1), (NOW - 1800, NOW))
        self.assertEqual(campaign.slot_at(NOW), (NOW, NOW + 900))
        self.assertEqual(campaign.slot_at(NOW + 10800 - 1), (NOW + 9900, NOW + 10800))

    def test_reply_intent_dedup_and_copy(self):
        posts = [post(1, "190ml 우유 못 샀어요"), post(1, "우유 찾습니다"), post(2, "90ml 우유 구해요"),
                 post(3, "우유 찾습니다"), post(4, "저지방 우유 있나요"),
                 post(5, "우유 있나요", ts=NOW - 21601), post(6, "우유 소비기한 72시간 이상 찾습니다"),
                 post(7, "우유 구해요", role="shop")]
        rows = campaign.make_replies(posts, [(3.1, SKU, 1)], {SKU: 1}, NOW, {3})
        self.assertEqual([r["thread_id"] for r in rows], [1])
        self.assertTrue(rows[0]["text"].startswith("테스트님,"))
        self.assertIn("남은 기한 약 4시간", rows[0]["text"])
        self.assertNotRegex(rows[0]["text"], r"abcd|보증|\d+원")
        self.assertTrue(rows[0]["text"].endswith(campaign.CLOSE))

    def test_handoff_guard_alternation_quota_and_stop(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            project = root / "project"
            market = project / "app/market-control"
            market.mkdir(parents=True)
            slot = root / "private"
            slot.mkdir()
            (slot / "auto-enabled").touch()
            config = campaign.config_path(project)
            config.parent.mkdir(parents=True)
            atomic(config, dict(start=NOW, end=NOW + 10800, first_slot=NOW, stamp=NOW,
                                baseline=[dict(sku=SKU, grade="C", hours=8, qty=1)]))
            atomic(market / "shop_catalog.json", dict(generated_at=NOW, rows=[
                dict(sku=SKU, grade="C", quantity=1, available_quantity=1, min_hours_left=8)]))
            db = sqlite3.connect(slot / "attempts.sqlite3")
            self.addCleanup(db.close)
            db.executescript(
                "CREATE TABLE promo_forum (attempted,post_id);"
                "CREATE TABLE promo_forum_replies (thread_id,attempted,post_id);")
            db.execute("INSERT INTO promo_forum VALUES (?,?)", (NOW - 361, 101))
            db.executemany("INSERT INTO promo_forum_replies VALUES (?,?,?)",
                           [(i, NOW - 400, 112 + i) for i in range(10, 15)])
            db.commit()
            fake_gap = types.SimpleNamespace(can_handoff=lambda *_: True)
            state = config.with_name(campaign.STATE)
            with patch.dict(sys.modules, {"promo_gap": fake_gap}), patch.object(campaign, "confirmed",
                                                                               return_value={"id": 202}):
                replies = campaign.tick(project, slot, config, [post(i, "우유 찾습니다") for i in range(1, 5)],
                                        {SKU: 1}, NOW)
                self.assertEqual(len(replies), 1)
                self.assertEqual(load(state)["candidates"], 4)
                self.assertIn(TITLE, load(slot / "approved.json")["text"])
                db.execute("INSERT INTO promo_forum VALUES (?,?)", (NOW, 202))
                db.commit()
                campaign.tick(project, slot, config, [], {SKU: 1}, NOW + 1)
                self.assertEqual(campaign.summary_interval(project, slot, NOW + 360), 360)
                atomic(market / "shop_catalog.json", dict(generated_at=NOW + 900, rows=[
                    dict(sku=SKU, grade="C", quantity=1, available_quantity=1, min_hours_left=7)]))
                campaign.tick(project, slot, config, [], {SKU: 1}, NOW + 900)
                self.assertEqual(load(state)["slot"], NOW)
                db.execute("INSERT INTO promo_forum VALUES (?,?)", (NOW + 400, 303))
                db.commit()
                campaign.tick(project, slot, config, [], {SKU: 1}, NOW + 901)
                self.assertEqual(load(state)["slot"], NOW + 900)
                campaign.tick(project, slot, config, [], {SKU: 2}, NOW + 902)
                self.assertFalse(load(state).get("stopped", False))
                campaign.tick(project, slot, config, [], {}, NOW + 903)
                self.assertTrue(load(state)["stopped"])
                self.assertIsNone(load(state)["next_slot"])
            db.close()


if __name__ == "__main__":
    unittest.main()
