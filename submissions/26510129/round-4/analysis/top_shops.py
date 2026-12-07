#!/usr/bin/env python3
"""Us and the five largest student wallets: cash, sales and what they sell over the last 24 h. Read-only (refreshes the
ledger cache file).

    python analysis/top_shops.py <ledger cache json> [hours=24] > analysis/top_shops-$(date +%m%d-%H%M).txt

Cash: analysis/wallet_watch-1206.jsonl (now and <hours> ago). Sales: ledger settle rows (sealed ones included) per
shop; revenue and items only where the row is open. What a shop sells when it seals its sales: its supply rows (stock
bought, never sealed). Our own items and margins come from logs/sales.jsonl. Names from the harness catalog cache.
Made 12-08 00:5x for "지금 우리 및 TOP 5 가게 현금 및 판매 현황과 판매 품목 등 알려줘".
"""
import collections, json, os, statistics, sys, time, urllib.request

C, H = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 24
SHOPS = ["jiseokkk", "Kiro Select 가구·가전", "yms979", "yeonsong2", "SUNGJINHO", "정직한 Daintlab마트"]
UA = {"user-agent": "market-study/1.0"}
L = json.load(open(C))
while True:
    page = json.load(urllib.request.urlopen(urllib.request.Request(f"https://market.ourolabs.ai/api/ledger?after={L[-1]['seq']}", headers=UA), timeout=90))
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
cat = {}
try:
    cc = json.load(open(os.path.expanduser("~/Desktop/han/agent-market/harness-cache/catalog.json")))
    cc = cc if isinstance(cc, list) else cc.get("items", cc.get("catalog", []))
    cat = {x["sku"]: x["name"] for x in cc}
except Exception:
    pass
plan = json.load(open("plan.json"))
nm = lambda k: (plan.get(k, {}).get("short") if isinstance(plan.get(k), dict) else None) or cat.get(k, k)[:22]
NOW = time.time(); T0 = NOW - H * 3600
L4 = [r for r in L if r.get("round") == 4]
u2n = {r["data"]["url"].rstrip("/"): r["data"]["name"] for r in L4 if r["kind"] == "join" and r["data"].get("role") == "shop"}
shop = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
win = [r for r in L4 if r["ts"] - 457 >= T0]
rows = [json.loads(l) for l in open("analysis/wallet_watch-1206.jsonl") if l.strip()]
near = lambda t: min(rows, key=lambda x: abs(x["ts"] - t))["wallet"]
w_now, w_then = rows[-1]["wallet"], near(T0)
sales = [json.loads(l) for l in open("logs/sales.jsonl") if l.strip()]
mysales = [s for s in sales if s["ts"] - 395 >= T0]
print(f"# us and the top student wallets, last {H:.0f} h ({time.strftime('%m-%d %H:%M', time.localtime(T0))} -> {time.strftime('%m-%d %H:%M')})")
for n in sorted(SHOPS, key=lambda n: -w_now.get(n, 0)):
    st = [r for r in win if r["kind"] == "settle" and shop(r["data"]) == n]
    op = [r for r in st if r["data"].get("item")]
    sup = [r for r in win if r["kind"] == "supply" and shop(r["data"]) == n]
    supc = collections.Counter(); spend = 0
    for r in sup:
        q = max(1, r["data"].get("qty", 1)); supc[r["data"].get("sku")] += q; spend += r["data"].get("total") or 0
    print(f"\n## {n}: cash {w_now.get(n, 0):,} ({w_now.get(n, 0) - w_then.get(n, 0):+,} in {H:.0f} h); sales {len(st)} ({len(op)} open, {len(st) - len(op)} sealed); "
          f"stock bought {sum(supc.values())} units for {spend:,}")
    if n == "jiseokkk":
        by = collections.defaultdict(lambda: [0, 0, 0])
        for s in mysales:
            m = s["price"] - (s.get("unit_cost") or 0) - (s.get("shop_fee") or 0)
            b = by[nm(s["sku"])]; b[0] += 1; b[1] += s["price"]; b[2] += m
        print(f"  revenue {sum(v[1] for v in by.values()):,}, margin {sum(v[2] for v in by.values()):,.0f} (sales.jsonl)")
        for k, v in sorted(by.items(), key=lambda x: -x[1][2])[:9]:
            print(f"  sold {k}: {v[0]} (margin {v[2]:,.0f})")
    else:
        rev = sum(int(r["data"].get("amount") or 0) for r in op)
        if op:
            print(f"  open-row revenue {rev:,}")
        by = collections.defaultdict(list)
        for r in op:
            by[r["data"]["item"]].append(int(r["data"].get("amount") or 0))
        for k, v in sorted(by.items(), key=lambda x: -sum(x[1]))[:7]:
            print(f"  sold {nm(k)}: {len(v)} (median {statistics.median(v):,.0f}, total {sum(v):,})")
        if len(st) - len(op) > len(op):
            print("  (mostly sealed) stock bought: " + ", ".join(f"{nm(k)} {q}" for k, q in supc.most_common(7)))
