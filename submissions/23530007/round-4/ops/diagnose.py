#!/usr/bin/env python3
"""The investigations that found every problem on 11-24/25, as code: what the auditor (ops/brain.py) reads each hour.

    python ops/diagnose.py          print the whole picture as JSON

Sections (public ledger and shop list kept by ops/market_db.py, plus our own state/ and logs):
  share       the last 60 minutes and 3 hours: market deals, ours, each top shop
  shelves     units on each shop's shelf now (customers see this before choosing) and our unit target
  gaps        what other shops sold in 3 h, by SKU, against what we hold and ask: the units we could have sold
  quality     grade mix of our sales against the leading rival's; units expired in 6 h
  funnel      our offers in the last hour, how many sold, what became of the rest (bought elsewhere, nothing)
  restocks    the last 3 restock results the agent saw (lots, units, what was skipped and why)
  health      the handler probe, the wallet check, the model level, LLM spend today
"""
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

PROBE = market_db.is_probe


def picture(cfg):
    market_db.update(cfg)
    now = time.time()
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        names = {}
        for r in db.execute("select data from ledger where kind='join'"):
            d = json.loads(r["data"] or "null") or {}
            if d.get("role") == "shop" and d.get("url"):
                names[S.norm_url(d["url"])] = d.get("name")
        settles = [(r["ts"], json.loads(r["data"] or "null") or {})
                   for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - 3 * 3600,))]
        expired = [json.loads(r["data"] or "null") or {}
                   for r in db.execute("select data from ledger where kind='expire' and round>=4 and ts>=?", (now - 6 * 3600,))]
        shelf_now = {r["name"]: json.loads(r["stock"] or "{}")
                     for r in db.execute("select name, stock from shops where ts=(select max(ts) from shops)")}
    finally:
        db.close()
    me = cfg["name"]
    mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
    who = lambda d: me if S.norm_url(d.get("shop")) in mine else (names.get(S.norm_url(d.get("shop"))) or "?")
    sku_of = lambda d: d.get("sku") or d.get("item")
    lp = lambda s: (cat.get(s) or (None, None, 0))[2] or 0

    def share(since):
        c = Counter(who(d) for ts, d in settles if ts >= since)
        n = sum(c.values())
        return {"market": n, "ours": c[me], "share": round(c[me] / n, 3) if n else None, "top": c.most_common(5)}

    units = {k: sum(v.values()) for k, v in shelf_now.items()}
    params = S.read_json(OPS / "params.json", {})
    sh = params.get("shelf") or {}
    rivals = sorted((v for k, v in units.items() if k != me), reverse=True)
    target = min(int(sh.get("max_units", 320)), max(int(sh.get("min_units", 160)), int(float(sh.get("rival_ratio", 0.6)) * (rivals[0] if rivals else 0))))

    held = shelf_now.get(me, {})
    asks = defaultdict(list)
    offers = [o for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl") if not PROBE(o.get("who"))]
    for o in offers:
        if o.get("t", 0) >= now - 3 * 3600 and o.get("list"):
            asks[o.get("sku")].append(o["price"] / o["list"])
    rival_sales = defaultdict(lambda: {"n": 0, "share": []})
    for ts, d in settles:
        if who(d) != me:
            x = rival_sales[sku_of(d)]
            x["n"] += 1
            if lp(sku_of(d)) and d.get("amount"):
                x["share"].append(int(d["amount"]) / lp(sku_of(d)))
    gap_rows, missed = [], 0
    for s, x in sorted(rival_sales.items(), key=lambda kv: -kv[1]["n"]):
        h = int(held.get(s, 0))
        if h == 0:
            missed += x["n"]
        if len(gap_rows) < 12:
            a = asks.get(s) or []
            gap_rows.append({"sku": s, "name": (cat.get(s) or ("?",))[0][:24], "group": (cat.get(s) or (None, "?"))[1],
                             "rival_sold_3h": x["n"], "rival_price": round(sum(x["share"]) / len(x["share"]), 2) if x["share"] else None,
                             "we_hold": h, "our_offers_3h": len(a), "our_ask": round(sum(a) / len(a), 2) if a else None})
    lead = next((n for n, _ in share(now - 3 * 3600)["top"] if n != me), None)
    gmix = lambda name: dict(Counter(d.get("grade") for ts, d in settles if who(d) == name))

    sold_units = {d.get("unit") for ts, d in settles if who(d) == me}
    recent = [o for o in offers if o.get("t", 0) >= now - 3600]
    by_buyer = defaultdict(list)
    for ts, d in settles:
        by_buyer[d.get("buyer")].append((ts, who(d)))
    fate = Counter()
    for o in recent:
        if o.get("unit") in sold_units:
            fate["bought_from_us"] += 1
        elif any(w != me and o["t"] <= ts <= o["t"] + 900 for ts, w in by_buyer.get(o.get("who"), [])):
            fate["bought_elsewhere"] += 1
        else:
            fate["nothing_yet"] += 1

    restocks = []
    try:
        lines = (cfg["dir"] / "logs" / "react.jsonl").read_text(encoding="utf-8").splitlines()[-400:]
        for line in reversed(lines):
            r = json.loads(line)
            if r.get("action") == "restock" and '"bought"' in str(r.get("observation")):
                restocks.append({"ts": r.get("ts"), "result": str(r.get("observation"))[:600]})
                if len(restocks) >= 3:
                    break
    except (OSError, ValueError):
        pass

    ws = S.read_json(cfg["state_dir"] / "watch_state.json", {})
    m = market_db.metrics(cfg)
    return {
        "now_kst": S.now_kst().strftime("%m-%d %H:%M"),
        "share": {"last_60_min": share(now - 3600), "last_3_h": share(now - 3 * 3600)},
        "shelves": {"ours": units.get(me), "target": target, "top": sorted(units.items(), key=lambda x: -x[1])[:6]},
        "gaps": {"rival_units_sold_3h": sum(x["n"] for x in rival_sales.values()), "of_skus_we_did_not_hold": missed, "top": gap_rows},
        "quality": {"our_sales_grades_3h": gmix(me), "leading_rival": lead, "rival_sales_grades_3h": gmix(lead) if lead else None,
                    "expired_units_6h": sum(len(d.get("units") or []) for d in expired if d.get("shop") == me),
                    "expired_cost_6h": sum(int(d.get("cost") or 0) for d in expired if d.get("shop") == me)},
        "funnel": {"offers_1h": len(recent), **fate, "conversion_by_price_6h": m.get("conversion_by_price_6h")},
        "money": {k: (m.get("ours") or {}).get(k) for k in ("gain_1h", "gain_24h", "gas_24h", "gain_after_gas_24h", "stock_cost_est",
                                                             "target", "buyers", "repeat_buyers")},
        "restocks": restocks,
        "health": {"probe": (ws.get("probe") or {}).get("last"), "wallet_check": m.get("wallet_check"),
                   "model": S.read_json(cfg["state_dir"] / "escalation.json", {}).get("level")},
        "params": params,
    }


if __name__ == "__main__":
    print(json.dumps(picture(S.config()), ensure_ascii=False, indent=1, default=str))
