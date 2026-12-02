#!/usr/bin/env python3
"""Every Round 4 shop ranked two ways: wallet cash now, and units sold (ledger settle rows, sealed ones included).

    python cash_sales_rank.py <cache dir from analysis/standing.py --cache>
"""
import collections, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
C = sys.argv[1].rstrip("/")


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=90))


def bal(a):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [a, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return int(json.load(urllib.request.urlopen(req, timeout=20))["result"], 16) / 1e15


L = json.load(open(C + "/ledger.json"))
after = L[-1]["seq"]
while True:                                    # bring the cached ledger up to now
    page = get(f"/api/ledger?after={after}")
    L += page
    if len(page) < 500:
        break
    after = page[-1]["seq"]
L = [e for e in L if e.get("round") == 4]
board = get("/api/board")

url2name, pubkey = {}, {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop":
        pubkey[d["name"]] = d["pubkey"]
        if d.get("url"):
            url2name[d["url"].rstrip("/")] = d["name"]
t1 = L[-1]["ts"]
units, units24, units6, revenue = (collections.Counter() for _ in range(4))
for e in L:
    if e["kind"] != "settle":
        continue
    d = e["data"]
    n = url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
    units[n] += 1
    units24[n] += e["ts"] > t1 - 86400
    units6[n] += e["ts"] > t1 - 6 * 3600
    revenue[n] += d.get("amount") or 0

shops = {s["name"]: s for s in board["shops"]}
names = sorted(set(shops) | set(units))
with ThreadPoolExecutor(8) as ex:
    w = dict(zip(names, ex.map(lambda n: bal(pubkey[n]) if n in pubkey else None, names)))

rows = []
for n in names:
    s = shops.get(n, {})
    rows.append({"name": n, "board": s.get("rank"), "student": s.get("student"), "house": s.get("house"),
                 "alive": s.get("alive"), "wallet": w[n], "units": units[n], "units24": units24[n],
                 "units6": units6[n], "revenue": revenue[n]})
json.dump({"ledger_ts": t1, "rows": rows}, open(C + "/cash_sales.json", "w"), ensure_ascii=False)


def tag(r):
    t = []
    if r["student"] is False:
        t.append("학생 아님")
    if r["house"]:
        t.append("house")
    if r["alive"] is False:
        t.append("꺼짐")
    return f" ({', '.join(t)})" if t else ""


print(f"ledger up to {time.strftime('%m-%d %H:%M', time.localtime(t1 - 395))} KST, {len(names)} shops\n")
print("## cash (wallet)")
for i, r in enumerate(sorted((r for r in rows if r["wallet"] is not None), key=lambda r: -r["wallet"]), 1):
    print(f"{i:>2} | {r['name']}{tag(r)} | {r['wallet']:,.0f} | {r['wallet'] - 5e6:+,.0f} | board {r['board']}")
print("\n## units sold, whole round")
for i, r in enumerate(sorted(rows, key=lambda r: -r["units"]), 1):
    if r["units"] == 0:
        break
    print(f"{i:>2} | {r['name']}{tag(r)} | {r['units']} | 24h {r['units24']} | 6h {r['units6']} | revenue {r['revenue']:,} | board {r['board']}")
print("\n## units sold, last 24 h")
for i, r in enumerate(sorted(rows, key=lambda r: -r["units24"]), 1):
    if r["units24"] == 0:
        break
    print(f"{i:>2} | {r['name']}{tag(r)} | {r['units24']} | board {r['board']}")
