#!/usr/bin/env python3
"""Does the multi-item handler (shop_a2a v17+, several checkouts in one reply) help or hurt? Real customers only.

    .venv/bin/python ops/multi_guard.py         print the verdict as JSON

A visit is one reply to one customer (offers in state/offers.jsonl with the same customer and time). It compares
visits that got several items against visits that got one, over the last 2 hours, using offers at least 15 minutes
old (the customer had time to pay). Bought = the offered unit settled for our shop.

verdict "rollback" when, with at least 15 multi visits:
  - multi visits earn less than 70% of the margin per visit of single visits AND convert 15 points worse, or
  - 3 or more units from multi visits sold below their cost (net of the 1% fee and 210 gas)
watch.py (check_multi) tells the agent to restore shop_a2a to the last version before the multi-item change.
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

WINDOW = 2 * 3600
AGE = 900


def evaluate(cfg, now=None):
    now = now or time.time()
    market_db.update(cfg)
    db = market_db.connect(cfg)
    try:
        mine = set(S.read_json(cfg["state_dir"] / "status_state.json", {}).get("my_urls") or [])
        sold = {}
        for r in db.execute("select ts, data from ledger where kind='settle' and round>=4 and ts>=?", (now - WINDOW - 3600,)):
            d = json.loads(r["data"] or "null") or {}
            if S.norm_url(d.get("shop")) in mine and d.get("unit"):
                sold[d["unit"]] = int(d.get("amount") or 0)
    finally:
        db.close()
    visits = defaultdict(list)
    for o in market_db.jsonl(cfg["dir"] / "state" / "offers.jsonl"):
        t = o.get("t") or 0
        if now - WINDOW <= t <= now - AGE and not market_db.is_probe(o.get("who")):
            visits[(o.get("who"), round(t, 1))].append(o)
    st = {"single": Counter(), "multi": Counter()}
    below = []
    for os_ in visits.values():
        kind = "multi" if len(os_) > 1 else "single"
        c = st[kind]
        c["visits"] += 1
        c["items_offered"] += len(os_)
        got = [o for o in os_ if o.get("unit") in sold]
        c["items_bought"] += len(got)
        c["bought_any"] += bool(got)
        for o in got:
            amt = sold[o["unit"]]
            m = amt - amt // 100 - 210 - int(o.get("cost") or 0)
            c["revenue"] += amt
            c["margin"] += m
            if kind == "multi" and m < 0:
                below.append({"sku": o.get("sku"), "paid": amt, "cost": o.get("cost")})
    out = {"ts": int(now)}
    for k, c in st.items():
        v = max(c["visits"], 1)
        out[k] = {**c, "conversion": round(c["bought_any"] / v, 3), "margin_per_visit": round(c["margin"] / v)}
    out["multi_below_cost"] = below
    m, s = out["multi"], out["single"]
    why = []
    if m["visits"] >= 15 and s["visits"] >= 15:
        if m["margin_per_visit"] < 0.7 * s["margin_per_visit"] and m["conversion"] < s["conversion"] - 0.15:
            why.append(f"여러 품목 방문의 방문당 이익 {m['margin_per_visit']} < 단일 {s['margin_per_visit']}의 70%, "
                       f"구매율 {m['conversion']:.0%} vs {s['conversion']:.0%}")
    if len(below) >= 3:
        why.append(f"여러 품목 주문에서 원가 아래 판매 {len(below)}건")
    out["verdict"] = "rollback" if why else ("ok" if m["visits"] >= 15 else "too_early")
    out["why"] = why
    return out


if __name__ == "__main__":
    print(json.dumps(evaluate(S.config()), ensure_ascii=False, indent=1))
