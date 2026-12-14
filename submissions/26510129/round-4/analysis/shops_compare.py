#!/usr/bin/env python3
"""Every active Round 4 shop side by side: cash, how it moved, sales volume, and what it sells. Read-only.

    python analysis/shops_compare.py <ledger cache json> > analysis/shops_compare-$(date +%m%d-%H%M).txt

Cash = Maroo wallet now, at local midnight and 72 h ago (past blocks). Sales = ledger settle rows (sealed included)
today, last 24 h, last 72 h, whole round. What it sells = units it bought at the supply window in the last 72 h
(supply rows are never sealed, so this works for shops that seal their sales), top SKUs and food share; open-row
revenue and median ticket where sales are not sealed. Board rank and student flag from /api/board.
Refreshes the ledger cache first. Made 12-06 22:40 for "다른 샵들과의 현금 및 판매량과 판매 품목 분석, 순위도".
"""
import collections, datetime, json, statistics, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

MARKET, RPC, SKEW = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io", 395
UA = {"user-agent": "market-study/1.0"}
C = sys.argv[1]


def get(p, timeout=90):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=timeout))


def rpc(method, params):
    req = urllib.request.Request(RPC, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                                 headers=dict(UA, **{"content-type": "application/json"}))
    return json.load(urllib.request.urlopen(req, timeout=30))["result"]


def block_at(t):
    lo, hi = 1, int(rpc("eth_blockNumber", []), 16)
    while lo < hi:
        mid = (lo + hi) // 2
        if int(rpc("eth_getBlockByNumber", [hex(mid), False])["timestamp"], 16) < t:
            lo = mid + 1
        else:
            hi = mid
    return lo


L = json.load(open(C))
while True:
    page = get(f"/api/ledger?after={L[-1]['seq']}")
    L += page
    if len(page) < 500:
        break
json.dump(L, open(C, "w"), ensure_ascii=False)
L4 = [e for e in L if e.get("round") == 4]
cat = {c["sku"]: c for c in get("/api/catalog")}
pub, u2n = {}, {}
for e in L4:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop":
        pub[d["name"]] = d["pubkey"]
        u2n[d.get("url", "").rstrip("/")] = d["name"]
shop = lambda d: u2n.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
board = {s["name"]: s for s in get("/api/board")["shops"]}
now = time.time()
mid = datetime.datetime.combine(datetime.date.today(), datetime.time()).timestamp()
blocks = {"mid": block_at(mid), "h72": block_at(now - 72 * 3600)}


def balances(n):
    out = {"now": int(rpc("eth_getBalance", [pub[n], "latest"]), 16) / 1e15}
    for k, b in blocks.items():
        out[k] = int(rpc("eth_getBalance", [pub[n], hex(b)]), 16) / 1e15
    return n, out


with ThreadPoolExecutor(8) as ex:
    W = dict(ex.map(balances, sorted(pub)))

cnt = collections.defaultdict(collections.Counter)
open_rev, tickets, bought, spent = collections.Counter(), collections.defaultdict(list), collections.defaultdict(collections.Counter), collections.Counter()
for e in L4:
    t, d = e["ts"] - SKEW, e["data"]
    if e["kind"] == "settle":
        n = shop(d)
        c = cnt[n]
        c["round"] += 1
        c["h72"] += t >= now - 72 * 3600
        c["h24"] += t >= now - 86400
        c["today"] += t >= mid
        if t >= now - 72 * 3600:
            c["sealed72"] += not d.get("sku")
            if d.get("sku"):
                open_rev[n] += d.get("amount", 0)
                tickets[n].append(d.get("amount", 0))
    elif e["kind"] == "supply" and t >= now - 72 * 3600:
        n = d.get("shop")
        bought[n][d.get("sku")] += d.get("qty", 1)
        spent[n] += d.get("total", 0)

active = [n for n in pub if cnt[n]["h72"] > 0 or abs(W[n]["now"] - W[n]["h72"]) > 1000]
nm = lambda s: (cat.get(s, {}).get("name") or s)[:16]


def top_items(n, k=3):
    b = bought[n]
    tot = sum(b.values())
    if not tot:
        return "-", 0
    food = sum(q for s, q in b.items() if cat.get(s, {}).get("kind") == "food")
    return ", ".join(f"{nm(s)} {q * 100 // tot}%" for s, q in b.most_common(k)), food * 100 // tot


print(f"{time.strftime('%m-%d %H:%M')} KST; ledger to {time.strftime('%H:%M', time.localtime(L4[-1]['ts'] - SKEW))}; "
      f"{len(active)} shops active in the last 72 h (sold, or wallet moved) of {len(pub)}")
print("\n## A. cash and sales, sorted by wallet")
print("wallet# | shop | wallet | vs 5M start | today | 72 h | sales today / 24 h / 72 h / round | sealed 72 h | board | student")
for i, n in enumerate(sorted(active, key=lambda n: -W[n]["now"]), 1):
    w, c, b = W[n], cnt[n], board.get(n, {})
    print(f"{i:2} | {n[:24]} | {w['now']:,.0f} | {w['now'] - 5e6:+,.0f} | {w['now'] - w['mid']:+,.0f} | {w['now'] - w['h72']:+,.0f} | "
          f"{c['today']} / {c['h24']} / {c['h72']} / {c['round']} | {c['sealed72'] * 100 // max(c['h72'], 1)}% | {b.get('rank')} | "
          f"{'no' if b.get('student') is False else 'yes'}")

print("\n## B. ranks: by 72 h wallet change, by 72 h sales, by whole-round sales")
for title, key in (("72 h wallet change", lambda n: W[n]["now"] - W[n]["h72"]), ("72 h sales", lambda n: cnt[n]["h72"]),
                   ("round sales", lambda n: cnt[n]["round"])):
    r = sorted(active, key=key, reverse=True)[:12]
    print(f"  {title}: " + " | ".join(f"{i}. {n[:14]} {key(n):,.0f}" for i, n in enumerate(r, 1)))

print("\n## C. what each shop sells: stock bought at the window in 72 h (top 3 SKUs, food share), spend, open-row revenue,"
      " median ticket, 72 h wallet change per sale")
for n in sorted(active, key=lambda n: -cnt[n]["h72"]):
    items, food = top_items(n)
    tk = f"{statistics.median(tickets[n]):,.0f}" if tickets[n] else "sealed"
    per = (W[n]["now"] - W[n]["h72"]) / max(cnt[n]["h72"], 1)
    print(f"  {n[:22]:22} sold {cnt[n]['h72']:4} | bought {sum(bought[n].values()):4} for {spent[n]:>10,} | food {food:3}% | "
          f"open rev {open_rev[n]:>10,} | ticket {tk:>7} | wallet/sale {per:+8,.0f} | {items}")
