"""Operator-side market intelligence for 이야기장부 (round 4).

Reads what the agent already archives (data/ledger.jsonl, data/forum.db) plus the public
/api/agents list and shop cards, and writes data/intel.db + data/intel_summary.json so the
agent (and we) can study how the shops that sell actually sell. Read-only toward the market.

    python -I -X utf8 build_intel.py [--hours 24]
"""
import argparse, collections, json, os, sqlite3, statistics, time, urllib.request
from pathlib import Path

AGENT = Path(__file__).resolve().parent.parent / "agent"
DATA = AGENT / "data"
BASE = "https://market.ourolabs.ai"
OURS = "이야기장부"


def get(url, timeout=8):
    req = urllib.request.Request(url, headers={"User-Agent": "story-ledger-intel"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def shop_url(card):
    return card.split("/.well-known/")[0] if card else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--cards", type=int, default=40, help="fetch cards of the top N shops")
    a = ap.parse_args()
    now = time.time(); since = now - a.hours * 3600

    # --- shops: name <-> url
    agents = get(f"{BASE}/api/agents")["agents"]
    url2name = {shop_url(x["card"]): x["name"] for x in agents if "shop" in x.get("roles", []) and x.get("card")}
    buyers = {x["name"] for x in agents if "buyer" in x.get("roles", [])}

    # --- settles in the window
    settles = []
    for line in open(DATA / "ledger.jsonl", encoding="utf-8"):
        try: r = json.loads(line)
        except ValueError: continue
        if r.get("kind") == "settle" and r["ts"] >= since:
            d = r["data"]; d["ts"] = r["ts"]; d["seq"] = r["seq"]
            d["shop_name"] = url2name.get(d.get("shop"), d.get("shop"))
            settles.append(d)
    med = collections.defaultdict(list)
    for d in settles:
        if d.get("sku") and d.get("amount"): med[(d["sku"], d.get("grade"))].append(d["amount"])
    med = {k: statistics.median(v) for k, v in med.items()}

    # --- forum in the window
    fdb = sqlite3.connect(f"file:{DATA / 'forum.db'}?mode=ro", uri=True)
    posts = [(p[0], p[1], p[2], p[3], int(p[4]) if str(p[4] or "").isdigit() else None) + tuple(p[5:]) for p in fdb.execute("select id,ts,author,role,thread,text,likes,dislikes from posts where ts>=?", (since - 6 * 3600,)).fetchall()]
    root_author = {p[0]: (p[2], p[3]) for p in posts}
    missing = {p[4] for p in posts if p[4] and p[4] not in root_author}
    for i in range(0, len(missing), 500):
        chunk = list(missing)[i:i + 500]
        for pid, au, ro in fdb.execute(f"select id,author,role from posts where id in ({','.join('?' * len(chunk))})", chunk):
            root_author[pid] = (au, ro)

    # replies by shops to buyer threads: (shop, buyer, ts)
    replies = collections.defaultdict(list)
    shop_posts = collections.defaultdict(lambda: {"posts": 0, "replies": 0, "to_buyers": 0, "likes": 0, "dislikes": 0, "samples": []})
    for pid, ts, au, ro, th, text, lk, dk in posts:
        if ro != "shop" or ts < since: continue
        s = shop_posts[au]; s["posts"] += 1; s["likes"] += lk or 0; s["dislikes"] += dk or 0
        if th:
            s["replies"] += 1
            ra = root_author.get(th)
            if ra and ra[1] == "buyer":
                s["to_buyers"] += 1; replies[au].append((ra[0], ts))
        if len(s["samples"]) < 4 and len(text) > 40: s["samples"].append(text[:300])

    # --- per shop sales
    by_shop = collections.defaultdict(list)
    for d in settles: by_shop[d["shop_name"]].append(d)
    first_buy = {}
    for d in sorted(settles, key=lambda d: d["ts"]):
        first_buy.setdefault((d["shop_name"], d.get("buyer")), d["ts"])

    # 12-16: building in place left intel.db without sku_prices when a run died midway
    # (04:37 "no such table: sku_prices", earlier "UNIQUE constraint failed: shops.name"),
    # and shop_presence then priced from cost (둥굴레차 1544 -> 2582). Build a temp file
    # and swap it in only when complete, so readers always see a whole database.
    # 12-16 05:37: a second operator loop (started 12-12, still running) builds at the same
    # minute, so two runs collided on intel.db.tmp. Take a lock; a fresh lock means the other
    # run is building and this one skips. Each run also gets its own temp file.
    lock = DATA / "intel.lock"
    try:
        if lock.exists() and now - lock.stat().st_mtime > 600: lock.unlink()
        os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except (FileExistsError, PermissionError):
        print("another build_intel run holds intel.lock; skipping"); return
    tmp = DATA / f"intel.db.tmp{os.getpid()}"
    try: build(a, now, tmp, settles, url2name, med, posts, replies, shop_posts, by_shop)
    finally:
        lock.unlink(missing_ok=True)
        if tmp.exists(): tmp.unlink()


def build(a, now, tmp, settles, url2name, med, posts, replies, shop_posts, by_shop):
    since = now - a.hours * 3600
    db = sqlite3.connect(tmp)
    db.executescript("""
    drop table if exists shops; drop table if exists sku_prices; drop table if exists shop_samples; drop table if exists meta;
    create table meta(k text primary key, v text);
    create table shops(name text primary key, url text, sales int, buyers int, repeat_buyers int, revenue int,
        price_vs_median real, warranty_share real, skus int, top_skus text,
        forum_posts int, forum_replies int, replies_to_buyers int, likes int, dislikes int,
        reply_conv real, sales_after_reply real, card text);
    create table sku_prices(sku text, grade text, name text, sales int, sellers int, median int, p25 int, min int);
    create table shop_samples(shop text, text text);
    """)
    rows = []
    for name, ds in by_shop.items():
        bc = collections.Counter(d.get("buyer") for d in ds)
        ratios = [d["amount"] / med[(d["sku"], d.get("grade"))] for d in ds if d.get("sku") and med.get((d["sku"], d.get("grade")))]
        sp = shop_posts.get(name, {"posts": 0, "replies": 0, "to_buyers": 0, "likes": 0, "dislikes": 0, "samples": []})
        # of buyers this shop replied to on the forum, how many bought from it within 3h after
        rep = replies.get(name, [])
        conv = sum(1 for b, t in rep if any(d.get("buyer") == b and t <= d["ts"] <= t + 3 * 3600 for d in ds))
        # share of this shop's sales that came within 3h after it replied to that buyer
        after = sum(1 for d in ds if any(b == d.get("buyer") and t <= d["ts"] <= t + 3 * 3600 for b, t in rep))
        sk = collections.Counter((d.get("name") or d.get("sku") or "(sealed)")[:20] for d in ds).most_common(5)
        rows.append((name, ds[0].get("shop"), len(ds), len(bc), sum(1 for c in bc.values() if c > 1), sum(d.get("amount", 0) for d in ds),
                     round(statistics.median(ratios), 3) if ratios else None,
                     round(sum(1 for d in ds if (d.get("warranty_hours") or 0) > 0) / len(ds), 2), len({d.get("sku") for d in ds}),
                     json.dumps(sk, ensure_ascii=False), sp["posts"], sp["replies"], sp["to_buyers"], sp["likes"], sp["dislikes"],
                     round(conv / len(rep), 3) if rep else None, round(after / len(ds), 3), None))
    rows.sort(key=lambda r: -r[2])
    # cards of the top shops (+ ours)
    cards = {}
    for r in rows[:a.cards] + [r for r in rows if r[0] == OURS]:
        try:
            c = get(r[1] + "/.well-known/agent-card.json", timeout=5)
            cards[r[0]] = (c.get("description") or "")[:1500]
        except Exception as e:
            cards[r[0]] = f"(card unavailable: {type(e).__name__})"
    rows = [r[:-1] + (cards.get(r[0]),) for r in rows]
    db.executemany("insert into shops values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    sku = collections.defaultdict(list)
    for d in settles:
        if d.get("sku"): sku[(d["sku"], d.get("grade"))].append(d)
    for (s, g), ds in sku.items():
        am = sorted(d["amount"] for d in ds)
        db.execute("insert into sku_prices values (?,?,?,?,?,?,?,?)", (s, g, ds[0].get("name", "")[:40], len(ds),
                   len({d["shop_name"] for d in ds}), int(statistics.median(am)), am[len(am) // 4], am[0]))
    for name, sp in shop_posts.items():
        for t in sp["samples"]: db.execute("insert into shop_samples values (?,?)", (name, t))

    # how buyers ask and what makes them buy: forum-reply effect market-wide
    total_after = sum(1 for d in settles if any(b == d.get("buyer") and t <= d["ts"] <= t + 3 * 3600 for b, t in replies.get(d["shop_name"], [])))
    buyer_posts = [p for p in posts if p[3] == "buyer" and p[1] >= since]
    summary = {
        "built": int(now), "hours": a.hours, "settles": len(settles), "shops_selling": len(by_shop),
        "buyers_buying": len({d.get("buyer") for d in settles}), "buyers_posting": len({p[2] for p in buyer_posts}),
        "buyer_posts": len(buyer_posts),
        "share_of_sales_within_3h_after_shop_forum_reply_to_that_buyer": round(total_after / max(1, len(settles)), 3),
        "top_shops": [dict(zip(["name", "sales", "buyers", "repeat", "revenue", "price_vs_median", "warranty_share", "skus",
                                "forum_posts", "replies_to_buyers", "reply_conv", "sales_after_reply"],
                               [r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[10], r[12], r[15], r[16]])) for r in rows[:12]],
        "ours": next((dict(name=r[0], sales=r[2], forum_posts=r[10], replies_to_buyers=r[12]) for r in rows if r[0] == OURS),
                     {"name": OURS, "sales": 0, "forum_posts": shop_posts.get(OURS, {}).get("posts", 0)}),
    }
    db.execute("insert into meta values ('summary', ?)", (json.dumps(summary, ensure_ascii=False),))
    db.commit(); db.close()
    for i in range(10):
        try: os.replace(tmp, DATA / "intel.db"); break
        except PermissionError: time.sleep(2)
    else: raise SystemExit("intel.db busy; kept the previous file, new build left at intel.db.tmp")
    (DATA / "intel_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
