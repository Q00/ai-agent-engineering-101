#!/usr/bin/env python3
"""Per item and grade: price, unit cost, fee and what is left, for another shop (public ledger) against us (logs/sales.jsonl).

    python analysis/margin_compare.py <shop name> <ledger cache json> [hours=72]

The other shop's unit cost is the supply row that delivered the sold unit (total / qty, storage included), so only its
open (unsealed) sales count. Ours comes from logs/sales.jsonl (unit_cost, shop_fee, cash_left), sealed or not.
Run analysis/shop_watch.py first: it brings the ledger cache up to date. Made 12-06 17:35 for "how does Daintlab keep
so much per unit".
"""
import collections, json, statistics, sys, time

NAME, CACHE = sys.argv[1], sys.argv[2]
HOURS = float(sys.argv[3]) if len(sys.argv) > 3 else 72
SKEW = 395
L = json.load(open(CACHE))
u2n = {r["data"]["url"]: r["data"]["name"] for r in L if r["kind"] == "join" and r["data"].get("role") == "shop"}
cost, supplied = {}, {}
for r in L:
    if r["kind"] == "supply":
        q = max(1, r["data"].get("qty", 1))
        for u in r["data"].get("units", []):
            cost[u], supplied[u] = r["data"]["total"] / q, r["ts"]
now = L[-1]["ts"]


def show(title, groups):
    tot = n = 0
    print(f"\n## {title}: item grade | units | median price | avg cost | avg fee | left per unit | left total | median h in stock")
    for (item, g), v in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        left = sum(p - c - f for p, c, f, _ in v)
        tot, n = tot + left, n + len(v)
        hs = [h for *_, h in v if h is not None]
        print(f"  {item:14} {g} {len(v):4} {statistics.median(p for p, *_ in v):8,.0f} {statistics.mean(c for _, c, _, _ in v):8,.0f}"
              f" {statistics.mean(f for _, _, f, _ in v):5,.0f} {left / len(v):7,.0f} {left:10,.0f}  " + (f"{statistics.median(hs):.0f}h" if hs else "-"))
    print(f"  total left {tot:,.0f} on {n} units = {tot / max(n, 1):,.0f} per unit")


other = collections.defaultdict(list)
for r in L:
    d = r["data"]
    if r["kind"] == "settle" and r["ts"] >= now - HOURS * 3600 and u2n.get(d.get("shop"), d.get("shop")) == NAME \
            and d.get("sku") and d.get("unit") in cost:
        other[(d["name"][:14], d.get("grade"))].append((d["amount"], cost[d["unit"]], d.get("shop_fee", 0),
                                                       (r["ts"] - supplied[d["unit"]]) / 3600))
ours = collections.defaultdict(list)
for line in open("logs/sales.jsonl", encoding="utf-8"):
    try:
        s = json.loads(line)
    except ValueError:
        continue
    if s["ts"] >= now - HOURS * 3600:
        ours[(s["name"][:14], s["ledger_data"].get("grade"))].append((s["price"], s["unit_cost"], s["shop_fee"], None))
print(f"ledger to {time.strftime('%m-%d %H:%M', time.localtime(now - SKEW))} KST, last {HOURS:.0f} h")
show(NAME, other)
show("jiseokkk", ours)
