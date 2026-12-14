#!/usr/bin/env python3
"""Benchmark of the top shops against ours, computed by code every 30 min (ops/owner_desk.py tick) into benchmark.json.

Why (11-28): the agent's COPY THE WINNERS step compared card text and stock counts only, and its market_call answers
were cut at 2,000 characters. What actually separated the leaders in the 24 h ledger was repeat buyers (ddolcom 51%,
us 11%), holding the market's 15 most sold SKUs (leaders 13-14, us 9) and forum presence (6-8 posts an hour, us 2);
price was not decisive (three leaders sold at +3 to +5% over the median). This file gives the agent those numbers in
one short read, without spending model steps on a 24 h ledger.

  shops     the 5 shops with the most settles in 24 h, then us: settles, buyers, repeat-buyer share, price gap vs the
            median of the same sku and grade, how many of the market's top 15 SKUs they hold now, forum posts an hour,
            share of goods (non-food) sales and average sale price, card description start
  top15     the market's 15 most sold SKUs in 24 h with their median B price and whether we hold them
  gaps      the three biggest differences between us and the leaders' median, in plain words
"""
import json
import statistics
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

R = Path(__file__).resolve().parent.parent
MARKET = "https://market.ourolabs.ai"
SHOP_NAME = "Hermes Shop"


def get(path):
    with urllib.request.urlopen(MARKET + path, timeout=20) as r:
        return json.loads(r.read())


def ledger(seconds, now):
    from harness_check import ledger_since
    return [row for row in ledger_since(seconds, now, get) if now-seconds < row["ts"] <= now]


def forum_rows(now, fetch=None):
    """The latest 100 rows arrive oldest first. Read earlier id ranges until the full hour is covered."""
    fetch = fetch or get
    page = fetch("/api/forum?limit=100")
    rows = {p["id"]: p for p in page}
    if len(page) >= 100:
        boundary = min(rows)
        for _ in range(80):
            if boundary <= 1 or min(p["ts"] for p in rows.values()) <= now-3600:
                break
            before = max(1, boundary-101)
            page = fetch(f"/api/forum?since={before}&limit=100")
            if not page:
                raise ValueError("forum page unavailable")
            rows.update({p["id"]: p for p in page if before < p["id"] < boundary})
            boundary = before+1 if before > 1 else 1
        else:
            raise ValueError("incomplete forum hour")
    return [p for p in rows.values() if p["role"] == "shop" and now-3600 < p["ts"] <= now]


def forum_hour(now):
    return Counter(p["author"] for p in forum_rows(now))


def run(now=None):
    observed = time.time() if now is None else now
    if now is None:
        now = get("/api/restock")["now"]
    L = ledger(86400, now)
    shops = get("/api/shops")["shops"]
    byurl = {s["url"]: s for s in shops}
    byname = {s["name"]: s for s in shops}
    board = {s["name"]: s for s in get("/api/board")["shops"]}
    cat = {x["sku"]: x for x in get("/api/catalog")}
    sales = [e for e in L if e["kind"] == "settle" and (e.get("data") or {}).get("shop")]
    st = [e for e in sales if e["data"].get("sku") and e["data"].get("amount", 0) > 0]
    med = defaultdict(list)
    for e in st:
        med[(e["data"]["sku"], e["data"].get("grade"))].append(e["data"].get("amount") or 0)
    med = {k: statistics.median(v) for k, v in med.items() if len(v) >= 3}
    top15 = [s for s, _ in Counter(e["data"]["sku"] for e in st).most_common(15)]
    per = defaultdict(list)
    names = {url: s["name"] for url, s in byurl.items()}
    names.update({e["data"]["url"]: e["data"]["name"] for e in L if e.get("kind") == "join"
                  and e["data"].get("role") == "shop" and e["data"].get("url")})
    for e in sales:
        shop = e["data"]["shop"]
        per[names.get(shop, shop)].append(e)
    try:
        posts = forum_hour(now)
    except (OSError, ValueError, KeyError, TypeError):
        posts = None

    def row(name):
        all_sales = per.get(name, [])
        E = [e for e in all_sales if e["data"].get("sku") and e["data"].get("amount", 0) > 0]
        buyers = Counter(e["data"]["buyer"] for e in E if e["data"].get("buyer"))
        gaps = [e["data"]["amount"] / med[(e["data"]["sku"], e["data"].get("grade"))] - 1
                for e in E if (e["data"]["sku"], e["data"].get("grade")) in med]
        stock = (byname.get(name) or {}).get("stock") or {}
        goods = [e for e in E if cat.get(e["data"]["sku"], {}).get("kind") == "goods"]
        card = ((board.get(name) or {}).get("card") or {}).get("description") or ""
        return {"shop": name, "rank": (board.get(name) or {}).get("rank"), "settles": len(all_sales),
                "sealed": sum("sealed" in e["data"] for e in all_sales), "visible": len(E),
                "buyers": len(buyers) if buyers or not all_sales else None,
                "repeat_pct": round(100 * sum(1 for v in buyers.values() if v >= 2) / len(buyers)) if buyers else None,
                "price_gap_pct": round(100 * statistics.mean(gaps), 1) if gaps else None,
                "top15_held": sum(1 for s in top15 if stock.get(s)), "lines": len(stock), "units": sum(stock.values()),
                "forum_per_h": posts[name] if posts is not None else None,
                "goods_pct": round(100 * len(goods) / len(E)) if E else None,
                "avg_price": round(statistics.mean(e["data"]["amount"] for e in E)) if E else None,
                "card": card[:90]}

    leaders = [n for n, _ in sorted(per.items(), key=lambda kv: -len(kv[1])) if n in byname][:5]
    rows = [row(n) for n in leaders] + ([row(SHOP_NAME)] if SHOP_NAME not in leaders else [])
    us = next(r for r in rows if r["shop"] == SHOP_NAME)
    lead = [r for r in rows if r["shop"] != SHOP_NAME]

    def m(key):
        v = [r[key] for r in lead if r[key] is not None]
        return statistics.median(v) if v else None

    gaps = []
    for key, label, unit in (("repeat_pct", "다시 산 손님 비율", "%"), ("top15_held", "시장 인기 15개 중 보유", "개"),
                             ("forum_per_h", "포럼 글", "개/시간"), ("lines", "진열 종류", "종")):
        lm = m(key)
        if lm is not None and us[key] is not None and us[key] < lm:
            gaps.append({"what": label, "us": us[key], "leaders_median": lm, "unit": unit,
                         "shortfall": round((lm - us[key]) / max(lm, 1), 2)})
    gaps.sort(key=lambda g: -g["shortfall"])
    mine = (byname.get(SHOP_NAME) or {}).get("stock") or {}
    top = [{"sku": s, "name": cat.get(s, {}).get("name", "")[:24],
            "median_b": med.get((s, "B")), "we_hold": bool(mine.get(s))} for s in top15]
    ranked = sorted((s for s in board.values() if type(s.get("rank")) is int), key=lambda s: s["rank"])
    return {"at": time.strftime("%F %H:%M", time.localtime(observed)), "market_ts": now, "shops": rows,
            "board_leaders": [row(s["name"]) for s in ranked[:5]], "settles": len(sales), "visible": len(st),
            "forum_complete": posts is not None, "top15": top, "gaps": gaps[:3]}


def write(now=None):
    out = run(now)
    tmp = R / "benchmark.json.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(R / "benchmark.json")
    return out


if __name__ == "__main__":
    print(json.dumps(write(), ensure_ascii=False, indent=1))
