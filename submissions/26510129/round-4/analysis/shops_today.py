#!/usr/bin/env python3
"""Every Round 4 shop: wallet now, change today, change yesterday (same hours and whole day), sales counts. Read-only.

    python analysis/shops_today.py <ledger cache json> > analysis/shops_today-$(date +%m%d-%H%M).txt

Wallets come from Maroo eth_getBalance at the block nearest to local midnight (the RPC serves past blocks), so the
change includes stock bought, refunds and faucet refills, not only sales. Sales = ledger settle rows (sealed included);
"same hours" = yesterday from 00:00 to the same clock time as now. Board rank and student flag from /api/board.
Refreshes the ledger cache first. Made 12-06 21:00 for "어제보다 왜 줄었고 전체 샵 지갑 비교".
"""
import collections, datetime, json, sys, time, urllib.request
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
blocks = {"today": block_at(mid), "yday": block_at(mid - 86400), "yday_same": block_at(now - 86400)}
names = sorted(pub)


def balances(n):
    a = pub[n]
    out = {"now": int(rpc("eth_getBalance", [a, "latest"]), 16) / 1e15}
    for k, b in blocks.items():
        out[k] = int(rpc("eth_getBalance", [a, hex(b)]), 16) / 1e15
    return n, out


with ThreadPoolExecutor(8) as ex:
    W = dict(ex.map(balances, names))
sales = collections.defaultdict(collections.Counter)
for e in L4:
    if e["kind"] != "settle":
        continue
    t = e["ts"] - SKEW
    n = shop(e["data"])
    if t >= mid:
        sales[n]["today"] += 1
    elif t >= mid - 86400:
        sales[n]["yday"] += 1
        sales[n]["yday_same"] += t < now - 86400

print(f"{time.strftime('%m-%d %H:%M')} KST; ledger to {time.strftime('%H:%M', time.localtime(L4[-1]['ts'] - SKEW))}; {len(names)} shops; "
      f"'yday same' = 12-{time.strftime('%d', time.localtime(mid - 86400))} 00:00-{time.strftime('%H:%M')}")
print("rank | shop | wallet | vs start 5M | today | yday same hours | yday whole day | sales today / yday same / yday | board")
rows = sorted(names, key=lambda n: -W[n]["now"])
for i, n in enumerate(rows, 1):
    w, s, b = W[n], sales[n], board.get(n, {})
    tag = "" if b.get("student", True) else " (학생 아님)"
    tag += " (꺼짐)" if b.get("alive") is False else ""
    print(f"{i:2} | {n[:24]}{tag} | {w['now']:,.0f} | {w['now'] - 5e6:+,.0f} | {w['now'] - w['today']:+,.0f} | "
          f"{w['yday_same'] - w['yday']:+,.0f} | {w['today'] - w['yday']:+,.0f} | {s['today']} / {s['yday_same']} / {s['yday']} | {b.get('rank')}")
tot = collections.Counter()
for n in names:
    tot["today"] += sales[n]["today"]; tot["yday_same"] += sales[n]["yday_same"]; tot["yday"] += sales[n]["yday"]
print(f"\nmarket sales: today {tot['today']}, yesterday same hours {tot['yday_same']}, yesterday whole day {tot['yday']}")
