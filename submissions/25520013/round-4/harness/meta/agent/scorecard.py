#!/usr/bin/env python3
"""Scorecard for lee-sungsoo from the public ledger (read-only GETs), the labpc port of the bot's scorecard.py.

  python3 scorecard.py [hours=3]        prints one JSON object

Keeps the last 76 h of ledger events in cache/ledger_tail.jsonl and fetches only what is new (about 400 events an
hour, 500 per page). On the first run it finds the starting point by bisection instead of reading from seq 0.
"""

from bisect import bisect_left, bisect_right
import collections
import fcntl
import json
import math
import os
from pathlib import Path
import sys
import time
import urllib.request

import item_economics
import policy_store
import sealed_ledger

MARKET = "https://market.ourolabs.ai"
NAME = "lee-sungsoo"
OURS_URL = "<shop-public-url>"
A = os.path.dirname(os.path.abspath(__file__))
CACHE = A + "/cache/ledger_tail.jsonl"
KEEP_H = 76
DAY = 24 * 3600
SLIM = (
    "order",
    "buyer",
    "shop",
    "sku",
    "name",
    "grade",
    "amount",
    "sealed",
    "hours_after_sale",
    "qty",
    "total",
    "units",
    "skus",
    "cost",
    "unit",
    "tx_hash",
    "url",
    "pubkey",
    "role",
    "customer",
)


def get(path):
    req = urllib.request.Request(
        MARKET + path, headers={"User-Agent": "r4-meta-agent/1.0"}
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def slim(e):
    return {
        "seq": e["seq"],
        "ts": e["ts"],
        "kind": e["kind"],
        "data": {k: v for k, v in e.get("data", {}).items() if k in SLIM},
    }


def sync(now):
    """Serialize the existing ledger cache shared by the scheduled reports and observations."""
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    with open(CACHE + ".lock", "a") as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        return _sync(now)


def _sync(now):
    """Returns the cached events of the last KEEP_H hours, after appending what is new."""
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    ev = [json.loads(l) for l in open(CACHE)] if os.path.exists(CACHE) else []
    keep = now - KEEP_H * 3600
    if ev and ev[0]["ts"] <= keep + 3600 <= ev[-1]["ts"]:
        after = ev[-1]["seq"]
    else:  # empty or stale cache: bisect for the first event newer than `keep`
        ev = []
        lo, hi = 0, 1
        while get(f"/api/ledger?after={hi}"):
            lo, hi = hi, hi * 2
            time.sleep(0.2)
        while hi - lo > 400:
            mid = (lo + hi) // 2
            page = get(f"/api/ledger?after={mid}")
            if page and page[0]["ts"] < keep:
                lo = mid
            else:
                hi = mid
            time.sleep(0.2)
        after = lo
    for _ in range(60):
        page = get(f"/api/ledger?after={after}")
        ev += [slim(e) for e in page if e.get("round", 4) == 4]
        if page:
            after = page[-1]["seq"]
        if len(page) < 500:
            break
        time.sleep(0.3)
    else:
        raise RuntimeError("ledger page limit reached before the head")
    ev = [e for e in ev if e["ts"] >= keep]
    tmp = CACHE + ".tmp"
    with open(tmp, "w") as f:
        for e in ev:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    os.replace(tmp, CACHE)
    return ev


def window(ev, t0, t1, names):
    """Counts for events with t0 <= ts < t1."""
    ours = lambda e: (
        OURS_URL in str(e["data"].get("shop")) or e["data"].get("shop") == NAME
    )
    shop = lambda e: names.get(
        str(e["data"].get("shop", "")).rstrip("/"), str(e["data"].get("shop", ""))
    )
    w = [e for e in ev if t0 <= e["ts"] < t1]
    st = [e for e in w if e["kind"] == "settle"]
    mine = [e for e in st if ours(e)]
    sup = [e for e in w if e["kind"] == "supply" and ours(e)]
    exp = [e for e in w if e["kind"] == "expire" and ours(e)]
    n, k = len(st), len(mine)
    p = k / n if n else 0
    sku = collections.Counter(e["data"].get("sku") for e in st if e["data"].get("sku"))
    my_sku = collections.Counter(
        e["data"].get("sku") for e in mine if e["data"].get("sku")
    )
    name = {
        e["data"]["sku"]: (e["data"].get("name") or "")[:30]
        for e in st
        if e["data"].get("sku")
    }
    return {
        "from": int(t0),
        "to": int(t1),
        "market_sales": n,
        "our_sales": k,
        "our_sealed": sum(1 for e in mine if "sealed" in e["data"]),
        "share": round(p, 4),
        "share_se": round(math.sqrt(p * (1 - p) / n), 4) if n else None,
        "our_revenue": (
            None if any(e["data"].get("amount") is None for e in mine)
            else sum(e["data"]["amount"] for e in mine)
        ),
        "our_revenue_unsealed": sum(e["data"].get("amount") or 0 for e in mine
                                    if "sealed" not in e["data"]),
        "our_buys": {
            "supplies": len(sup),
            "units": sum(e["data"].get("qty") or 0 for e in sup),
            "total": sum(e["data"].get("total") or 0 for e in sup),
        },
        "our_expired": {
            "n": len(exp),
            "cost": sum(e["data"].get("cost") or 0 for e in exp),
        },
        "our_broken": sum(1 for e in w if e["kind"] == "broken" and ours(e)),
        "top_sellers": collections.Counter(shop(e) for e in st).most_common(6),
        "sku": [
            {"sku": s, "name": name.get(s), "market": c, "ours": my_sku.get(s, 0)}
            for s, c in sku.most_common(12)
        ],
        "hourly": [
            [
                sum(1 for e in mine if t1 - (h + 1) * 3600 <= e["ts"] < t1 - h * 3600),
                sum(1 for e in st if t1 - (h + 1) * 3600 <= e["ts"] < t1 - h * 3600),
            ]
            for h in range(int((t1 - t0) // 3600))
        ][::-1],
    }


def decision_windows(events, deploys, now, coverage_start, book=()):
    """Public-ledger outcomes for exact 24 h windows around a restart."""
    rows = sorted({e["seq"]: e for e in events}.values(), key=lambda e: e["ts"])
    outcomes = {}
    for dep in deploys:
        start = dep.get("restarted_at") or dep.get("ts")
        if not start or start - DAY < coverage_start or start + DAY > now:
            continue
        sku_scope = (dep.get("scope") or {}).get("decision_skus")
        windows = []
        for lo, hi in ((start - DAY, start), (start, start + DAY)):
            entries = [e for e in rows if lo <= e["ts"] < hi]
            sales = [e for e in entries if e["kind"] == "settle"]
            own = item_economics.cash_summary(
                ((e["kind"], e["ts"], e["data"]) for e in entries), {}
            ).get(NAME, {"score": 0, "sales": 0})
            total = len(sales)
            share = own["sales"] / total if total else None
            window = {
                "cash_sales_24h": own["score"],
                "share": share,
                "se": math.sqrt(share * (1 - share) / total) if total else None,
                "ours": own["sales"],
                "total": total,
            }
            if sku_scope:
                product_rows = item_economics.measure(
                    entries, hi, coverage_start, book, (), None, {}, (), product_skus=sku_scope,
                )["products"]
                window["products"] = {
                    row["sku"]: {key: row[key] for key in ("own_sales", "demand", "matched", "margin", "cash_per_h")}
                    for row in product_rows
                }
            windows.append(window)
        outcomes[str(start)] = windows
    return outcomes


def adjacent_windows(events, deploys, now, book=(), public=()):
    """Observe consecutive actual release intervals when 24 h is interrupted."""
    ledger = sorted({e["seq"]: e for e in events}.values(), key=lambda row: row["ts"])
    if not ledger:
        return []
    changes = []
    for dep in deploys:
        start = dep.get("restarted_at") or dep.get("ts")
        if start and dep.get("status") in {"watch", "kept", "rolled_back"}:
            changes.append((start, dep["version"], False))
            rollback = dep.get("rolled_back_at")
            if rollback and rollback > start:
                changes.append((rollback, dep["version"], True))
    changes = sorted(set(changes))
    eligible_until = min(now, ledger[-1]["ts"])
    own = [e for e in ledger if e["kind"] in ("supply", "settle") and sealed_ledger.is_ours(e["data"])]
    timestamps = [e["ts"] for e in own]
    def balance_series(source):
        balances = sorted((r for r in source if isinstance(r.get("balance"), (int, float)) and "ts" in r),
                          key=lambda row: row["ts"])
        return [r["ts"] for r in balances], balances

    book_series = balance_series(book)
    public_series = balance_series(public)

    def cash_point(stamp, series):
        times, balances = series
        index = bisect_right(times, stamp) - 1
        if index >= 0 and stamp - times[index] <= 1200:
            return balances[index]
        return {}

    def summarize(lo, hi, first, last, cash_source):
        entries = own[bisect_left(timestamps, lo):bisect_left(timestamps, hi)]
        purchases = [e["data"] for e in entries if e["kind"] == "supply"]
        return dict(start=lo, end=hi, seconds=hi-lo,
                    sales=len(entries)-len(purchases),
                    buy_units=sum(e.get("qty") or len(e.get("units") or ()) for e in purchases),
                    buy_total=sum(e.get("total") or 0 for e in purchases)
                              if all(isinstance(e.get("total"), (int, float)) for e in purchases) else None,
                    cash_change=round(last["balance"]-first["balance"], 2)
                                if first and last and first["ts"] < last["ts"] else None,
                    cash_source=cash_source, cash_start_at=first.get("ts"), cash_end_at=last.get("ts"))

    output = []
    for previous, current, following in zip(changes, changes[1:], changes[2:]):
        lo, start, end = previous[0], current[0], following[0]
        if current[2] or previous[2] or not ledger[0]["ts"] <= lo < start < end <= eligible_until:
            continue
        if end - start >= DAY:
            continue
        bounds = (lo, start, end)
        points = [cash_point(at, book_series) for at in bounds]
        cash_source = "book"
        if not all(points) or len({row["ts"] for row in points}) < 3:
            published = [cash_point(at, public_series) for at in bounds]
            if all(published) and len({row["ts"] for row in published}) == 3:
                points, cash_source = published, "public"
        output.append(dict(version=current[1], previous=previous[1], following=following[1],
                           following_is_rollback=following[2],
                           before=summarize(lo, start, *points[:2], cash_source),
                           after=summarize(start, end, *points[1:], cash_source)))
    return output


def public_cash_history(path, since):
    balances = []
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if row["ts"] >= since:
                    balances.append(dict(ts=row["ts"], balance=(row.get("data", {}).get(NAME) or {}).get("credits")))
    except FileNotFoundError:
        pass
    return balances


def main(hours=3.0, book=(), stock=(), stock_at=None):
    now = int(time.time())
    ev = sealed_ledger.hydrate_rows(sync(now), Path(A).parents[1] / "agent")
    names = {}
    try:
        names = {
            (s.get("url") or "").rstrip("/"): s.get("name")
            for s in get("/api/shops").get("shops", [])
        }
    except Exception:
        pass
    cur = window(ev, now - hours * 3600, now, names)
    prev = window(ev, now - 2 * hours * 3600, now - hours * 3600, names)
    d = cur["share"] - prev["share"]
    se = math.sqrt((cur["share_se"] or 0) ** 2 + (prev["share_se"] or 0) ** 2)
    out = {
        "ts": int(now),
        "hours": hours,
        "ledger_head": ev[-1]["seq"] if ev else None,
        "ledger_from": int(now) - KEEP_H * 3600,
        "cached_events": len(ev),
        "window": cur,
        "previous": prev,
        "share_change": round(d, 4),
        "share_change_se": round(se, 4),
        "share_change_z": round(d / se, 2) if se else None,
    }
    top = []
    try:
        b = get("/api/board").get("shops", [])
        top = [s["name"] for s in b[:5] if s.get("name")]
        i = next((i for i, s in enumerate(b) if s.get("name") == NAME), None)
        out["board"] = {
            "rank": b[i].get("rank", i + 1) if i is not None else None,
            "n": len(b),
            "around": [(s.get("rank", j + 1), s.get("name")) for j, s in enumerate(b)][
                max(0, (i or 0) - 3) : (i or 0) + 4
            ],
        }
    except Exception as e:
        out["board"] = {"error": str(e)[:100]}
    try:
        out["economics"] = item_economics.measure(
            ev, now, now - KEEP_H * 3600, book, stock, stock_at, names, top
        )
    except (KeyError, TypeError, ValueError) as exc:
        out["economics_error"] = f"{type(exc).__name__}: {str(exc)[:150]}"
    try:
        with open(os.path.join(A, "..", "deploys.json")) as stream:
            deploys = json.load(stream)
    except FileNotFoundError:
        deploys = []
    deploys.extend(entry for entry in policy_store.history(Path(A).parent)
                   if entry.get("status") in ("watch", "kept", "rolled_back"))
    # Require a cached event at or before the baseline start as evidence of coverage.
    if ev:
        out["decision_windows"] = decision_windows(ev, deploys, now, min(e["ts"] for e in ev), book)
        rank_log = Path(A).parents[2] / "r4-rank" / "balances.jsonl"
        public = public_cash_history(rank_log, min(e["ts"] for e in ev) - 1200)
        out["adjacent_windows"] = adjacent_windows(ev, deploys, now, book, public)
    return out


if __name__ == "__main__":
    print(
        json.dumps(
            main(float(sys.argv[1]) if len(sys.argv) > 1 else 3.0), ensure_ascii=False
        )
    )
