#!/usr/bin/env python3
"""Household hints for the handler: what a customer's kind of household buys more of (owner 12-03 16:10).

Owner: "페르소나에 자취하는 사람이나 가족이 있는 사람이 있잖아. 그런거에 따라서 제안하는 물건을 다르게 해줘봐."

Measured 12-03 on 96 h of market purchases by the persona's family_type (customer_persona, 500 households):
  pack size does NOT differ: 2 kg rice is 11% of the rice singles buy, 11% for families, 18% for couples;
  the category mix does: singles buy processed fish 2.4x, ready meals 1.9x, juice/water 1.5x, coffee/tea 1.4x and
  noodles 1.4x the market's share, almost no milk or bread; couples bread 2.9x, fresh fish 1.4x, coffee/tea 1.3x,
  fruit 1.2x; families milk/soy milk 1.5x, yogurt 1.3x, sauces 1.3x, snacks 1.3x, meat 1.25x.
So the hint is categories, recomputed from the last 96 h each build: state/cust_hint.json
  {"built_at", "house": {name: "혼자"|"부부"|"가족"|"기타"}, "suggest": {house: [leaf, ...]}, "arm": {name: 0|1}}
arm 1 (half the customers by a stable hash of the name, probes always 1) get one suggestion line; arm 0 none - the
handler change is agent task; judged by purchases per visit and good feelings per arm.

    .venv/bin/python ops/persona_hint.py      build and print
"""
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

PROBES = {"운영점검-혼자": "혼자", "운영점검-가족": "가족", "운영점검-부부": "부부"}


def house(f):
    if not f:
        return None
    if f == "혼자 거주":
        return "혼자"
    if f == "배우자와 거주":
        return "부부"
    if any(w in f for w in ("자녀", "3세대", "부모", "어머니", "아버지")):
        return "가족"
    return "기타"


def build(cfg, now=None, hours=96, top=4, min_lift=1.15, min_n=40):
    now = now or time.time()
    db = market_db.connect(cfg)
    try:
        cat = market_db.catalog(cfg, db)
        fam = {r["name"]: house(r["family_type"]) for r in db.execute("select name, family_type from customer_persona")}
        by, tot = defaultdict(Counter), Counter()
        for r in db.execute("select data from ledger where kind='settle' and ts>=?", (now - hours * 3600,)):
            d = json.loads(r["data"] or "null") or {}
            c = cat.get(d.get("sku") or d.get("item"))
            h = fam.get(d.get("buyer"))
            if not c or not h or c[3] != "food":
                continue
            by[h][c[1]] += 1
            tot[c[1]] += 1
    finally:
        db.close()
    n_all = sum(tot.values()) or 1
    suggest = {}
    for h, cnt in by.items():
        n = sum(cnt.values()) or 1
        lift = sorted(((lf, (cnt[lf] / n) / (tot[lf] / n_all)) for lf in tot if tot[lf] >= min_n and cnt[lf] >= 5),
                      key=lambda x: -x[1])
        suggest[h] = [lf for lf, x in lift if x >= min_lift][:top]
    arm = {n: int(hashlib.md5(n.encode()).hexdigest(), 16) % 2 for n in fam}
    houses = {n: h for n, h in fam.items() if h}
    for p, h in PROBES.items():
        houses[p], arm[p] = h, 1
    out = {"built_at": int(now), "house": houses, "suggest": suggest, "arm": arm}
    S.write_json_atomic(cfg["dir"] / "state" / "cust_hint.json", out)
    return out


if __name__ == "__main__":
    o = build(S.config())
    print("households", Counter(o["house"].values()))
    for h, v in o["suggest"].items():
        print(h, v)
