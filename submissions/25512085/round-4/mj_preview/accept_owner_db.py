"""Read the actual two-window DB, publish a preview, then exercise the real Gate and UI."""

import asyncio
from contextlib import closing
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace

import httpx

from owner_worker import publish, snapshot


ROOT = Path(__file__).resolve().parents[1]
DB = ROOT/".kit/mj_window_runs/20261125T104726KST/observer.sqlite3"
sys.path.insert(0, str(ROOT.parents[2]/"scripts/round4"))
import miniapp


async def check(tmp):
    dest = tmp/"app/mj-observation"
    dest.mkdir(parents=True)
    for name in ("index.html", "view.js"):
        shutil.copyfile(ROOT/"app/mj-observation"/name, dest/name)
    page, js, api = ("/mj-observation/"+n for n in ("index.html", "view.js", "snapshot.json"))
    key = secrets.token_urlsafe(20)
    gate = miniapp.app(tmp, SimpleNamespace(app_tools={}), SimpleNamespace(tools={}), None, key=key)
    with closing(sqlite3.connect(DB.as_uri()+"?mode=ro", uri=True)) as db:
        stamp, = db.execute("SELECT max(utc) FROM samples").fetchone()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=gate), base_url="http://local-test") as c:
        for url in (page, js, api):
            assert (await c.get(url)).status_code == 401
        c.cookies.set(miniapp.COOKIE, key)
        for clock, expected in [(int(stamp+2), "fresh"), (int(time.time()), "stale")]:
            assert expected != "stale" or clock > stamp+301
            raw = snapshot(DB, now=clock)
            publish(dest/"snapshot.json", raw)
            assert (await c.get(page)).status_code == 200
            assert (await c.get(js)).status_code == 200
            resp = await c.get(api)
            assert resp.status_code == 200 and resp.json() == raw
            assert all(raw[k]["state"] == expected for k in ("shops", "restock", "ledger"))
            rendered = json.loads(subprocess.check_output(
                ["node", str(ROOT/"mj_preview/test_owner_ui.cjs"), "--fixture", str(dest/"snapshot.json"),
                 "--now", str(clock)], encoding="utf-8", timeout=12))
            if expected == "fresh":
                assert raw["shops"]["own_public_stock"] == {"skus": 7, "units": 21}
                assert rendered["shops-value"] == "고유 SKU 7종 · 수량 21개"
                assert raw["ledger"]["through_seq"] == 4521
                assert f'{raw["ledger"]["market_settles_1h"]}건' in rendered["ledger-value"]
            else:
                assert all(rendered[k+"-value"] == "" for k in ("shops", "restock", "ledger"))
            print(expected, "page/JS/snapshot=200/200/200", "stock:", rendered["shops-value"] or "hidden",
                  "settles:", rendered["ledger-value"] or "hidden", "restock:", rendered["restock-value"] or "hidden")
        print("anonymous: 401/401/401; no browser session, model, external request, or trading tool used")


if __name__ == "__main__":
    sha = hashlib.sha256(DB.read_bytes()).hexdigest()
    assert sha == "d9fb15fec697205bb92fe584449fbca4c47eee35a5892b42d0c406960d9b9e00"
    with tempfile.TemporaryDirectory(prefix="mj-owner-accept-", dir=ROOT) as folder:
        asyncio.run(check(Path(folder)))
    assert hashlib.sha256(DB.read_bytes()).hexdigest() == sha
    print("Original two-window DB SHA256 unchanged:", sha)
