#!/usr/bin/env python3
"""Baskets, quantity requests, and where the market's margin is. Read-only, from the cached ledger and our logs.
    python analysis/baskets.py <cache folder>   (the folder analysis/standing.py --cache fills: ledger.json, and
    ledger-tail-now.json with the rows fetched since)
"""
import collections
import json
import os
import re
import statistics as st
import sys
import time

SKEW = 395
R4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
S = os.path.dirname(os.path.abspath(sys.argv[1].rstrip("/")))   # argv[1]: the cache folder of analysis/standing.py --cache
ME = "jiseokkk"
L = [e for e in json.load(open(S + "/cache/ledger.json")) + json.load(open(S + "/cache/ledger-tail-now.json")) if e.get("round") == 4]
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda u: url2name.get((u or "").rstrip("/"), "?")
t_end = L[-1]["ts"]
settles = [(e["ts"], shop_of(e["data"]["shop"]), e["data"]) for e in L if e["kind"] == "settle" and not e["data"].get("sealed")]

# ---------- A. baskets: one customer's purchases at one shop within 10 minutes
H = 72 * 3600
bk = collections.defaultdict(list)
for t, s, d in sorted(settles, key=lambda x: x[0]):
    if t < t_end - H or not d.get("buyer"):
        continue
    k = (d["buyer"], s)
    if bk[k] and t - bk[k][-1][-1][0] < 600:
        bk[k][-1].append((t, d))
    else:
        bk[k].append([(t, d)])
per = collections.defaultdict(list)
for (b, s), baskets in bk.items():
    for x in baskets:
        per[s].append(x)
print("== A. baskets in the last 72 h (same customer, same shop, purchases under 10 minutes apart)")
print("   shop | baskets | items per basket | baskets with 2+ items | of those: same product twice | credits per basket")
top = sorted(per.items(), key=lambda kv: -len(kv[1]))[:12]
if ME not in [s for s, _ in top]:
    top.append((ME, per[ME]))
for s, v in top:
    multi = [x for x in v if len(x) > 1]
    same = [x for x in multi if len({d.get("sku") or d.get("item") for _, d in x}) < len(x)]
    print(f"   {s[:22]:<22} {len(v):>5} | {sum(len(x) for x in v) / len(v):.2f} | {len(multi):>4} ({100 * len(multi) / len(v):.0f}%) | {len(same):>3} | "
          f"{sum(d['amount'] for x in v for _, d in x) / len(v):>7,.0f}")
allb = [x for v in per.values() for x in v]
multi = [x for x in allb if len(x) > 1]
print(f"   whole market: {len(allb)} baskets, {100 * len(multi) / len(allb):.0f}% with 2+ items, {sum(len(x) for x in allb) / len(allb):.2f} items per basket")
# price of the second identical item against the first, per shop (is anyone giving a quantity price?)
drop = collections.defaultdict(list)
for s, v in per.items():
    for x in v:
        by = collections.defaultdict(list)
        for t, d in x:
            by[(d.get("sku") or d.get("item"), d.get("grade"))].append(d["amount"])
        for k, a in by.items():
            if len(a) > 1:
                drop[s].append(a[1] / a[0] - 1)
print("   second identical item against the first (price change): ",
      {s[:14]: (len(v), f"{100 * st.mean(v):+.1f}%") for s, v in sorted(drop.items(), key=lambda kv: -len(kv[1]))[:8]})

# ---------- B. our visits: asked for two or more of our products, or for a quantity
plan = json.load(open(R4 + "/plan.json", encoding="utf-8"))
plan = plan.get("items", plan) if isinstance(plan, dict) else plan
if isinstance(plan, list):
    plan = {x["sku"]: x for x in plan}
talk = []
for x in open(R4 + "/logs/talk.jsonl", encoding="utf-8"):
    try:
        r = json.loads(x)
    except ValueError:
        continue
    if r.get("from") and "test" not in str(r["from"]):
        talk.append(r)
sales = [json.loads(x) for x in open(R4 + "/logs/sales.jsonl", encoding="utf-8") if x.strip()]
paid = collections.defaultdict(list)
for x in sales:
    paid[(x.get("ledger_data") or {}).get("buyer")].append((x["ts"] - SKEW, x.get("sku"), x["price"]))
visits = []
for r in sorted(talk, key=lambda r: (r["from"], r["ts"])):
    if visits and visits[-1]["from"] == r["from"] and r["ts"] - visits[-1]["end"] < 1800:
        visits[-1]["msgs"].append(r)
        visits[-1]["end"] = r["ts"]
    else:
        visits.append({"from": r["from"], "start": r["ts"], "end": r["ts"], "msgs": [r]})
qty = re.compile(r"(?<![0-9])([2-9]|두|세|네)\s*(개|포대|포|팩|봉|판|세트|묶음)(?!입|들이|월|구)")
for v in visits:
    replies = " ".join(str(m.get("reply")) for m in v["msgs"])
    text = " ".join(str(m.get("text")) for m in v["msgs"])
    lines_ = [ln for m in v["msgs"] for ln in str(m.get("reply")).split("\n") if re.search(r"등급 / (남은|보증)", ln) and not ln.startswith("알뜰")]
    v["offered"] = len({ln.split(" / ")[0] for ln in lines_})          # products we had and showed
    v["bought"] = [p for p in paid.get(v["from"], []) if v["start"] - 60 <= p[0] <= v["end"] + 600]
    v["qty"] = bool(qty.search(text))
    v["later"] = "다른 품목은 결제 후" in replies
print(f"\n== B. our {len(visits)} visits")
for label, vs in (("we showed 1 product", [v for v in visits if v["offered"] == 1]),
                  ("we showed 2 products", [v for v in visits if v["offered"] == 2]),
                  ("we showed 3+ products", [v for v in visits if v["offered"] >= 3]),
                  ("customer named a quantity of 2 or more", [v for v in visits if v["qty"]])):
    if not vs:
        continue
    c = collections.Counter(min(len(v["bought"]), 3) for v in vs)
    print(f"   {label:<40} {len(vs):>4} visits | bought 0: {c[0]:>3}  1: {c[1]:>3}  2: {c[2]:>3}  3+: {c[3]:>3} | items per visit {sum(len(v['bought']) for v in vs) / len(vs):.2f}")
ex = [m for v in visits if v["qty"] for m in v["msgs"] if qty.search(str(m.get("text")))]
print("   quantity examples:")
for m in ex[-6:]:
    print("    -", time.strftime("%m-%d %H:%M", time.localtime(m["ts"])), str(m["text"])[:170].replace("\n", " "))

# ---------- C. where the market's margin is, last 48 h
H = 48 * 3600
cost = collections.defaultdict(list)
for e in L:
    d = e["data"]
    if e["kind"] == "supply" and e["ts"] > t_end - H and d.get("qty"):
        cost[d["sku"]].append((d["total"] + (d.get("storage") or 0) + (d.get("fees") or 0)) / d["qty"])
sold = collections.defaultdict(list)
for t, s, d in settles:
    if t > t_end - H:
        sold[d.get("sku") or d.get("item")].append((s, d["amount"], d.get("name"), d.get("grade")))
rows = []
for sku, v in sold.items():
    if len(v) < 12 or len(cost.get(sku, [])) < 5:
        continue
    price = st.median(a for _, a, _, _ in v)
    c = st.median(cost[sku])
    left = price * 0.99 - 210 - c - 205
    sellers = collections.Counter(s for s, _, _, _ in v)
    rows.append((left * len(v), sku, v[0][2], len(v), price, c, left, len(sellers), sellers.most_common(1)[0], sellers.get(ME, 0)))
rows.sort(reverse=True)
print(f"\n== C. products by margin pool in the last 48 h (deals x (median price - 1% - 210 - median cost - gas)); {len(rows)} products with 12+ deals")
print("   pool K | deals | median price | median cost | left per unit | sellers | biggest seller | ours | product")
for pool, sku, name, n, price, c, left, ns, (bs, bn), mine in rows[:22]:
    print(f"   {pool / 1000:>6.0f} | {n:>4} | {price:>7,.0f} | {c:>7,.0f} | {left:>+6,.0f} | {ns:>2} | {bs[:12]:<12} {bn:>3} | {mine:>3} | {str(name)[:30]} {'*' if sku in plan else ''}")
print("   (* = in our plan)")
neg = [r for r in rows if r[6] < 0]
print(f"   products where the median sale loses money: {len(neg)} of {len(rows)}; deals in them: {sum(r[3] for r in neg)} of {sum(r[3] for r in rows)}")
