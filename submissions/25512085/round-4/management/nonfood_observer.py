"""Read-only public forum projection and a bounded, private shop inquiry journal."""

import argparse
from contextlib import closing
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import queue
import re
import sqlite3
import tempfile
import threading
import time
import unicodedata

WINDOW = 7 * 86400
MAX_ROWS = 500
SKU = re.compile(r"\bG[0-9a-fA-F]{8}\b")
WANT = re.compile(r"찾(?:아요|습니다|고|는)|필요|구(?:매|입|하고)|사고\s*싶|갖고\s*싶|있(?:나요|을까요|습니까)|파(?:나요|시나요)|판매(?:하나요|하시나요)|가격|견적|재고|주문|부탁|알려\s*주|바랍니다|못\s*샀|원합니다")
NEGATIVE = re.compile(r"(?:필요[가도]?\s*없|않(?:아요|습니다)|취소|관심\s*없|(?:이미|방금)\s*(?:샀|구매)|구매했|판매합니다|팝니다|추천합니다|무료\s*나눔)")


def safe(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit and not any(unicodedata.category(c).startswith("C") for c in value)


def normalized(text):
    return "".join(x for x in unicodedata.normalize("NFKC", text).casefold() if x.isalnum())


def product_index(catalog):
    return {r["sku"]: r["name"] for r in catalog if isinstance(r, dict) and r.get("kind") == "goods"
            and isinstance(r.get("sku"), str) and SKU.fullmatch(r["sku"]) and safe(r.get("name"), 160)}


class Matcher:
    def __init__(self, goods):
        self.goods = goods
        keys = {}
        for sku, name in goods.items():
            exact = normalized(name)
            if len(exact) >= 6:
                keys.setdefault(exact, set()).add(sku)
        self.names = [(k, next(iter(v))) for k, v in keys.items() if len(v) == 1]

    def match(self, text, direct_sku=None):
        text = text[:2500] if isinstance(text, str) else ""
        found = set()
        if isinstance(direct_sku, str) and direct_sku in self.goods and not NEGATIVE.search(text):
            found.add(direct_sku)
        for clause in re.split(r"[?!。\n;]+|\s+대신\s+", text):
            if not WANT.search(clause) or NEGATIVE.search(clause):
                continue
            explicit = SKU.findall(clause)
            if explicit:
                found.update(k for k in explicit if k in self.goods)
                continue
            stripped = normalized(clause)
            candidates = [(k, sku) for k, sku in self.names if k in stripped]
            if len(candidates) == 1:
                found.add(candidates[0][1])
        return found


def clock(value):
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return int(stamp.timestamp()) if stamp.tzinfo else None
    except (ValueError, OSError, OverflowError):
        return None


def outlook(person, now, fresh):
    result = dict(state="unknown", earliest=None, latest=None)
    if not fresh:
        return result
    r = person.get("return_outlook") or {}
    if person.get("visit_status") == "in_town" and r.get("state") == "present":
        return dict(result, state="present")
    if r.get("state") != "rest_scenarios":
        return result
    scenarios = r.get("rest_end_scenarios") or {}
    works = [(clock(s.get("earliest")), clock(s.get("latest"))) for s in scenarios.values() if isinstance(s, dict)]
    works = [(a, b) for a, b in works if a is not None and b is not None and a <= b and b >= now]
    if not works:
        return result
    return dict(state="estimated", earliest=max(now, min(a for a, _ in works)), latest=max(b for _, b in works))


def read_json(path, limit=32 * 1024 * 1024):
    with path.open("rb") as f:
        raw = f.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("oversize input")
    return json.loads(raw)


def atomic(path, data):
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".nonfood-", delete=False) as f:
            tmp = Path(f.name)
            f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode())
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def db_ro(path):
    return sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True, timeout=2)


def forum_events(dbfile, through, end, people, matcher, now):
    with closing(db_ro(dbfile)) as db:
        rows = db.execute(
            "SELECT id,utc,author,text FROM forum WHERE round=4 AND role='buyer' "
            "AND id<=? AND utc BETWEEN ? AND ? ORDER BY id", (through, now-WINDOW, end))
        for ident, when, who, text in rows:
            if who in people:
                for sku in matcher.match(text):
                    yield str(ident), int(when), who, sku


def collect(events, people, goods, now, village_fresh):
    groups, seen = {}, set()
    for event, when, who, sku in events:
        key = event, who, sku
        if key in seen or who not in people or sku not in goods or not now-WINDOW <= when <= now:
            continue
        seen.add(key)
        row = groups.setdefault((who, sku), [0, 0])
        row[0] += 1
        row[1] = max(row[1], when)
    return [dict(household=who, sku=sku, name=goods[sku], count=n, last_at=when,
                 **{"return": outlook(people[who], now, village_fresh)})
            for (who, sku), (n, when) in
            sorted(groups.items(), key=lambda x: (-x[1][0], -x[1][1], x[0]))[:MAX_ROWS]]


class Recorder:
    """In-process A2A hook. Queue only; no inline file/network I/O and no raw text persisted."""
    def __init__(self, directory):
        self.directory = Path(directory)
        self.inputs = queue.Queue(128)
        threading.Thread(target=self.worker, name="nonfood-inquiries", daemon=True).start()

    def offer(self, message_id, claim, text, data):
        if not safe(message_id, 180) or not safe(claim, 48):
            return
        sku = data.get("sku") if isinstance(data, dict) else None
        digest = hashlib.sha256(message_id.encode()).hexdigest()
        try:
            self.inputs.put_nowait((digest, int(time.time()), claim, text[:2500], sku))
        except (queue.Full, TypeError):
            pass

    def worker(self):
        prepared = None
        cache_at = 0
        while True:
            try:
                item = self.inputs.get(timeout=15)
            except queue.Empty:
                item = None
            now = int(time.time())
            try:
                if now - cache_at >= 30 or prepared is None:
                    prepared, cache_at = read_json(self.directory / "classifier.json", 1024 * 1024), now
                    index = Matcher(prepared["goods"])
                    people = set(prepared["people"])
                with closing(sqlite3.connect(self.directory / "shop.sqlite3", timeout=2)) as db, db:
                    db.execute("CREATE TABLE IF NOT EXISTS shop(event TEXT,at INTEGER,household TEXT,sku TEXT,PRIMARY KEY(event,household,sku))")
                    db.execute("CREATE INDEX IF NOT EXISTS shop_at ON shop(at)")
                    db.execute("CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY,value INTEGER)")
                    db.execute("INSERT OR IGNORE INTO metadata VALUES('since',?)", (now,))
                    db.execute("INSERT OR REPLACE INTO metadata VALUES('heartbeat',?)", (now,))
                    if item:
                        event, at, who, text, sku = item
                        if who in people:
                            db.executemany("INSERT OR IGNORE INTO shop VALUES(?,?,?,?)",
                                           ((event, at, who, p) for p in index.match(text, sku)))
                    else:
                        db.execute("DELETE FROM shop WHERE at<?", (now-WINDOW,))
            except (OSError, ValueError, KeyError, sqlite3.Error):
                prepared = None


def publish(state, private, output):
    now = int(time.time())
    observer = read_json(state / "market_observer" / "latest.json")
    t = clock(observer.get("generated_at"))
    if observer.get("role") != "market_observer" or t is None or not -10 <= now-t <= 300:
        raise ValueError("observer not fresh")
    snapshot = Path(observer["snapshot"]).resolve(strict=True)
    if snapshot.parent != (state / "snapshots").resolve() or not snapshot.name.startswith("capture-"):
        raise ValueError("snapshot outside observer")
    o = observer["output"]
    coverage, village = o["coverage"], o["clock"]
    roster_at = clock(village.get("village_observed_at"))
    village_fresh = village.get("village_fresh") is True and roster_at is not None and 0 <= now-roster_at <= 300
    people = {h["household_id"]: h for h in o["households"] if safe(h.get("household_id"), 48)}
    goods = product_index(read_json(snapshot / "catalog.json"))
    if not people or not goods:
        raise ValueError("empty source")
    atomic(private / "classifier.json", dict(goods=goods, people=sorted(people)))
    manifest = read_json(snapshot / "manifest.json")
    through = manifest.get("forum_through")
    forum_at = clock((manifest.get("fetched") or {}).get("forum"))
    end = clock(o.get("as_of"))
    forum = dict(state="unavailable", items=[])
    if type(through) is int and through >= 0 and end is not None and forum_at is not None and -10 <= now-forum_at <= 300:
        try:
            rows = forum_events(snapshot / "market.sqlite3", through, min(now, end, forum_at), people, Matcher(goods), now)
            forum = dict(state="ready", items=collect(rows, people, goods, now, village_fresh))
        except (OSError, sqlite3.Error):
            pass
    shop = dict(state="not_recorded", since=None, items=[])
    dbfile = private / "shop.sqlite3"
    if dbfile.is_file():
        try:
            with closing(db_ro(dbfile)) as db:
                meta = dict(db.execute("SELECT key,value FROM metadata"))
                if 0 <= now-meta["heartbeat"] <= 90:
                    rows = db.execute("SELECT event,at,household,sku FROM shop WHERE at>=?", (now-WINDOW,))
                    shop = dict(state="ready", since=meta["since"], items=collect(rows, people, goods, now, village_fresh))
                else:
                    shop = dict(state="unavailable", since=meta.get("since"), items=[])
        except (KeyError, OSError, sqlite3.Error):
            shop["state"] = "unavailable"
    atomic(output, dict(schema=1, generated_at=t, window_days=7, forum=forum, shop=shop))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--private", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--watch", action="store_true")
    a = p.parse_args()
    while True:
        try:
            publish(a.state, a.private, a.output)
        except (OSError, ValueError, TypeError, KeyError, sqlite3.Error):
            if not a.watch:
                raise SystemExit(1)
        if not a.watch:
            return
        time.sleep(30)


if __name__ == "__main__":
    main()
