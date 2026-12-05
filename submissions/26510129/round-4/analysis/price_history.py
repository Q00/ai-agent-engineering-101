#!/usr/bin/env python3
"""Did customers leave when we charged more? Our own price changes over the whole round. Read-only.

    python analysis/price_history.py [min quotes per level=12]

From logs/talk.jsonl (our replies carry "첨부한 결제서: <name> <grade>등급 <price>크레딧") and logs/sales.jsonl:
- per product and grade, every quoted price level with at least <min> quotes: first and last day it was quoted,
  quotes, paid within 7 min (same buyer and SKU), pay rate, and quotes per day while the level was in use
  (demand that still reached us), units paid per day, and cash left per unit at that level;
- regulars' 3% prices (since 12-05 08:30) are separate levels, so a level's pay rate mixes loyalty with price;
- the mix behind the average cash left per unit: units and cash left per product over the last 24 h.
Made 12-06 00:05 for "can the margin per unit go up, or will customers leave?".
"""
import collections, json, re, sys, time

SKEW = 395
R4 = __file__.rsplit("/analysis/", 1)[0]
MIN = int(sys.argv[1]) if len(sys.argv) > 1 else 12
NOW = time.time()
RX = re.compile(r"첨부한 결제서: (.+?) ([ABC])등급 ([\d,]+)크레딧")


def jl(path):
    out = []
    for x in open(path, encoding="utf-8"):
        try:
            out.append(json.loads(x))
        except ValueError:
            pass
    return out


plan = {k: v for k, v in json.load(open(R4 + "/plan.json", encoding="utf-8")).items() if isinstance(v, dict) and "short" in v}
short2sku = {v["short"]: k for k, v in plan.items()}
sales = jl(R4 + "/logs/sales.jsonl")
for s in sales:
    s["t"] = s["ts"] - SKEW
    s["buyer"] = s["ledger_data"].get("buyer")
by_buyer = collections.defaultdict(list)
for s in sales:
    by_buyer[s["buyer"]].append(s)

lv = collections.defaultdict(lambda: {"q": 0, "paid": 0, "t": [], "cash": []})
for x in jl(R4 + "/logs/talk.jsonl"):
    if "owner" in str(x.get("from")):
        continue
    m = RX.search(str(x.get("reply")))
    if not m:
        continue
    name, g, price = m.group(1).strip(), m.group(2), int(m.group(3).replace(",", ""))
    sku = short2sku.get(name)
    if not sku:
        continue
    key = (plan[sku]["short"], g, price)
    lv[key]["q"] += 1
    lv[key]["t"].append(x["ts"])
    hit = next((s for s in by_buyer.get(x["from"], []) if s["sku"] == sku and x["ts"] - 60 <= s["t"] <= x["ts"] + 420), None)
    if hit:
        lv[key]["paid"] += 1
        lv[key]["cash"].append(hit["cash_left"])

day = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))
print(f"# our quoted price levels, whole round (levels with >= {MIN} quotes)\n")
print("| product | grade | price | quoted from | to | quotes | paid | pay rate | quotes/day | paid/day | cash left/unit |")
print("|---|---|---:|---|---|---:|---:|---:|---:|---:|---:|")
for (name, g, price), v in sorted(lv.items(), key=lambda kv: (kv[0][0], kv[0][1], min(kv[1]["t"]))):
    if v["q"] < MIN:
        continue
    span = max(1.0, (max(v["t"]) - min(v["t"])) / 86400)
    cash = sum(v["cash"]) / len(v["cash"]) if v["cash"] else 0
    print(f"| {name} | {g} | {price:,} | {day(min(v['t']))} | {day(max(v['t']))} | {v['q']} | {v['paid']} | "
          f"{100 * v['paid'] / v['q']:.0f}% | {v['q'] / span:.1f} | {v['paid'] / span:.1f} | {cash:,.0f} |")

print("\n# the mix behind cash left per unit, last 24 h")
mix = collections.defaultdict(lambda: [0, 0.0])
for s in sales:
    if s["t"] >= NOW - 86400:
        mix[s["name"][:16]][0] += 1
        mix[s["name"][:16]][1] += s["cash_left"]
n, c = sum(v[0] for v in mix.values()), sum(v[1] for v in mix.values())
print(f"all: {n} units, cash left {c:,.0f}, {c / max(1, n):,.0f} per unit")
for k, (u, cl) in sorted(mix.items(), key=lambda kv: -kv[1][1]):
    print(f"- {k}: {u} units, {cl:,.0f}, {cl / u:,.0f} per unit, {100 * cl / c:.0f}% of cash left")
