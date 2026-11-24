#!/usr/bin/env python3
"""The Round 4 market, kept locally: every public ledger entry of the round, snapshots of the shops' stock and of the
village, and the numbers we decide by. Read-only toward the market (public GETs only).

    python ops/market_db.py update        read what is new (watch.py does this every minute)
    python ops/market_db.py metrics       print the numbers as JSON

Where the numbers come from:
  ledger      GET /api/ledger?after=<seq>: settle (deals), supply (lots), expire, broken, join ... of every shop
  shops       GET /api/shops every 5 minutes: each shop's stock by SKU (what a customer sees as its stock count)
  village     GET /api/village every 5 minutes: time of day, weather, market day, payday, households wanting to come
  our state   state/offers.jsonl (our offers, with the price arm), state/requests.jsonl (asked, not stocked),
              state/cap.json (the agent's stock target)
The probe customer of watch.py ("운영점검") is left out of every count.

The database lives outside the agent's folder (the operator's state directory), so the agent's tools cannot change
what the operator reads: ~/.local/state/r4-ops/<folder>-<hash>/market.db
"""
import json
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status as S  # noqa: E402

PROBE = "운영점검"
SNAP_EVERY = 300
HOUR = 3600


def db_path(cfg):
    return cfg["state_dir"] / "market.db"


def connect(cfg):
    db = sqlite3.connect(db_path(cfg), timeout=30)
    db.row_factory = sqlite3.Row
    db.executescript("""
    pragma journal_mode=wal;
    create table if not exists ledger(seq integer primary key, ts real, kind text, round int, data text);
    create index if not exists ledger_kind_ts on ledger(kind, ts);
    create table if not exists shops(ts real, name text, url text, stock text);
    create index if not exists shops_ts on shops(ts);
    create table if not exists village(ts real primary key, data text);
    create table if not exists meta(k text primary key, v text);
    """)
    return db


def meta(db, k, v=None):
    if v is None:
        r = db.execute("select v from meta where k=?", (k,)).fetchone()
        return r["v"] if r else None
    db.execute("insert or replace into meta values(?,?)", (k, str(v)))


def first_round_seq(cfg):
    """Walk back from the newest entries to where Round 4 starts (the ledger holds every round)."""
    _, rows, _ = S.fetch(f"{cfg['market']}/api/ledger?after=-500", timeout=30)
    if not isinstance(rows, list) or not rows:
        return None
    for _ in range(400):
        if rows[0].get("round", 4) < 4:
            break
        first = rows[0]["seq"]
        if first <= 1:
            return 0
        _, prev, _ = S.fetch(f"{cfg['market']}/api/ledger?after={max(0, first - 501)}", timeout=30)
        prev = [r for r in prev or [] if r["seq"] < first] if isinstance(prev, list) else []
        if not prev:
            break
        rows = prev
    r4 = [r for r in rows if r.get("round", 4) >= 4]
    return (r4[0]["seq"] - 1) if r4 else rows[-1]["seq"]


def update(cfg, pages=40):
    """Read the ledger forward from the saved cursor, and take the 5-minute snapshots. Returns rows added."""
    db = connect(cfg)
    added = 0
    try:
        after = meta(db, "seq")
        after = int(after) if after is not None else first_round_seq(cfg)
        if after is None:
            return 0
        for _ in range(pages):
            _, rows, err = S.fetch(f"{cfg['market']}/api/ledger?after={after}", timeout=30)
            if not isinstance(rows, list) or not rows:
                break
            db.executemany("insert or ignore into ledger values(?,?,?,?,?)",
                           [(r["seq"], r.get("ts"), r.get("kind"), r.get("round"), json.dumps(r.get("data"), ensure_ascii=False))
                            for r in rows])
            added += len(rows)
            after = rows[-1]["seq"]
            meta(db, "seq", after)
            db.commit()
            if len(rows) < 500:
                break
        now = time.time()
        if now - float(meta(db, "snap") or 0) >= SNAP_EVERY:
            _, shops, _ = S.fetch(f"{cfg['market']}/api/shops", timeout=30)
            if isinstance(shops, dict):
                db.executemany("insert into shops values(?,?,?,?)",
                               [(now, s.get("name"), S.norm_url(s.get("url")), json.dumps(s.get("stock") or {}))
                                for s in shops.get("shops") or []])
            _, vil, _ = S.fetch(f"{cfg['market']}/api/village", timeout=30)
            if isinstance(vil, dict) and vil:
                vil = {k: v for k, v in vil.items() if k != "in_town"} | {"in_town": len(vil.get("in_town") or [])}
                db.execute("insert or replace into village values(?,?)", (now, json.dumps(vil, ensure_ascii=False)))
            meta(db, "snap", now)
            db.commit()
    finally:
        db.close()
    return added


def jsonl(path):
    out = []
    try:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def metrics(cfg, hours=24):
    """The numbers we decide by, for the dashboard (app/status.json "metrics") and the analyst."""
    db = connect(cfg)
    now = time.time()
    since = now - hours * HOUR
    try:
        rows = [(r["seq"], r["ts"], r["kind"], json.loads(r["data"] or "null") or {})
                for r in db.execute("select * from ledger where ts>=? and round>=4 order by seq", (now - 72 * HOUR,))]
        names = {}
        for r in db.execute("select name, url from shops where ts=(select max(ts) from shops)"):
            names[r["url"]] = r["name"]
        latest_stock = {r["name"]: json.loads(r["stock"]) for r in
                        db.execute("select name, stock from shops where ts=(select max(ts) from shops)")}
        vil = db.execute("select data from village order by ts desc limit 1").fetchone()
        vil = json.loads(vil["data"]) if vil else {}
    finally:
        db.close()
    me = cfg["name"]
    my_urls = set((S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or []))
    for url, n in names.items():
        if n == me:
            my_urls.add(url)

    def shop_of(d):
        u = S.norm_url(d.get("shop"))
        return me if u in my_urls else names.get(u) or (u.split("//")[-1].split(".")[0] if u else "?")

    unit_cost, cost_known = {}, {}
    hourly = defaultdict(lambda: {"market": 0, "ours": 0, "market_amount": 0, "our_amount": 0})
    by_shop = defaultdict(lambda: {"deals_3h": 0, "amount_3h": 0, "deals_24h": 0, "amount_24h": 0})
    sku_sold = Counter()
    our_units_sold = {}
    expired_cost_6h = 0
    sold_cost = {"1h": 0, "6h": 0}
    gain = {"1h": 0, "24h": 0}
    for seq, ts, kind, d in rows:
        if kind == "supply" and d.get("shop") == me:
            per = int(d.get("total") or 0) // max(1, int(d.get("qty") or 1))
            for u in d.get("units") or []:
                unit_cost[u] = per
        elif kind == "expire" and d.get("shop") == me and ts >= now - 6 * HOUR:
            expired_cost_6h += int(d.get("cost") or 0)
        elif kind == "settle" and ts >= since:
            who, amt = shop_of(d), int(d.get("amount") or 0)
            h = S.datetime.fromtimestamp(ts, S.KST).strftime("%m-%d %H시")
            hourly[h]["market"] += 1
            hourly[h]["market_amount"] += amt
            b = by_shop[who]
            b["deals_24h"] += 1
            b["amount_24h"] += amt
            if ts >= now - 3 * HOUR:
                b["deals_3h"] += 1
                b["amount_3h"] += amt
                sku_sold[d.get("sku") or d.get("item")] += 1
            if who == me:
                hourly[h]["ours"] += 1
                hourly[h]["our_amount"] += amt
                c = unit_cost.get(d.get("unit"))
                fee = int(d.get("shop_fee") or 0)
                our_units_sold[d.get("unit")] = (ts, amt, fee, c, d.get("buyer"))
                if c is not None:
                    g = amt - fee - c
                    gain["24h"] += g
                    if ts >= now - HOUR:
                        gain["1h"] += g
                        sold_cost["1h"] += c
                    if ts >= now - 6 * HOUR:
                        sold_cost["6h"] += c
    # our offers and how they ended, by price arm
    offers = [o for o in jsonl(cfg["dir"] / "state" / "offers.jsonl") if o.get("who") != PROBE and o.get("t", 0) >= since]
    arms = defaultdict(lambda: {"offers": 0, "sold": 0, "gain": 0})
    offered_units = set()
    for o in offers:
        a = arms[str(o.get("arm", "?"))]
        a["offers"] += 1
        if o.get("unit") in our_units_sold and o.get("unit") not in offered_units:
            ts, amt, fee, c, buyer = our_units_sold[o["unit"]]
            a["sold"] += 1
            a["gain"] += amt - fee - (c if c is not None else int(o.get("cost") or 0))
        offered_units.add(o.get("unit"))
    for a in arms.values():
        a["conversion"] = round(a["sold"] / a["offers"], 3) if a["offers"] else None
        a["gain_per_offer"] = round(a["gain"] / a["offers"]) if a["offers"] else None
    offers_1h = sum(1 for o in offers if o.get("t", 0) >= now - HOUR)
    sold_1h = sum(1 for u, v in our_units_sold.items() if v[0] >= now - HOUR)
    reqs = [q for q in jsonl(cfg["dir"] / "state" / "requests.jsonl") if q.get("who") != PROBE and q.get("t", 0) >= now - 3 * HOUR]
    req_skus = Counter()
    for q in reqs:
        for s in set(q.get("skus") or []) | set(re.findall(r"\bG[0-9a-f]{8}\b", str(q.get("text", "")))):
            req_skus[s] += 1
    cap = S.read_json(cfg["dir"] / "state" / "cap.json", {})
    my_stock = latest_stock.get(me, {})
    held_cost = sum(c for u, c in unit_cost.items() if u not in our_units_sold)
    total_3h = sum(b["deals_3h"] for b in by_shop.values())
    comp = sorted(({"shop": k, **v, "stock_units": sum((latest_stock.get(k) or {}).values())} for k, v in by_shop.items()),
                  key=lambda x: -x["deals_3h"])[:10]
    return {
        "at": int(now),
        "hourly": [{"hour": h, **v} for h, v in sorted(hourly.items())][-24:],
        "share_3h": round(by_shop[me]["deals_3h"] / total_3h, 3) if total_3h else None,
        "market_deals_3h": total_3h,
        "ours": {"deals_1h": sold_1h, "offers_1h": offers_1h,
                 "conversion_1h": round(sold_1h / offers_1h, 3) if offers_1h else None,
                 "gain_1h": gain["1h"], "gain_24h": gain["24h"], "sold_cost_1h": sold_cost["1h"],
                 "stock_units": sum(my_stock.values()), "stock_skus": len(my_stock),
                 "stock_cost_est": held_cost, "target": cap.get("target"), "cap": cap.get("cap"),
                 "expired_cost_6h": expired_cost_6h,
                 "spoilage_6h": round(expired_cost_6h / sold_cost["6h"], 3) if sold_cost["6h"] else None},
        "arms": dict(arms),
        "unserved_3h": len(reqs),
        "unserved_top": req_skus.most_common(8),
        "selling_3h": sku_sold.most_common(10),
        "competitors": comp,
        "village": vil,
    }


def main():
    cfg = S.config()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "metrics"
    if cmd == "update":
        print(update(cfg), "rows")
    else:
        update(cfg)
        print(json.dumps(metrics(cfg), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
