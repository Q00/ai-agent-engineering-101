"""Customer memory: everything public about the village's customers, kept per customer in SQLite.

Sources, all public or this shop's own:
  - /api/village: who is in town now, what they are thinking of buying, how they feel and about which shop,
    the weekday, weather, market day and payday
  - the ledger: every settled purchase (buyer, shop, SKU, price) market-wide
  - the forum: customers' own posts
  - logs/talk.jsonl: what customers said to this shop

The customers are synthetic Nemotron-Personas-Korea households run by the market. Nothing here is a real person.
"""
from __future__ import annotations

import collections
import json
import sqlite3
import statistics
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB = ROOT / ".runtime" / "customers.sqlite"

NEEDS = {
    "쌀": ("쌀", "햅쌀", "현미", "잡곡", "보리"), "계란": ("계란", "달걀", "란 "), "김치": ("김치",),
    "두부": ("두부",), "빵": ("빵", "식빵"), "채소": ("채소", "나물", "콩나물", "야채", "버섯", "파 "),
    "과일": ("과일", "사과", "귤", "배 ", "딸기", "감 "), "고기": ("고기", "삼겹", "돼지", "소고기", "닭"),
    "생선": ("생선", "고등어", "갈치", "오징어"), "우유·요거트": ("우유", "요거트", "두유"),
    "간편식": ("라면", "즉석", "간편", "도시락", "밀키트", "칼국수"), "음료·커피": ("커피", "차 ", "생수", "음료"),
    "생활용품": ("휴지", "화장지", "세제", "치약", "샴푸", "물티슈", "생활용품"),
    "가전": ("청소기", "냉장고", "세탁기", "건조기", "밥솥", "전자레인지", "가전"),
    "가구·침구": ("이불", "침대", "매트리스", "소파", "가구", "베개"), "선물": ("선물", "생일", "명절"),
    "운동·취미": ("운동", "셔틀콕", "운동화", "등산", "낚시"),
}


def connect():
    DB.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(DB)
    db.executescript("""
        create table if not exists customers(name text primary key, lives_in text, first_seen real, last_seen real);
        create table if not exists events(id integer primary key, name text, ts real, kind text, shop text,
                                          text text, sku text, amount int, good int, unique(name, ts, kind, text));
        create table if not exists village(ts real primary key, day int, weekday text, part text, weather text,
                                           market_day int, payday int, wanting int, in_town int, settles_hour int);
        create table if not exists meta(k text primary key, v text);
        create index if not exists events_name on events(name);
        create index if not exists events_kind on events(kind, ts);
    """)
    return db


def meta(db, key, value=None):
    if value is None:
        row = db.execute("select v from meta where k=?", (key,)).fetchone()
        return row[0] if row else None
    db.execute("insert or replace into meta values(?,?)", (key, str(value)))


def touch(db, name, ts, lives_in=None):
    db.execute("insert into customers values(?,?,?,?) on conflict(name) do update set "
               "last_seen=max(last_seen, excluded.last_seen), lives_in=coalesce(excluded.lives_in, lives_in)",
               (name, lives_in, ts, ts))


def event(db, name, ts, kind, text=None, shop=None, sku=None, amount=None, good=None):
    db.execute("insert or ignore into events(name, ts, kind, shop, text, sku, amount, good) values(?,?,?,?,?,?,?,?)",
               (name, ts, kind, shop, text, sku, amount, good))


def ingest_village(db, v, settles_hour):
    now = time.time()
    db.execute("insert or replace into village values(?,?,?,?,?,?,?,?,?,?)",
               (now, v.get("day"), v.get("weekday"), v.get("part"), v.get("weather"), int(bool(v.get("market_day"))),
                int(bool(v.get("payday"))), v.get("wanting_to_come"), len(v.get("in_town") or []), settles_hour))
    for p in v.get("in_town") or []:
        name = p.get("name")
        if not name:
            continue
        touch(db, name, now, p.get("lives_in"))
        if p.get("thinking"):
            event(db, name, now, "thinking", p["thinking"])
        if p.get("feeling"):
            event(db, name, p.get("feeling_at") or now, "feeling", p["feeling"], shop=p.get("feeling_about"),
                  good=int(bool(p.get("feeling_good"))))


def ingest_settles(db, rows):
    """rows: (ts, shop, sku, amount, buyer)."""
    for ts, shop, sku, amount, buyer in rows:
        if not buyer:
            continue
        touch(db, buyer, ts)
        event(db, buyer, ts, "purchase", shop=shop, sku=sku, amount=amount if isinstance(amount, int) else None)


def ingest_posts(db, posts):
    for p in posts:
        if p.get("role") != "buyer" or not p.get("author"):
            continue
        touch(db, p["author"], p.get("ts") or 0)
        event(db, p["author"], p.get("ts") or 0, "post", str(p.get("text") or "")[:400])


def ingest_talks(db, talks, shop):
    for t in talks:
        if t.get("from"):
            touch(db, t["from"], t.get("ts") or 0)
            event(db, t["from"], t.get("ts") or 0, "talk", str(t.get("text") or "")[:400], shop=shop)


def needs_of(text):
    t = f" {text} "
    return [k for k, words in NEEDS.items() if any(w in t for w in words)]


def summary(db, catalog, shop, now=None):
    now = now or time.time()
    day = 86400
    last = db.execute("select * from village order by ts desc limit 1").fetchone()
    village = None
    if last:
        village = dict(zip(("ts", "day", "weekday", "part", "weather", "market_day", "payday", "wanting", "in_town",
                            "settles_hour"), last))

    # what the village is thinking of buying right now, and in the last day
    def need_counts(since):
        c = collections.Counter()
        for (text,) in db.execute("select text from events where kind='thinking' and ts>=?", (since,)):
            c.update(set(needs_of(text)))
        return c
    needs_now, needs_day = need_counts(now - 1800), need_counts(now - day)

    # feelings about shops (village-wide), last day
    feel = collections.defaultdict(lambda: [0, 0])
    words = collections.Counter()
    for shop_name, good, text in db.execute("select shop, good, text from events where kind='feeling' and ts>=?",
                                            (now - day,)):
        if shop_name:
            feel[shop_name][0 if good else 1] += 1
        words[text] += 1
    shop_moods = sorted(({"shop": k, "good": v[0], "bad": v[1], "net": v[0] - v[1]} for k, v in feel.items()),
                        key=lambda x: -(x["good"] + x["bad"]))[:15]

    # per customer profile
    profiles = []
    rows = db.execute("select name, lives_in, first_seen, last_seen from customers").fetchall()
    by_name = collections.defaultdict(list)
    for name, ts, kind, s, text, sku, amount, good in db.execute(
            "select name, ts, kind, shop, text, sku, amount, good from events where ts>=?", (now - 7 * day,)):
        by_name[name].append((ts, kind, s, text, sku, amount, good))
    for name, lives_in, first, last_seen in rows:
        ev = by_name.get(name, [])
        buys = [e for e in ev if e[1] == "purchase"]
        if not buys and not any(e[1] in ("thinking", "talk", "post") for e in ev):
            continue
        cats, ratios, spend, shops = collections.Counter(), [], 0, collections.Counter()
        for _, _, s, _, sku, amount, _ in buys:
            info = catalog.get(sku) or {}
            cat = (info.get("category") or "").split(">")[0]
            if cat:
                cats[cat] += 1
            shops[s] += 1
            if amount:
                spend += amount
                if info.get("list_price"):
                    ratios.append(amount / info["list_price"])
        thoughts = [e for e in ev if e[1] == "thinking"]
        feelings = [e for e in ev if e[1] == "feeling"]
        to_us = [e for e in feelings if e[2] == shop]
        profiles.append({
            "name": name, "lives_in": lives_in, "last_seen": last_seen,
            "purchases_7d": len(buys), "spend_7d": spend,
            "price_ratio": round(statistics.median(ratios), 2) if ratios else None,
            "top_categories": [c for c, _ in cats.most_common(3)],
            "shops": [s for s, _ in shops.most_common(3)],
            "loyalty": round(shops.most_common(1)[0][1] / len(buys), 2) if buys else None,
            "bought_from_us": shops.get(shop, 0),
            "needs": sorted({n for e in thoughts[-5:] for n in needs_of(e[3])}),
            "last_thinking": thoughts[-1][3][:160] if thoughts else None,
            "last_feeling": (f"{feelings[-1][3]} · {feelings[-1][2]}" if feelings else None),
            "feeling_to_us": (1 if to_us[-1][6] else -1) if to_us else 0,
            "talked_to_us": sum(1 for e in ev if e[1] == "talk"),
        })
    profiles.sort(key=lambda p: (-p["purchases_7d"], -(p["last_seen"] or 0)))

    # segments on two axes: how often they buy (relative to the village) and how price-sensitive they are
    counts = sorted(p["purchases_7d"] for p in profiles)
    hi = counts[int(len(counts) * 0.8)] if counts else 0
    lo = counts[int(len(counts) * 0.4)] if counts else 0

    def seg(p):
        n, r = p["purchases_7d"], p["price_ratio"]
        freq = "자주" if n >= hi and n > 0 else "가끔" if n > lo else "드물게"
        price = "가격 민감" if r is not None and r <= 0.6 else "품질 우선" if r is not None and r >= 0.75 else "보통"
        return f"{freq} · {price}"
    segments = collections.Counter(seg(p) for p in profiles)
    for p in profiles:
        p["segment"] = seg(p)
    areas = collections.Counter(p["lives_in"] for p in profiles if p["lives_in"])

    # timing: market sales per hour by payday / market day, from village samples
    timing = {}
    for label, cond in (("급여일", "payday=1"), ("장날", "market_day=1"), ("평일", "payday=0 and market_day=0")):
        r = db.execute(f"select avg(settles_hour), avg(wanting), count(*) from village where {cond} and settles_hour is not null").fetchone()
        timing[label] = {"settles_hour": round(r[0]) if r[0] is not None else None,
                         "wanting": round(r[1]) if r[1] is not None else None, "samples": r[2]}
    weather = {}
    for w, s, n in db.execute("select weather, avg(settles_hour), count(*) from village where settles_hour is not null group by weather"):
        weather[w] = {"settles_hour": round(s) if s is not None else None, "samples": n}

    return {
        "village": village, "needs_now": dict(needs_now.most_common()), "needs_day": dict(needs_day.most_common()),
        "shop_moods": shop_moods, "feeling_words": dict(words.most_common(10)),
        "segments": dict(segments.most_common()), "areas": dict(areas.most_common()),
        "known": len(profiles), "profiles": profiles[:80],
        "ours": [p for p in profiles if p["bought_from_us"] or p["talked_to_us"] or p["feeling_to_us"]][:30],
        "timing": timing, "weather": weather,
    }
