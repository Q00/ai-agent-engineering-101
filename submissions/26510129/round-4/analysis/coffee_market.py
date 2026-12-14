#!/usr/bin/env python3
"""Coffee in the Round 4 market: what sells, at what price per grade, what it costs to stock, and our own UCC history.
    python coffee_market.py <cache dir> [hours=72]"""
import collections, json, re, statistics as st, sys, time
C = sys.argv[1].rstrip("/"); H = float(sys.argv[2]) if len(sys.argv) > 2 else 72
L = [e for e in json.load(open(C + "/ledger.json")) if e.get("round") == 4]
cat = {c["sku"]: c for c in json.load(open(C + "/catalog.json"))}
COF = {s for s, c in cat.items() if c["category"].endswith("커피/차") and re.search(r"커피|원두|아메리카노|라떼|드립백|콜드브루|에스프레소|맥심|카누|G7", c["name"])}
url2name = {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop" and d.get("url"):
        url2name[d["url"].rstrip("/")] = d["name"]
t1 = L[-1]["ts"]; t0 = t1 - H * 3600; d24 = t1 - 86400
sales, cost, exp, sold24 = collections.defaultdict(list), collections.defaultdict(list), collections.Counter(), collections.Counter()
ours = []
for e in L:
    d = e["data"]
    if e["kind"] == "settle" and d.get("sku") in COF:
        shop = url2name.get(d["shop"].rstrip("/"), d["shop"])
        if shop == "jiseokkk":
            ours.append((time.strftime("%m-%d %H:%M", time.localtime(e["ts"] - 395)), cat[d["sku"]]["name"][:30], d.get("grade"), d["amount"]))
        if e["ts"] >= t0:
            sales[d["sku"]].append((d.get("grade"), d["amount"], shop, d.get("buyer")))
            sold24[d["sku"]] += e["ts"] >= d24
    elif e["kind"] == "supply" and d.get("sku") in COF:
        if e["ts"] >= t0:
            cost[d["sku"]] += [d["total"] / d["qty"]] * d["qty"]
        if url2name.get((d.get("shop") or "").rstrip("/")) == "jiseokkk" or d.get("shop_name") == "jiseokkk":
            ours.append(("supply", d))
    elif e["kind"] == "expire" and e["ts"] >= t0:
        for s in d.get("skus", []):
            if s in COF:
                exp[s] += 1
allsold = sum(len(v) for v in sales.values())
print(f"{len(COF)} coffee SKUs in the catalog; window {H:g} h to {time.strftime('%m-%d %H:%M', time.localtime(t1 - 395))}; "
      f"{allsold} unsealed coffee sales in {len(sales)} SKUs, {sum(sold24.values())} in the last 24 h\n")
print("| product | shelf h | list | sold 72h | 24h | grades sold (n @ median) | shops | buyers | supply cost | expired |")
print("|---|---:|---:|---:|---:|---|---|---:|---:|---:|")
for s in sorted(sales, key=lambda s: -len(sales[s])):
    S = sales[s]
    g = collections.defaultdict(list)
    for gr, p, *_ in S:
        g[gr].append(p)
    gs = ", ".join(f"{k} {len(v)} @ {st.median(v):,.0f}" for k, v in sorted(g.items(), key=lambda kv: str(kv[0])))
    shops = collections.Counter(x[2] for x in S).most_common(3)
    mc = f"{st.median(cost[s]):,.0f}" if cost[s] else "-"
    print(f"| {cat[s]['name'][:40]} | {cat[s]['shelf_hours']} | {cat[s]['list_price']:,} | {len(S)} | {sold24[s]} | {gs} | "
          f"{', '.join(f'{a} {b}' for a, b in shops)} | {len({x[3] for x in S})} | {mc} | {exp[s]} |")
print("\nSKUs stocked (supply rows) but not sold in the window:")
for s in cost:
    if s not in sales:
        print(f"- {cat[s]['name'][:40]}: {len(cost[s])} units bought, cost {st.median(cost[s]):,.0f}, expired {exp[s]}")
print("\nour coffee history (whole round):")
for o in ours:
    print("-", o)
