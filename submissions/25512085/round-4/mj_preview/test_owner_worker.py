from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from owner_worker import collect, open_store, publish, snapshot, upstream


PKG = Path(__file__).resolve().parents[2]/"MJ-market-agent-v2"/"MJ-market-observer.py"
NOW = 1795571243
PRIVATE_TEXT = "never-publish-this-customer-or-url"


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"owner.sqlite3"
        self.db = open_store(self.path)
        self.addCleanup(self.db.close)
        self.mod = upstream(PKG)
        self.requests = []
        self.row = {"seq": 1, "ts": NOW-10, "round": 4, "kind": "settle",
                    "data": {"buyer": PRIVATE_TEXT, "sku": "rice"}, "prev": "0"*64}
        self.row["hash"] = hashlib.sha256(self.mod.compact(self.row).encode()).hexdigest()

    def api(self, route):
        self.requests.append(route)
        if route == "/api/restock":
            return {"round": 4, "open": False, "now": NOW, "opens_at": NOW+20, "closes_at": NOW+200}
        if route == "/api/shops":
            return {"round": 4, "shops": [{"name": "온종일마트", "url": PRIVATE_TEXT, "stock": {"rice": 2}}]}
        if route == "/api/ledger?after=0":
            return [self.row]
        raise AssertionError(route)

    def test_collect_deduplicate_minimize_and_publish(self):
        for _ in range(2):
            _, errors = collect(self.db, self.mod, self.api, now=lambda: NOW)
            self.assertEqual(errors, [])
        state = snapshot(self.path, now=NOW)
        self.assertEqual(state["shops"]["own_public_stock"], {"skus": 1, "units": 2})
        self.assertEqual(state["ledger"]["market_settles_1h"], 1)
        self.assertFalse(state["restock"]["open"])
        self.assertEqual(self.db.execute("select count(*) from ledger").fetchone()[0], 1)
        self.assertNotIn(PRIVATE_TEXT, "\n".join(self.db.iterdump()))
        target = self.path.parent/"snapshot.json"
        publish(target, state)
        self.assertEqual(json.loads(target.read_bytes()), state)
        publish(target, snapshot(self.path, now=NOW+301))
        old = json.loads(target.read_bytes())
        for name, hidden in [("shops", "own_public_stock"), ("restock", "open"), ("ledger", "market_settles_1h")]:
            self.assertEqual(old[name]["state"], "stale")
            self.assertNotIn(hidden, old[name])

    def test_rate_limit_persisted_no_previous_success_after_failed_attempt(self):
        collect(self.db, self.mod, self.api, now=lambda: NOW)
        def limit(route):
            raise self.mod.RateLimit(75)
        delay, errors = collect(self.db, self.mod, limit, now=lambda: NOW+1)
        self.assertEqual((delay, len(errors)), (75, 3))
        self.assertEqual(collect(self.db, self.mod, self.fail, now=lambda: NOW+3)[0], 73)
        result = snapshot(self.path, now=NOW+3)
        self.assertTrue(all(result[k]["state"] == "failed" for k in ("restock", "shops", "ledger")))

    def test_wrong_chain_never_counts_new_data(self):
        self.row["hash"] = "0"*64
        delay, errors = collect(self.db, self.mod, self.api, now=lambda: NOW)
        self.assertEqual(errors, ["ledger"])
        self.assertEqual(snapshot(self.path, now=NOW)["ledger"]["state"], "failed")
        self.assertEqual(self.db.execute("select count(*) from ledger").fetchone()[0], 0)

    def test_other_database_not_adopted(self):
        other = self.path.parent/"subdir"
        other.mkdir()
        path = other/"owner.sqlite3"
        with closing(sqlite3.connect(path)) as db:
            db.execute("create table user_data (id)")
        old = path.read_bytes()
        with self.assertRaises(ValueError):
            open_store(path)
        self.assertEqual(path.read_bytes(), old)


if __name__ == "__main__":
    unittest.main()
