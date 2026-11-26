from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import tempfile
import unittest

from nonfood_observer import collect, forum_events, Matcher, outlook, product_index


class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.goods = product_index([dict(sku="G12345678", kind="goods", name="북유럽 휴대용 무드 조명"),
                                    dict(sku="G11111111", kind="food", name="햅쌀")])
        self.match = Matcher(self.goods)

    def test_exact_nonfood_only(self):
        self.assertEqual(self.match.match("북유럽 휴대용 무드 조명 찾습니다"), {"G12345678"})
        self.assertEqual(self.match.match("G12345678 재고 및 가격"), {"G12345678"})
        for text in ("조명 구해요", "G11111111 재고", "G12345678 구매했어요", "G12345678 필요 없어요"):
            self.assertFalse(self.match.match(text))

    def test_one_count_per_source_post_sku_and_registered_household(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "market.sqlite3"
            db = sqlite3.connect(path)
            with db:
                db.execute("CREATE TABLE forum(id INTEGER,utc INTEGER,author TEXT,text TEXT,round INTEGER,role TEXT)")
                db.executemany("INSERT INTO forum VALUES(?,?,?,?,4,?)", [
                    (1,999,"가구", "G12345678 가격 문의 G12345678 재고","buyer"),
                    (2,1000,"가구", "G12345678 재고","buyer"),
                    (3,1000,"가구", "G12345678 재고","shop"),
                    (4,1000,"다른 가구", "G12345678 재고","buyer")])
            db.close()
            people = {"가구": {}}
            rows = forum_events(path, 4, 1000, people, self.match, 1000)
            out = collect(rows, people, self.goods, 1000, False)
            self.assertEqual(out[0]["count"], 2)
            self.assertNotIn("가격 문의", str(out))

    def test_return_is_conditional_and_not_past(self):
        iso = lambda x: datetime.fromtimestamp(x, timezone.utc).isoformat()
        p = dict(return_outlook=dict(state="rest_scenarios", rest_end_scenarios={
            "completed":dict(earliest=iso(1000),latest=iso(2000)),
            "deferred":dict(earliest=iso(250),latest=iso(600))}))
        self.assertEqual(outlook(p,1200,True), dict(state="estimated",earliest=1200,latest=2000))
        self.assertEqual(outlook(p,2001,True)["state"], "unknown")
        self.assertEqual(outlook(p,1200,False)["state"], "unknown")
