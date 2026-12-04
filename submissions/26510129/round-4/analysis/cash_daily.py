#!/usr/bin/env python3
"""Every Round 4 shop's wallet now, 24 h ago and 48 h ago (Maroo RPC at the block of that moment), with units sold in
the same 24 h from the public ledger. Read-only.

    python analysis/cash_daily.py <cache dir with ledger.json> [top=15]
"""
import collections, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
C = sys.argv[1].rstrip("/")
TOP = int(sys.argv[2]) if len(sys.argv) > 2 else 15


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=90))


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return json.load(urllib.request.urlopen(req, timeout=20))["result"]


def block_ts(n):
    return int(rpc("eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)


def block_at(t):
    """The last block at or before chain time t (binary search)."""
    lo, hi = 0, int(rpc("eth_blockNumber", []), 16)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if block_ts(mid) <= t:
            lo = mid
        else:
            hi = mid - 1
    return lo


L = json.load(open(C + "/ledger.json", encoding="utf-8"))
after = L[-1]["seq"]
while True:
    page = get(f"/api/ledger?after={after}")
    L += page
    if len(page) < 500:
        break
    after = page[-1]["seq"]
json.dump(L, open(C + "/ledger.json", "w", encoding="utf-8"), ensure_ascii=False)
L = [e for e in L if e.get("round") == 4]

url2name, pubkey = {}, {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop":
        pubkey[d["name"]] = d["pubkey"]
        if d.get("url"):
            url2name[d["url"].rstrip("/")] = d["name"]
board = {s["name"]: s for s in get("/api/board")["shops"]}

head = int(rpc("eth_blockNumber", []), 16)
t_now = block_ts(head)
b24, b48 = block_at(t_now - 86400), block_at(t_now - 2 * 86400)
units24 = collections.Counter()
t_led = L[-1]["ts"]
for e in L:
    if e["kind"] == "settle" and e["ts"] > t_led - 86400:
        d = e["data"]
        units24[url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))] += 1


def bal(addr, block):
    return int(rpc("eth_getBalance", [addr, hex(block)]), 16) / 1e15


names = sorted(pubkey)
with ThreadPoolExecutor(8) as ex:
    now = dict(zip(names, ex.map(lambda n: bal(pubkey[n], head), names)))
    d24 = dict(zip(names, ex.map(lambda n: bal(pubkey[n], b24), names)))
    d48 = dict(zip(names, ex.map(lambda n: bal(pubkey[n], b48), names)))

print(f"chain time {time.strftime('%m-%d %H:%M', time.localtime(t_now))} KST (block {head}); 24 h ago = block {b24}, "
      f"48 h ago = block {b48}; units = ledger settles in the last 24 h\n")
print("| # | shop | board | wallet now | vs 5,000,000 | last 24 h | 24-48 h ago | units 24 h |")
print("|---:|---|---:|---:|---:|---:|---:|---:|")
rows = sorted(names, key=lambda n: -now[n])
for i, n in enumerate(rows[:TOP], 1):
    b = board.get(n, {})
    tag = " (학생 아님)" if b.get("student") is False else ""
    print(f"| {i} | {n}{tag} | {b.get('rank', '-')} | {now[n]:,.0f} | {now[n] - 5e6:+,.0f} | {now[n] - d24[n]:+,.0f} "
          f"| {d24[n] - d48[n]:+,.0f} | {units24[n]} |")
print("\nlargest cash gains in the last 24 h (all shops):")
for n in sorted(names, key=lambda n: -(now[n] - d24[n]))[:10]:
    print(f"- {n}: {now[n] - d24[n]:+,.0f} (wallet rank {rows.index(n) + 1}, units {units24[n]})")
