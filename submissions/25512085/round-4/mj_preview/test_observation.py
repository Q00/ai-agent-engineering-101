"""Offline integration checks. Never start a listener or touch a real shop."""

import asyncio
from contextlib import closing
import hashlib
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import httpx

from observation import API, OFFER, PAGE, SHOP, mount_preview, observation, render

SHARED = Path(__file__).resolve().parents[4] / "scripts" / "round4"
sys.path.insert(0, str(SHARED))
import miniapp


NOW = 1700000000.5
SENSITIVE = "unpublished-order-or-message"


class PreviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="mj-view-")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.app = self.root / "app"
        self.app.mkdir()
        (self.app / "live_market.json").write_text('{"rank":9}', encoding="utf-8")
        self.db = self.root / "observer.sqlite3"
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""
                CREATE TABLE samples(id INTEGER PRIMARY KEY, utc REAL, endpoint TEXT, payload TEXT, error TEXT);
                CREATE TABLE ledger(seq INTEGER PRIMARY KEY, utc REAL, round INTEGER, kind TEXT, sealed INTEGER);
            """)
            db.executemany("INSERT INTO ledger VALUES(?,?,?,?,?)", [
                (1, NOW-3600, 4, "settle", 0), (2, NOW-10, 4, "settle", 1),
                (3, NOW-2, 3, "settle", 0), (4, NOW-1, 4, "supply", 0),
                (5, NOW, 4, "settle", 0), (6, NOW, 4, "settle", 0)])
        self.shops([{"name": SHOP, "stock": {"a": 2, "b": 0}, "url": SENSITIVE},
                    {"name": SENSITIVE, "stock": None}])
        self.sample("ledger", {"current": True, "through_seq": 5})

    def sample(self, endpoint, payload, *, stamp=NOW, error=None):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT INTO samples(utc,endpoint,payload,error) VALUES(?,?,?,?)",
                       (stamp, endpoint, json.dumps(payload), error))

    def shops(self, rows, **kw):
        self.sample("shops", {"shops": rows, "round": 4}, **kw)

    def view(self, now=NOW):
        return observation(self.db, now=now)

    def test_snapshot_counts_and_no_raw_identifiers(self):
        before = hashlib.sha256(self.db.read_bytes()).digest()
        data = self.view()
        self.assertEqual(data["shops"]["own_public_stock"], {"skus": 1, "units": 2})
        self.assertEqual((data["shops"]["listed"], data["shops"]["reporting"]), (2, 1))
        self.assertEqual((data["ledger"]["market_settles_1h"], data["ledger"]["sealed_1h"]), (2, 1))
        self.assertNotIn(SENSITIVE, json.dumps(data) + render(data))
        self.assertEqual(before, hashlib.sha256(self.db.read_bytes()).digest())

    def test_unknown_is_not_zero(self):
        for rows, expected in [([], None), ([{"name": SHOP, "stock": None}], None),
                              ([{"name": SHOP, "stock": {}}], {"skus": 0, "units": 0})]:
            with self.subTest(rows=rows):
                self.shops(rows)
                self.assertEqual(self.view()["shops"]["own_public_stock"], expected)

    def test_age_boundary_and_new_failed_attempt(self):
        self.assertEqual(self.view(NOW+300)["shops"]["state"], "fresh")
        data = self.view(NOW+300.001)
        self.assertNotIn("own_public_stock", data["shops"])
        self.assertNotIn("market_settles_1h", data["ledger"])
        self.assertIn("5분 초과", render(data))
        self.sample("shops", None, error=SENSITIVE)
        data = self.view()
        self.assertEqual(data["shops"]["state"], "failed")
        self.assertNotIn(SENSITIVE, json.dumps(data))
        self.assertNotIn("own_public_stock", data["shops"])

    def test_bad_round_duplicate_name_negative_or_future(self):
        self.sample("shops", {"shops": [], "round": 3})
        self.assertEqual(self.view()["shops"]["state"], "unconfirmed_round")
        self.sample("shops", {"shops": [], "round": 4}, stamp=NOW+2)
        self.assertEqual(self.view()["shops"]["state"], "invalid_time")
        cases = [[{"name": SHOP}] * 2] + [[{"name": SHOP, "stock": {"a": n}}] for n in (-1, True)]
        for rows in cases:
            self.shops(rows)
            self.assertEqual(self.view()["shops"]["state"], "invalid")

    def test_partial_or_unmatched_watermark_not_a_zero_hour(self):
        for meta, state in [({"current": False, "through_seq": 3}, "catching_up"),
                            ({"current": "yes", "through_seq": 4}, "invalid"),
                            ({"current": True, "through_seq": 99}, "invalid")]:
            self.sample("ledger", meta)
            section = self.view()["ledger"]
            self.assertEqual(section["state"], state)
            self.assertNotIn("market_settles_1h", section)

    def test_missing_database_not_created(self):
        missing = self.root / "never-created"
        self.assertEqual(observation(missing)["database"], "unavailable")
        self.assertFalse(missing.exists())

    def test_real_gate_serves_aggregates_without_changing_existing_radar(self):
        key = secrets.token_urlsafe(12)
        gate = miniapp.app(self.root, types.SimpleNamespace(app_tools={}), types.SimpleNamespace(tools={}),
                           None, key=key)
        with self.assertRaises(ValueError):
            mount_preview(gate.inner, self.db, shop_root=self.root)
        with self.assertRaises(ValueError):
            mount_preview(gate, self.app / "raw.db", shop_root=self.root)
        mount_preview(gate, self.db, shop_root=self.root)
        with self.assertRaises(ValueError):
            mount_preview(gate, self.db, shop_root=self.root)

        async def check():
            # ASGI transport does not make a socket connection.
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate), base_url="http://fixture") as client:
                for path in (PAGE, API, OFFER):
                    self.assertEqual((await client.get(path)).status_code, 401)
                client.cookies.set(miniapp.COOKIE, key)
                self.assertEqual((await client.get("/live_market.json")).json(), {"rank": 9})
                self.assertEqual((await client.get("/observer.sqlite3")).status_code, 404)
                self.assertEqual((await client.post(API)).status_code, 405)
                body = await client.get(API)
                self.assertEqual(body.status_code, 200)
                self.assertEqual(body.headers["cache-control"], "no-store")
                self.assertEqual(body.json(), self.view())
                self.assertIn("1종 · 2개", (await client.get(PAGE)).text)
                # A client cannot choose a historic read or a different DB.
                with patch("observation.time.time", return_value=NOW+301):
                    stale = await client.get(API, params={"as_of": NOW, "db": "other"})
                self.assertEqual(stale.json()["shops"]["state"], "stale")

        with patch("observation.time.time", return_value=NOW):
            asyncio.run(check())

    def test_page_tool_returns_aggregate_via_real_kit_without_model(self):
        # Act as the owner page over in-process ASGI; the separate JS test exercises its handler.
        key = secrets.token_urlsafe(12)
        mind = types.SimpleNamespace(app_tools={})
        gate = miniapp.app(self.root, mind, types.SimpleNamespace(tools={}), None, key=key)
        mount_preview(gate, self.db, shop_root=self.root)
        name = "app_mj_observation"
        self.assertNotIn(name, mind.app_tools)

        async def cycle():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate), base_url="http://fixture",
                                         cookies={miniapp.COOKIE: key}) as page:
                descriptor = {"tools": [{"name": "mj_observation", "description": "Public aggregates"}]}
                self.assertEqual((await page.post("/api/offer", json=descriptor)).status_code, 403)
                headers = {"x-page-token": gate.state.page_token}
                registered = await page.post("/api/offer", json=descriptor, headers=headers)
                self.assertIn(name, registered.json()["offered"])
                task = asyncio.create_task(asyncio.to_thread(mind.app_tools[name][1], {}))
                for _ in range(100):
                    pending = (await page.get("/api/state")).json()["calls"]
                    if pending:
                        break
                    await asyncio.sleep(0.005)
                self.assertEqual([c["name"] for c in pending], [name])
                result = (await page.get(API)).json()
                response = await page.post("/api/answer", headers=headers, json={"id": pending[0]["id"], "result": result})
                self.assertTrue(response.json()["ok"])
                self.assertEqual(await asyncio.wait_for(task, 2), self.view())

        with patch("observation.time.time", return_value=NOW), patch.object(miniapp, "CALL_WAIT", 2):
            asyncio.run(cycle())


if __name__ == "__main__":
    unittest.main()
