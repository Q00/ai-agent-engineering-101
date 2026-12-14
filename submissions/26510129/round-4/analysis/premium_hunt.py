#!/usr/bin/env python3
"""Which products sell steadily ABOVE the market price FOR THE SAME GRADE, like our 새청무 B at 17,900? Read-only.

    python premium_hunt_grade.py <cache dir> <round-4 dir> [hours=72]

Per (SKU, grade) with >= 6 unsealed sales in the window:
  median   = median sale price of that grade
  premium  = sales of that grade at >= 1.25 x its median
  blocks   = 6-hour blocks with a premium sale (steadiness); shops = who made them; buyers = distinct buyers
  cost     = median supply cost a unit of the SKU (all grades: the ledger's supply rows carry no grade)
  leaves   = median premium price x 0.965 - cost - 205 gas
"""
import collections, json, statistics as st, sys, time

C, R = sys.argv[1].rstrip("/"), sys.argv[2].rstrip("/")
H = float(sys.argv[3]) if len(sys.argv) > 3 else 72
L = [e for e in json.load(open(C + "/ledger.json")) if e.get("round") == 4]
cat = {c["sku"]: c for c in json.load(open(C + "/catalog.json"))}
plan = {k: v for k, v in json.load(open(R + "/plan.json")).items() if isinstance(v, dict) and "short" in v}
t1 = L[-1]["ts"]
t0 = t1 - H * 3600
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]

sales, cost, expired = (collections.defaultdict(list) for _ in range(3))
for e in L:
    if e["ts"] < t0:
        continue
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku"):
        sales[(d["sku"], d.get("grade"))].append((e["ts"], d["amount"], url2name.get(d["shop"].rstrip("/"), d["shop"]), d.get("buyer")))
    elif e["kind"] == "supply" and d.get("qty"):
        cost[d["sku"]] += [d["total"] / d["qty"]] * d["qty"]
    elif e["kind"] == "expire":
        for s in d.get("skus", []):
            expired[s].append(1)

f = lambda x: "-" if x is None else f"{round(x):,}"
rows = []
for (sku, g), S in sales.items():
    if len(S) < 6:
        continue
    med = st.median(p for _, p, *_ in S)
    prem = [x for x in S if x[1] >= 1.25 * med]
    if len(prem) < 3:
        continue
    mc = st.median(cost[sku]) if cost[sku] else None
    pp = st.median(x[1] for x in prem)
    left = pp * 0.965 - mc - 205 if mc else None
    rows.append(dict(name=cat.get(sku, {}).get("name", sku), g=g, shelf=cat.get(sku, {}).get("shelf_hours"), n=len(S),
                     med=med, prem=len(prem), pp=pp, blocks=len({int((t - t0) // 21600) for t, *_ in prem}),
                     shops=collections.Counter(x[2] for x in prem), buyers=len({x[3] for x in prem}), cost=mc,
                     left=left, value=len(prem) / (H / 24) * left if left else None, expired=len(expired[sku]),
                     ours=sku in plan))
rows.sort(key=lambda r: -(r["value"] or -1e9))
print(f"window {H:g} h to {time.strftime('%m-%d %H:%M', time.localtime(t1 - 395))}; premium = >= 1.25 x the median of the "
      f"same SKU and grade; {len(rows)} (SKU, grade) pairs with >= 3 premium sales\n")
print("| # | product | grade | ours | shelf h | sold | median | premium sales | premium price | blocks | shops (top) | buyers | cost | leaves | value/day | expired |")
print("|---:|---|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|")
for i, r in enumerate(rows, 1):
    top = ", ".join(f"{k} {v}" for k, v in r["shops"].most_common(3))
    print(f"| {i} | {r['name'][:34]} | {r['g']} | {'yes' if r['ours'] else ''} | {r['shelf'] or '-'} | {r['n']} | {f(r['med'])} "
          f"| {r['prem']} | {f(r['pp'])} | {r['blocks']}/{int(H // 6)} | {top} ({len(r['shops'])}) | {r['buyers']} | {f(r['cost'])} "
          f"| {f(r['left'])} | {f(r['value'])} | {r['expired']} |")
