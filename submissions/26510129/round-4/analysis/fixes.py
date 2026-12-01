#!/usr/bin/env python3
"""Numbers behind the change proposals of 12-01 evening: hours floor per fresh product, time on shelf, kimchi trial.

    python analysis/fixes.py <cache folder>   (ledger.json, ledger-tail-now.json and catalog.json, as analysis/standing.py --cache leaves them)
"""
import collections, json, re, statistics as st, sys, time
SKEW = 395; ME = "jiseokkk"
import os
R4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
C = sys.argv[1].rstrip("/")
L = [e for e in json.load(open(C + "/ledger.json")) + json.load(open(C + "/ledger-tail-now.json")) if e.get("round") == 4]
cat = {c["sku"]: c for c in json.load(open(C + "/catalog.json"))}
plan = json.load(open(R4 + "/plan.json", encoding="utf-8"))
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda u: url2name.get((u or "").rstrip("/"), "?")
t_end = L[-1]["ts"]
FRESH = [k for k, p in plan.items() if p.get("kind") == "food" and 0 < float(p.get("shelf_hours") or 0) <= 168 and p.get("target")]
print("fresh products in the plan with a target:", [(plan[k]["short"], plan[k]["shelf_hours"], plan[k]["target"]) for k in FRESH])

# ---- 1. what the buyer was shown in the last 48 h, judged with today's plan at several hour floors
quotes = collections.defaultdict(dict)
runs = 0
for x in open(R4 + "/logs/react.jsonl", encoding="utf-8"):
    try:
        r = json.loads(x)
    except ValueError:
        continue
    if r.get("action") != "window_buyer" or float(r["ts"]) < time.time() - 48 * 3600:
        continue
    try:
        o = json.loads(r.get("observation") or "{}").get("result") or {}
    except ValueError:
        continue
    runs += 1
    for kind in ("bought", "declined"):
        for it in o.get(kind) or []:
            if it.get("hours_left") is None:
                continue
            # one unit is seen again in later draws with fewer hours: key on grade, cost and the hour it expires
            key = (it["sku"], it.get("grade"), it.get("cost"), round((float(r["ts"]) / 3600 + it["hours_left"]) / 2))
            q = quotes[it["sku"]].setdefault(key, dict(it, bought=False, n=0))
            q["bought"] |= kind == "bought"; q["n"] += 1
print(f"buyer runs in 48 h: {runs}")
print("\n== 1. units shown in 48 h (distinct), with today's prices: product | A/B units | pass at 62 h | + pass at 58 | + at 54 | + at 50 | over the cost ceiling | C")
for sku in FRESH:
    p = plan[sku]; shelf = float(p["shelf_hours"]); v = list(quotes.get(sku, {}).values())
    ab = [q for q in v if q["grade"] in p.get("buy", [])]
    ok_cost = [q for q in ab if q["cost"] <= p["max_cost"][q["grade"]]]
    f = lambda lo, hi: sum(1 for q in ok_cost if lo <= q["hours_left"] < hi)
    base = .65 * shelf
    bands = [(base, 1e9), (.60 * shelf, base), (.5625 * shelf, .60 * shelf), (.52 * shelf, .5625 * shelf)]
    print(f"   {p['short']:<16} {len(ab):>3} | {f(*bands[0]):>3} | +{f(*bands[1]):>2} | +{f(*bands[2]):>2} | +{f(*bands[3]):>2} | {len(ab) - len(ok_cost):>3} | {sum(1 for q in v if q['grade'] == 'C'):>3}"
          f"   (floors {base:.0f}/{.60*shelf:.0f}/{.5625*shelf:.0f}/{.52*shelf:.0f} h; C starts under {.45*shelf:.0f} h; bought {sum(q['bought'] for q in v)})")
    extra = [q for q in ok_cost if .5625 * shelf <= q["hours_left"] < base]
    if extra:
        print(f"       the units between {.5625*shelf:.0f} and {base:.0f} h: cost median {st.median(q['cost'] for q in extra):,.0f}, "
              f"against {st.median([q['cost'] for q in ok_cost if q['hours_left'] >= base] or [0]):,.0f} for the ones we buy now")

# ---- 2. time on our shelf and what happened to each unit we bought (72 h)
sup = {}
for e in L:
    d = e["data"]
    if e["kind"] == "supply" and d.get("shop") == ME and d.get("qty"):
        for u in d.get("units") or []:
            if isinstance(u, str):
                sup[u] = (e["ts"], d["sku"], (d["total"] + (d.get("storage") or 0) + (d.get("fees") or 0)) / d["qty"])
sold = {e["data"]["unit"]: (e["ts"], e["data"]) for e in L if e["kind"] == "settle" and not e["data"].get("sealed") and shop_of(e["data"]["shop"]) == ME and e["data"].get("unit")}
expired = set()
for e in L:
    if e["kind"] == "expire" and e["data"].get("shop") == ME:
        expired |= set(e["data"].get("units") or [])
print("\n== 2. our units bought in the last 72 h: product | bought | sold | expired | still on the shelf | hours on the shelf before the sale (median, 90%) | sold as A/B/C")
for sku in FRESH + ["G08f8a849"]:
    mine = {u: v for u, v in sup.items() if v[1] == sku and v[0] > t_end - 72 * 3600}
    if not mine:
        continue
    s = [(sold[u][0] - mine[u][0]) / 3600 for u in mine if u in sold]
    g = collections.Counter(sold[u][1].get("grade") for u in mine if u in sold)
    q90 = sorted(s)[int(.9 * (len(s) - 1))] if s else 0
    print(f"   {plan[sku]['short']:<16} {len(mine):>3} | {len(s):>3} | {sum(u in expired for u in mine):>2} | {sum(1 for u in mine if u not in sold and u not in expired):>2} | "
          f"{(st.median(s) if s else 0):5.1f} h, {q90:5.1f} h | {dict(g)}")

# ---- 3. empty shelf: share of the agent's stock readings with no A/B unit (48 h)
n = 0; empty = collections.Counter()
for x in open(R4 + "/logs/react.jsonl", encoding="utf-8"):
    try:
        r = json.loads(x)
    except ValueError:
        continue
    if r.get("action") != "shop_ops_read" or float(r["ts"]) < time.time() - 48 * 3600:
        continue
    obs = str(r.get("observation"))
    if '"stock": [' not in obs:
        continue
    n += 1
    have = collections.Counter(m.group(1) for m in re.finditer(r'\{"sku": "(\w+)", "grade": "[AB]", "hours_left": [\d.]+', obs))
    for sku in FRESH:
        empty[sku] += have[sku] == 0
print(f"\n== 3. share of {n} stock readings in 48 h with no A or B unit (fresh products sit at the start of the list, so the cut log still shows them)")
print("   ", {plan[k]["short"]: f"{100 * empty[k] / max(1, n):.0f}%" for k in FRESH})

# ---- 4. kimchi on the market: each sold unit joined to what its shop paid
SKU = "G02f9f99c"
cost = {}
for e in L:
    d = e["data"]
    if e["kind"] == "supply" and d.get("sku") == SKU and d.get("qty"):
        for u in d.get("units") or []:
            if isinstance(u, str):
                cost[u] = (e["ts"], d["shop"], (d["total"] + (d.get("storage") or 0) + (d.get("fees") or 0)) / d["qty"])
rows = []
for e in L:
    d = e["data"]
    if e["kind"] == "settle" and not d.get("sealed") and (d.get("sku") or d.get("item")) == SKU and d.get("unit") in cost and e["ts"] > t_end - 72 * 3600:
        t0, shop, c = cost[d["unit"]]
        rows.append((shop_of(d["shop"]), d.get("grade"), d["amount"], c, (e["ts"] - t0) / 3600, (d.get("expires_at") - e["ts"]) / 3600 if d.get("expires_at") else None))
print(f"\n== 4. {cat[SKU]['name'][:24]} (shelf {cat[SKU]['shelf_hours']} h): {len(rows)} sold units in 72 h matched to their cost")
print("   grade at sale | sold | price median | cost median | left after 1% + 210 + gas (median) | hours in the shop before the sale | hours left at the sale")
for g in "ABC":
    v = [r for r in rows if r[1] == g]
    if v:
        left = [r[2] * .99 - 210 - r[3] - 205 for r in v]
        print(f"   {g} | {len(v):>3} | {st.median(r[2] for r in v):>7,.0f} | {st.median(r[3] for r in v):>7,.0f} | {st.median(left):>+7,.0f} | "
              f"{st.median(r[4] for r in v):5.1f} | {st.median(r[5] for r in v if r[5] is not None):5.0f}")
print("   by shop: shop | sold | price median | cost median | left median | hours before the sale")
for s, n_ in collections.Counter(r[0] for r in rows).most_common(6):
    v = [r for r in rows if r[0] == s]
    print(f"   {s[:18]:<18} {n_:>3} | {st.median(r[2] for r in v):>7,.0f} | {st.median(r[3] for r in v):>7,.0f} | {st.median(r[2] * .99 - 210 - r[3] - 205 for r in v):>+7,.0f} | {st.median(r[4] for r in v):5.1f}")
allc = [c for t, s, c in cost.values() if t > t_end - 48 * 3600]
print(f"   what shops paid per unit in 48 h: n {len(allc)}, deciles", [round(x) for x in st.quantiles(allc, n=10)])
exp = sum(1 for e in L if e["kind"] == "expire" and e["ts"] > t_end - 72 * 3600 for s in (e["data"].get("skus") or []) if s == SKU)
print(f"   units of it that expired on the market in 72 h: {exp}; bought by shops in 72 h: {sum(1 for t, s, c in cost.values() if t > t_end - 72 * 3600)}")
hi = [r for r in rows if r[2] >= 9500]
print(f"   sold at 9,500 or more: {len(hi)} of {len(rows)}; by grade {dict(collections.Counter(r[1] for r in hi))}; by shop {collections.Counter(r[0] for r in hi).most_common(4)}")

# ---- 5. what customers who asked us for kimchi wanted
talk = [json.loads(x) for x in open(R4 + "/logs/talk.jsonl", encoding="utf-8") if x.strip()]
k = [r for r in talk if r.get("from") and "test" not in str(r["from"]) and "김치" in str(r.get("text")) and r["ts"] > time.time() - 96 * 3600]
kinds = collections.Counter()
for r in k:
    t = str(r["text"])
    kinds["총각/알타리" if re.search("총각|알타리", t) else "포기/배추" if re.search("포기|배추", t) else "깍두기/기타 이름" if re.search("깍두기|열무|파김치|백김치|갓김치", t) else "그냥 김치"] += 1
print(f"\n== 5. messages to us that mention 김치 (96 h): {len(k)} from {len({r['from'] for r in k})} customers:", dict(kinds))
for r in k[-4:]:
    print("    -", str(r["text"])[:150].replace("\n", " "))
