"""One collector for the public market, one event store for every consumer.

Before this, five watchers and the dashboard each paged the ledger, forum and board on their own clocks and kept their
own caches. Their views disagreed: one of them did not know the shop's earlier tunnel URLs, so sales made under an old
URL were not ours to the restock planner, and restocking stalled for 7.5 hours on 12/2.

    python market_store.py --watch      # collect continuously (ledger 15 s, forum 30 s, village and shops 60 s,
                                        # board every 5 min)

Consumers read views from .runtime/market.sqlite (own_urls, own_settles, market_settles, latest snapshots). The
store only holds public market data. Nothing here signs, pays, posts or calls a model.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sqlite3
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
DB = ROOT / ".runtime" / "market.sqlite"
MARKET = "https://market.ourolabs.ai"
SHOP = "seochanit"
EVERY = {"ledger": 15, "forum": 30, "village": 60, "shops": 60, "board": 300}


def connect(path=None):
    path = Path(path or DB)
    path.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.executescript("""
        pragma journal_mode=wal;
        create table if not exists events(seq integer primary key, ts real, round int, kind text, data text);
        create index if not exists events_kind_ts on events(kind, ts);
        create table if not exists shop_urls(url text primary key, name text, first_ts real);
        create table if not exists forum(id integer primary key, ts real, round int, role text, author text,
                                         thread int, text text, likes int, dislikes int);
        create index if not exists forum_ts on forum(ts);
        create table if not exists snapshots(kind text, ts real, body text, primary key(kind, ts));
        create table if not exists meta(k text primary key, v text);
    """)
    return db


def _meta(db, key, value=None):
    if value is None:
        row = db.execute("select v from meta where k=?", (key,)).fetchone()
        return row[0] if row else None
    db.execute("insert or replace into meta values(?,?)", (key, str(value)))


def _get(path, timeout=30):
    req = urllib.request.Request(MARKET + path, headers={"user-agent": "seochanit-collector/1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def norm(url):
    return str(url or "").rstrip("/")


# --- ingestion

def ingest_ledger(db, rows):
    added = 0
    for row in rows:
        if not isinstance(row, dict) or type(row.get("seq")) is not int:
            continue
        data = row.get("data") or {}
        db.execute("insert or ignore into events values(?,?,?,?,?)",
                   (row["seq"], row.get("ts"), row.get("round"), row.get("kind"), json.dumps(data, ensure_ascii=False)))
        if row.get("kind") == "join" and data.get("role") == "shop" and data.get("url"):
            db.execute("insert or ignore into shop_urls values(?,?,?)", (norm(data["url"]), data.get("name"), row.get("ts")))
        added += 1
    return added


def seed_from_capture(db):
    """Start from the newest full-ledger capture on disk rather than paging 60k rows from the API."""
    captures = sorted((ROOT / ".runtime").glob("score-capture-*.json"))
    if not captures or int(_meta(db, "ledger_cursor") or 0):
        return 0
    rows = json.loads(captures[-1].read_text(encoding="utf-8")).get("ledger") or []
    added = ingest_ledger(db, rows)
    if rows:
        _meta(db, "ledger_cursor", max(r["seq"] for r in rows if isinstance(r, dict) and type(r.get("seq")) is int))
    db.commit()
    return added


def collect_ledger(db, fetch=_get, pages=40):
    cursor = int(_meta(db, "ledger_cursor") or 0)
    total = 0
    for _ in range(pages):
        page = fetch(f"/api/ledger?after={cursor}")
        rows = page.get("entries", page) if isinstance(page, dict) else page
        rows = [r for r in rows or [] if isinstance(r, dict) and r.get("seq", 0) > cursor]
        if not rows:
            break
        total += ingest_ledger(db, rows)
        cursor = rows[-1]["seq"]
        _meta(db, "ledger_cursor", cursor)
        db.commit()
        if len(rows) < 500:
            break
    return total


def collect_forum(db, fetch=_get, pages=25):
    since = int(_meta(db, "forum_cursor") or 0)
    if not since:
        latest = fetch("/api/forum?limit=100") or []
        since = max([p.get("id", 0) for p in latest] or [1]) - 2000
    total = 0
    for _ in range(pages):
        page = fetch(f"/api/forum?since={since}&limit=100") or []
        for p in page:
            db.execute("insert or replace into forum values(?,?,?,?,?,?,?,?,?)",
                       (p.get("id"), p.get("ts"), p.get("round"), p.get("role"), p.get("author"), p.get("thread"),
                        p.get("text"), p.get("likes"), p.get("dislikes")))
        if not page:
            break
        since = page[-1]["id"]
        total += len(page)
        if len(page) < 100:
            break
    _meta(db, "forum_cursor", since)
    db.commit()
    return total


def snapshot(db, kind, body, now=None):
    db.execute("insert or replace into snapshots values(?,?,?)", (kind, now or time.time(),
                                                                  json.dumps(body, ensure_ascii=False)))
    db.execute("delete from snapshots where kind=? and ts < ?", (kind, (now or time.time()) - 3 * 86400))
    db.commit()


# --- views every consumer shares

def own_urls(db, name=SHOP):
    """Every URL this shop has had (one per tunnel), plus its name: the single test of 'is this sale ours'."""
    return {name} | {url for (url,) in db.execute("select url from shop_urls where name=?", (name,))}


def shop_names(db):
    return {url: name for url, name in db.execute("select url, name from shop_urls")}


def settles(db, since, until=None):
    """[(ts, shop name, sku, amount, buyer, unit)] for market settlements in the window, shop resolved by name."""
    names = shop_names(db)
    out = []
    for ts, data in db.execute("select ts, data from events where kind='settle' and ts>=? and ts<?",
                               (since, until or 4e9)):
        d = json.loads(data)
        shop = names.get(norm(d.get("shop")), d.get("shop"))
        out.append((ts, shop, d.get("sku") or d.get("item"), d.get("amount"), d.get("buyer"), d.get("unit")))
    return out


def own_settles(db, since, name=SHOP):
    return [row for row in settles(db, since) if row[1] == name]


def latest(db, kind, max_age=None):
    row = db.execute("select ts, body from snapshots where kind=? order by ts desc limit 1", (kind,)).fetchone()
    if not row or (max_age is not None and time.time() - row[0] > max_age):
        return None
    return json.loads(row[1])


def history(db, kind, since):
    return [(ts, json.loads(body)) for ts, body in
            db.execute("select ts, body from snapshots where kind=? and ts>=? order by ts", (kind, since))]


def forum_since(db, since):
    cols = ("id", "ts", "round", "role", "author", "thread", "text", "likes", "dislikes")
    return [dict(zip(cols, row)) for row in db.execute("select * from forum where ts>=? order by id", (since,))]


# --- the collector

def run(watch):
    db = connect()
    seed_from_capture(db)
    due = {k: 0 for k in EVERY}
    while True:
        now = time.time()
        for kind, gap in EVERY.items():
            if now < due[kind]:
                continue
            try:
                if kind == "ledger":
                    collect_ledger(db)
                elif kind == "forum":
                    collect_forum(db)
                elif kind == "village":
                    snapshot(db, "village", _get("/api/village"), now)
                elif kind == "shops":
                    snapshot(db, "shops", _get("/api/shops"), now)
                elif kind == "board":
                    snapshot(db, "board4", _get("/api/board?round=4"), now)
                    snapshot(db, "board3", _get("/api/board?round=3"), now)
                due[kind] = now + gap
            except Exception as error:                      # one failed source never stops the others
                print(f"[collector] {time.strftime('%H:%M:%S')} {kind} delayed: {type(error).__name__}", flush=True)
                due[kind] = now + min(gap, 30)
        if not watch:
            return 0
        time.sleep(5)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--watch", action="store_true")
    a = p.parse_args(argv)
    return run(a.watch)


if __name__ == "__main__":
    raise SystemExit(main())
