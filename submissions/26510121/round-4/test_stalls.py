import os
os.environ.setdefault("SHOP_LIVE_SIGNALS", "0")
import json
from pathlib import Path
import sqlite3
import time
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import dashboard_watch
from promotion_watch import choose_publication

NOW = 1_796_210_000


def clock(seconds_ago):
    return time.strftime("%H:%M:%S", time.localtime(NOW - seconds_ago))


class StallTests(unittest.TestCase):
    def run_stalls(self, *, pending_age=None, restock_age=None, root_age=None, refusals=0, talk_age=None, fault=False):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            runtime = root / ".runtime"
            (runtime / "negotiation").mkdir(parents=True)
            (root / "logs").mkdir()
            neg = sqlite3.connect(runtime / "negotiation" / "state.sqlite3")
            neg.execute("create table operation (id text, epoch text, kind text, scope text, request_ref text, "
                        "state text, expires_at int)")
            neg.execute("create table observation (epoch text, source text, ref text, observed_at int, "
                        "recorded_at int, body text)")
            if pending_age is not None:
                neg.execute("insert into operation values ('supply:q-1','4','supply','seochanit','q-1','pending',0)")
                neg.execute("insert into observation values ('4','supply_quote','supply:q-1',?,?,'{}')",
                            (NOW - pending_age, NOW - pending_age))
            if restock_age is not None:
                neg.execute("insert into observation values ('4','restock_outcome','r',?,?,?)",
                            (NOW - restock_age, NOW - restock_age, json.dumps({"action": "checked"})))
            neg.commit()
            neg.close()
            market = sqlite3.connect(":memory:")
            market.execute("create table forum (id int, ts real, round int, role text, author text, thread int, text text)")
            if root_age is not None:
                market.execute("insert into forum values (1, ?, 4, 'shop', 'seochanit', null, 'x')", (NOW - root_age,))
            lines = [f"{clock(60 * (i + 1))} [mind] reply | 목록은 운영 기준에 맞지 않아 게시하지 않습니다." for i in range(refusals)]
            (root / "logs" / "agent-kit.log").write_text("\n".join(lines) + "\n", encoding="utf-8")
            (runtime / "negotiation" / "a2a-errors.jsonl").write_text(
                json.dumps({"ts": NOW - 60, "error": "TypeError: x"}) + "\n" if fault else "", encoding="utf-8")
            talks = [{"ts": NOW - talk_age, "from": "x"}] if talk_age is not None else []
            (root / "logs" / "talk.jsonl").write_text("".join(json.dumps(t) + "\n" for t in talks), encoding="utf-8")
            with patch.object(dashboard_watch, "RUNTIME", runtime), patch.object(dashboard_watch, "ROOT", root), \
                    patch.object(dashboard_watch, "store", return_value=market):
                found = {s["kind"] for s in dashboard_watch.stalls(NOW)}
            market.close()
            return found

    def test_each_stopped_step_is_raised(self):
        self.assertEqual(self.run_stalls(pending_age=11 * 60, restock_age=51 * 60, root_age=19 * 60, refusals=2,
                                         talk_age=91 * 60, fault=True),
                         {"restock_payment", "restock", "notice", "refusal", "talks", "sale_fault"})

    def test_a_correct_skip_is_not_a_refusal(self):
        import dashboard_watch as d
        self.assertIsNone(d.REFUSAL.search("21:43:17 [mind] reply | 요청한 B등급 조건의 오퍼가 없어 게시하지 않고 결과를 보고한다."))
        self.assertTrue(d.REFUSAL.search("19:25:17 [mind] reply | 반환 문구는 새 글당 하나라는 운영 기준에 맞지 않습니다."))

    def test_a_working_pipeline_raises_nothing(self):
        self.assertEqual(self.run_stalls(pending_age=60, restock_age=20 * 60, root_age=5 * 60, refusals=1,
                                         talk_age=30 * 60), set())


class AlternationTests(unittest.TestCase):
    CATALOG = [{"sku": "G08f8a849", "name": "청산 햅쌀 5kg"}]
    OWN = {"name": "seochanit", "stock": {"G08f8a849": 1}}
    # a customer who quoted a rival price (replies go only to those or to customers who address us)
    BUYER = {"id": 12, "text": "다른 가게 쌀 5kg 15,000크레딧이래요. 구해요", "author": "손님", "role": "buyer", "round": 4,
             "ts": 990, "thread": None}

    def shop_post(self, ts, thread=None):
        return {"id": ts, "text": "x", "author": "seochanit", "role": "shop", "round": 4, "ts": ts, "thread": thread}

    def test_after_our_notice_a_waiting_request_gets_the_slot(self):
        posts = [self.shop_post(500)]                                 # our last post: a notice (500 s ago)
        kind, _ = choose_publication(self.CATALOG, [self.BUYER], posts, self.OWN, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "reply:12")

    def test_after_our_reply_the_due_notice_goes_first(self):
        posts = [self.shop_post(300), self.shop_post(500, thread=7)]  # notice, then a reply
        kind, _ = choose_publication(self.CATALOG, [self.BUYER], posts, self.OWN, 1000, None, None, ("G08f8a849",))
        self.assertEqual(kind, "announcement")


if __name__ == "__main__":
    unittest.main()
