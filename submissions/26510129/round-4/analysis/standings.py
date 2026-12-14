#!/usr/bin/env python3
"""Every Round 4 shop on several measures at once, and where jiseokkk stands on each. Read-only.

    python analysis/standings.py <cache dir with ledger.json> [top=12]

Per shop (join rows with role shop; a shop may have many URLs):
  board rank and alive flag (/api/board), wallet now and 24 h ago (Maroo RPC at the block of that time),
  wallet vs the 5,000,000 start, 24 h wallet change,
  units sold in 24 h and in the whole round (ledger settle rows, sealed ones included), share of the market's 24 h units,
  distinct buyers in 24 h, revenue of open (not sealed) sales in 24 h,
  stock bought in 24 h (supply rows: units and credits), stock expired in 24 h (expire rows, at cost),
  buyers in sealed sales are hidden (shown as N+?), except ours, which come from logs/sales.jsonl;
  "outside money" in 24 h = wallet change - (open revenue x .99 - 210 x open sales) + stock bought; for a shop
  with sealed sales it also holds their revenue, so it is only a flag (a large value with few sales = transfers).
Made 12-05 19:10 after yeonsong2's faucet refill showed that wallet alone can mislead.
"""
import collections, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
C = sys.argv[1].rstrip("/")
TOP = int(sys.argv[2]) if len(sys.argv) > 2 else 12
ME = "jiseokkk"


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=90))


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return json.load(urllib.request.urlopen(req, timeout=20))["result"]


def block_ts(n):
    return int(rpc("eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)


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
t_led = L[-1]["ts"]

url2name, addr = {}, {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop":
        addr[d["name"]] = d.get("pubkey")
        if d.get("url"):
            url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda d: url2name.get((d.get("shop") or "").rstrip("/"), d.get("shop"))
board = {s["name"]: s for s in get("/api/board")["shops"]}

head = int(rpc("eth_blockNumber", []), 16)
t_now = block_ts(head)
lo, hi = 0, head
while lo < hi:
    mid = (lo + hi + 1) // 2
    if block_ts(mid) <= t_now - 86400:
        lo = mid
    else:
        hi = mid - 1
b24 = lo

names = sorted(n for n in addr if addr[n])
with ThreadPoolExecutor(8) as ex:
    w_now = dict(zip(names, ex.map(lambda n: int(rpc("eth_getBalance", [addr[n], hex(head)]), 16) / 1e15, names)))
    w_24 = dict(zip(names, ex.map(lambda n: int(rpc("eth_getBalance", [addr[n], hex(b24)]), 16) / 1e15, names)))

S = collections.defaultdict(collections.Counter)
buyers24 = collections.defaultdict(set)
for e in L:
    d, k = e["data"], e["kind"]
    recent = e["ts"] > t_led - 86400
    if k == "settle":
        n = shop_of(d)
        S[n]["units_all"] += 1
        if recent:
            S[n]["units24"] += 1
            if d.get("buyer"):
                buyers24[n].add(d["buyer"])
            if d.get("amount") is not None and not d.get("sealed"):
                S[n]["open24"] += 1
                S[n]["rev_open24"] += d["amount"]
            else:
                S[n]["sealed24"] += 1
    elif k == "supply" and recent:
        n = d.get("shop") if d.get("shop") in addr else shop_of(d)
        S[n]["bought_units24"] += d.get("qty", 0)
        S[n]["bought24"] += d.get("total", 0)
    elif k == "expire" and recent:
        n = d.get("shop") if d.get("shop") in addr else shop_of(d)
        S[n]["expired24"] += d.get("cost", 0)
mkt24 = sum(S[n]["units24"] for n in S)
R4 = __file__.rsplit("/analysis/", 1)[0]
for x in open(R4 + "/logs/sales.jsonl", encoding="utf-8"):   # our own buyers, sealed sales included
    try:
        x = json.loads(x)
    except ValueError:
        continue
    if x["ts"] > t_led - 86400 and x.get("ledger_data", {}).get("buyer"):
        buyers24[ME].add(x["ledger_data"]["buyer"])

rows = []
for n in names:
    s, b = S[n], board.get(n, {})
    chg = w_now[n] - w_24[n]
    outside = chg - (s["rev_open24"] * .99 - 210 * s["open24"]) + s["bought24"]
    rows.append(dict(name=n, board=b.get("rank"), alive=b.get("alive"), student=b.get("student"), wallet=w_now[n],
                     vs_start=w_now[n] - 5_000_000, chg24=chg, units24=s["units24"], units_all=s["units_all"],
                     share=100 * s["units24"] / max(1, mkt24), buyers24=len(buyers24[n]), rev_open24=s["rev_open24"],
                     sealed24=s["sealed24"], bought24=s["bought24"], bought_units24=s["bought_units24"],
                     expired24=s["expired24"], outside=outside))

print(f"chain {time.strftime('%m-%d %H:%M', time.localtime(t_now))} KST; ledger to {time.strftime('%m-%d %H:%M', time.localtime(t_led - SKEW))}; "
      f"{len(names)} shops; market units in 24 h: {mkt24}\n")
measures = [("wallet", "wallet now"), ("chg24", "24 h wallet change"), ("units24", "units sold 24 h"),
            ("units_all", "units sold, whole round"), ("buyers24", "distinct buyers 24 h"), ("bought24", "stock bought 24 h (credits)")]
print("## where jiseokkk stands")
me = next(r for r in rows if r["name"] == ME)
for key, label in measures:
    order = sorted(rows, key=lambda r: -r[key])
    pos = [r["name"] for r in order].index(ME) + 1
    print(f"- {label}: #{pos} of {len(rows)} ({me[key]:,.0f})")
print(f"- board: #{me['board']}; share of the market's 24 h units: {me['share']:.1f}%")

print(f"\n## all shops by wallet (top {TOP}; every shop with a board rank <= 12 is also listed)")
print("| wallet # | shop | board | wallet | vs start | 24 h change | units 24 h | units all | share 24 h | buyers 24 h | "
      "stock bought 24 h | expired 24 h | outside money 24 h (flag) |")
print("|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
for i, r in enumerate(sorted(rows, key=lambda r: -r["wallet"]), 1):
    if i > TOP and not (r["board"] and r["board"] <= 12):
        continue
    flag = (f"{r['outside']:+,.0f}" + (" ← transfers?" if abs(r["outside"]) > 1_000_000 else "")) if not r["sealed24"] else f"sealed {r['sealed24']} of {r['units24']}"
    print(f"| {i} | {r['name']}{'' if r['alive'] else ' (꺼짐)'}{'' if r['student'] is not False else ' (학생 아님)'} | "
          f"{r['board'] or '-'} | {r['wallet']:,.0f} | {r['vs_start']:+,.0f} | {r['chg24']:+,.0f} | {r['units24']} | "
          f"{r['units_all']} | {r['share']:.1f}% | {r['buyers24'] if (not r['sealed24'] or r['name'] == ME) else str(r['buyers24']) + '+?'} | {r['bought24']:,} ({r['bought_units24']}) | "
          f"{r['expired24']:,} | {flag} |")

for key, label in measures[1:5]:
    order = sorted(rows, key=lambda r: -r[key])[:8]
    print(f"\n## top 8 by {label}: " + "; ".join(f"{j}. {r['name']} {r[key]:,.0f} (board {r['board'] or '-'})"
                                               for j, r in enumerate(order, 1)))
