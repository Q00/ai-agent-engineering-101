#!/usr/bin/env python3
"""Does the multi-item handler (shop_a2a v17+, several checkouts in one reply) help or hurt? Real customers only.

    .venv/bin/python ops/multi_guard.py         print the verdict as JSON

A visit is one reply to one customer (offers in state/offers.jsonl with the same customer and time). It compares
visits that got several items against visits that got one, over the last 4 hours, using offers at least 15 minutes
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

WINDOW = 4 * 3600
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
    out["suggest"] = suggest_arms(visits, sold)
    out["member"] = suggest_arms(visits, sold, field="mem_arm", min_off=40, min_all=60)
    return out


def suggest_arms(visits, sold, field="sug_arm", min_off=60, min_all=100):
    """The add-on suggestion A/B (params.suggest): arm 1 gets one line '함께 많이 사세요: …', arm 0 does not.
    Per arm ('visits' here are customers in the window): units bought, margin, and how often a suggested SKU was bought.
    verdict: 'off' when arm 1 earns less per visit by 10%+ with 60+ visits per arm, 'all' when it earns 10%+ more
    with 100+ visits per arm, else 'wait'. ops/watch.py check_multi applies it to params.suggest."""
    # per customer, not per reply: a customer who takes the suggestion asks again and gets it in a later reply
    arms = {0: Counter(), 1: Counter()}
    per = defaultdict(list)
    for (who, _t), os_ in visits.items():
        per[who].extend(os_)
    for who, os_ in per.items():
        a = next((o.get(field) for o in os_ if o.get(field) in (0, 1)), None)
        if a is None:
            continue
        c = arms[a]
        c["visits"] += 1
        sugs = {o.get("sug") for o in os_ if o.get("sug")}
        c["suggested"] += bool(sugs)
        seen = set()
        for o in os_:
            if o.get("unit") in sold and o["unit"] not in seen:
                seen.add(o["unit"])
                amt = sold[o["unit"]]
                c["bought"] += 1
                c["margin"] += amt - amt // 100 - 210 - int(o.get("cost") or 0)
                c["sug_bought"] += o.get("sku") in sugs
    out = {}
    for a, c in arms.items():
        v = max(c["visits"], 1)
        out[f"arm{a}"] = {"visits": 0, "bought": 0, "margin": 0, "suggested": 0, "sug_bought": 0, **c, "units_per_visit": round(c["bought"] / v, 3), "margin_per_visit": round(c["margin"] / v)}
    a0, a1 = out["arm0"], out["arm1"]
    n = min(a0.get("visits", 0), a1.get("visits", 0))
    if n >= min_off and a1["margin_per_visit"] < 0.9 * a0["margin_per_visit"]:
        out["verdict"] = "off"
    elif n >= min_all and a1["margin_per_visit"] > 1.1 * a0["margin_per_visit"]:
        out["verdict"] = "all"
    else:
        out["verdict"] = "wait"
    return out


if __name__ == "__main__":
    print(json.dumps(evaluate(S.config()), ensure_ascii=False, indent=1))
