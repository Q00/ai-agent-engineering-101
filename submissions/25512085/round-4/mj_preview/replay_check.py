"""Acceptance replay of the supplied R4 archive; no listener, external API or wallet."""

import asyncio
from contextlib import closing
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx

from observation import API, PAGE, mount_preview, observation


HERE = Path(__file__).resolve().parent
PACKAGE = HERE.parent.parent / "MJ-market-agent-v2"
SEED = PACKAGE / "mj-market.sqlite3"
AS_OF = datetime.fromisoformat("2026-11-25T00:33:10+09:00").timestamp()
sys.path.insert(0, str(HERE.parents[3] / "scripts" / "round4"))
import miniapp


def ingest(archive, output):
    spec = importlib.util.spec_from_file_location("mj_observer", PACKAGE / "MJ-market-observer.py")
    observer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(observer)
    samples = {}
    for endpoint in ("restock", "village", "shops", "ledger"):
        stamp, body, error = archive.execute(
            "SELECT utc,payload,error FROM samples WHERE endpoint=? AND utc<=? ORDER BY id DESC LIMIT 1",
            (endpoint, AS_OF)).fetchone()
        assert error is None
        samples[endpoint] = (stamp, json.loads(body))
    through = samples["ledger"][1]["through_seq"]
    assert samples["ledger"][1]["current"] is True
    clock = [AS_OF]

    def fixture_get(path):
        url = urlsplit(path)
        if url.path == "/api/forum":
            return []  # This view does not need forum posts.
        endpoint = url.path.removeprefix("/api/")
        stamp, payload = samples[endpoint]
        clock[0] = stamp  # Keep original per-endpoint observation times.
        if endpoint != "ledger":
            return payload
        after = int(parse_qs(url.query)["after"][0])
        return [json.loads(raw) for raw, in archive.execute(
            "SELECT raw FROM ledger WHERE seq>? AND seq<=? ORDER BY seq LIMIT 500", (after, through))]

    states = []
    for _ in range(3):  # partial page budget, catch up, then replay the last page
        result = observer.observe(output, fixture_get, max_pages=3, now=lambda: clock[0])
        assert not result["errors"] and not result.get("deferred")
        states.append(result["ledger_current"])
    with closing(sqlite3.connect(output.as_uri() + "?mode=ro", uri=True)) as copy:
        count, distinct, last = copy.execute("SELECT count(*),count(DISTINCT seq),max(seq) FROM ledger").fetchone()
    assert states == [False, True, True] and count == distinct == last == through
    print("archived REST input -> real collector: complete=", states, "rows=", count, "distinct_seq=", distinct)


async def check_page(shop, collected):
    key = secrets.token_urlsafe(18)  # ephemeral test Gate, not the operational cookie
    web = miniapp.app(shop, SimpleNamespace(app_tools={}), SimpleNamespace(tools={}), None, key=key)
    mount_preview(web, collected, shop_root=shop)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web), base_url="http://fixture") as client:
        denied = (await client.get(API)).status_code
        assert denied == 401
        client.cookies.set(miniapp.COOKIE, key)
        historical = observation(SEED, now=AS_OF)
        with patch("observation.time.time", return_value=AS_OF):  # test only; HTTP has no as-of parameter
            reply = await client.get(API)
            assert reply.status_code == 200 and reply.json() == historical
            page = await client.get(PAGE)
            own = historical["shops"]["own_public_stock"]
            assert page.status_code == 200 and f"{own['skus']}종 · {own['units']}개" in page.text
        current = (await client.get(API)).json()
        assert current["shops"]["state"] == current["ledger"]["state"] == "stale"
        assert "own_public_stock" not in current["shops"] and "market_settles_1h" not in current["ledger"]
        print("real Gate: anonymous=", denied, "owner_api=", reply.status_code, "owner_page=", page.status_code)
        print("fixture as-of 2026-11-25 00:33:10 KST:", json.dumps(historical, ensure_ascii=False))
        print("wall clock: shops=stale ledger=stale (historical quantities and sales withheld)")


def main():
    before = hashlib.sha256(SEED.read_bytes()).digest()
    with tempfile.TemporaryDirectory(prefix="mj-replay-", dir=HERE.parent) as tmp:
        path = Path(tmp)
        with closing(sqlite3.connect(SEED.as_uri() + "?mode=ro", uri=True)) as archive:
            archive.execute("BEGIN")
            ingest(archive, path / "collector.sqlite3")
        asyncio.run(check_page(path, path / "collector.sqlite3"))
    assert hashlib.sha256(SEED.read_bytes()).digest() == before
    print("source SHA256 unchanged:", before.hex())


if __name__ == "__main__":
    main()
