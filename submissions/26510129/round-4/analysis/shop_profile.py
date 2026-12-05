#!/usr/bin/env python3
"""One shop's whole Round 4 record from the public ledger and the chain. Read-only.

    python analysis/shop_profile.py <cache dir with ledger.json and catalog.json> <shop name> [wallet step hours=6]

- join rows (every role and time, URL, wallet address) and grant rows that name the shop or its address
- supply (stock bought) and settle (sales) per day: lots, units, credits; top SKUs with catalog name and list price;
  per SKU median sale price against median supply cost
- expire and broken rows, refunds marked in broken rows
- the shop wallet's balance on the chain every <step> hours since it joined (Maroo RPC at the block of that time),
  next to the ledger's sales minus purchases over the same step, so moves that are not trading stand out
- its board entry now (rank, card description, skills)
The ledger cache is brought up to date first (same as analysis/cash_daily.py). Made 12-05 18:40 for yeonsong2.
"""
import collections, json, statistics as st, sys, time, urllib.request

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
SKEW = 395
C, NAME = sys.argv[1].rstrip("/"), sys.argv[2]
STEP = float(sys.argv[3]) if len(sys.argv) > 3 else 6


def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=90))


def rpc(method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return json.load(urllib.request.urlopen(req, timeout=20))["result"]


def block_ts(n):
    return int(rpc("eth_getBlockByNumber", [hex(n), False])["timestamp"], 16)


def block_at(t, hi):
    lo = 0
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
cat = {i["sku"]: i for i in json.load(open(C + "/catalog.json", encoding="utf-8"))}
day = lambda t: time.strftime("%m-%d", time.localtime(t - SKEW))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t - SKEW))
cname = lambda k: (cat.get(k, {}).get("name") or k)[:34]

joins = [e for e in L if e["kind"] == "join" and e["data"].get("name") == NAME]
urls = {e["data"]["url"].rstrip("/") for e in joins if e["data"].get("url")}
addrs = {e["data"].get("pubkey") for e in joins if e["data"].get("pubkey")}
mine = lambda d: (d.get("shop") or "").rstrip("/") in urls or d.get("shop") == NAME
print(f"# {NAME}\n\n## joins")
for e in joins:
    d = e["data"]
    print(f"- {hm(e['ts'])} role {d.get('role')} url {d.get('url')} wallet {d.get('pubkey')} "
          f"{ {k: v for k, v in d.items() if k not in ('name', 'role', 'url', 'pubkey', 'card')} }")
grants = [e for e in L if e["kind"] == "grant" and (NAME in json.dumps(e["data"], ensure_ascii=False) or
                                                    any(a and a in json.dumps(e["data"]) for a in addrs))]
print(f"\n## grants naming the shop: {len(grants)}")
for e in grants:
    print(f"- {hm(e['ts'])} {json.dumps(e['data'], ensure_ascii=False)[:300]}")

sup = [e for e in L if e["kind"] == "supply" and mine(e["data"])]
sel = [e for e in L if e["kind"] == "settle" and mine(e["data"])]
exp = [e for e in L if e["kind"] == "expire" and mine(e["data"])]
brk = [e for e in L if e["kind"] == "broken" and mine(e["data"])]
print("\n## per day: stock bought | sales (sealed = private, item hidden) | expired | broken")
D = collections.defaultdict(lambda: collections.Counter())
for e in sup:
    D[day(e["ts"])]["lots"] += 1
    D[day(e["ts"])]["units_in"] += e["data"].get("qty", 0)
    D[day(e["ts"])]["spent"] += e["data"].get("total", 0)
for e in sel:
    D[day(e["ts"])]["sold"] += 1
    D[day(e["ts"])]["sealed"] += bool(e["data"].get("sealed"))
    D[day(e["ts"])]["revenue"] += e["data"].get("amount", 0) or 0
for e in exp:
    D[day(e["ts"])]["expired"] += len(e["data"].get("skus") or [1])
    D[day(e["ts"])]["expired_cost"] += e["data"].get("cost", 0)
for e in brk:
    D[day(e["ts"])]["broken"] += 1
print("| day | lots | units in | spent | sold | sealed | revenue (open sales) | expired (cost) | broken |")
print("|---|---:|---:|---:|---:|---:|---:|---:|---:|")
for k in sorted(D):
    c = D[k]
    print(f"| {k} | {c['lots']} | {c['units_in']} | {c['spent']:,} | {c['sold']} | {c['sealed']} | {c['revenue']:,} | "
          f"{c['expired']} ({c['expired_cost']:,}) | {c['broken']} |")

print("\n## SKUs: bought vs sold (open sales only carry the SKU and amount)")
bq, bc, sq, sp, gr = (collections.Counter(), collections.defaultdict(list), collections.Counter(),
                      collections.defaultdict(list), collections.defaultdict(collections.Counter))
for e in sup:
    d = e["data"]
    bq[d.get("sku")] += d.get("qty", 0)
    bc[d.get("sku")] += [d["total"] / max(1, d.get("qty", 1))] * d.get("qty", 0)
for e in sel:
    d = e["data"]
    if d.get("sku"):
        sq[d["sku"]] += 1
        sp[d["sku"]].append(d.get("amount", 0))
        gr[d["sku"]][d.get("grade")] += 1
print("| SKU | name | list price | kind | units bought | median cost | units sold (open) | median price | grades | margin/unit |")
print("|---|---|---:|---|---:|---:|---:|---:|---|---:|")
for k in sorted(set(bq) | set(sq), key=lambda k: -(sum(bc[k]) + sum(sp[k]))):
    mc = st.median(bc[k]) if bc[k] else None
    mp = st.median(sp[k]) if sp[k] else None
    m = f"{mp * .99 - 210 - mc:,.0f}" if mc and mp else "-"
    print(f"| {k} | {cname(k)} | {cat.get(k, {}).get('list_price', '-')} | {cat.get(k, {}).get('kind', '-')} | {bq[k]} | "
          f"{mc or 0:,.0f} | {sq[k]} | {mp or 0:,.0f} | {dict(gr[k])} | {m} |")
buyers = collections.Counter(e["data"].get("buyer") for e in sel)
print(f"\nbuyers: {len(buyers)} distinct; top {buyers.most_common(8)}")
if brk:
    print("broken rows:", [(hm(e["ts"]), cname(e["data"].get("item")), e["data"].get("refunded")) for e in brk][:12])

print(f"\n## wallet on the chain every {STEP:g} h (credits = wei / 1e15) and ledger trading over the same step")
head = int(rpc("eth_blockNumber", []), 16)
t_now = block_ts(head)
t0 = min(e["ts"] for e in joins) - SKEW if joins else t_now - 4 * 86400
addr = next(iter(addrs), None)
if addr:
    print("| time (KST) | wallet | change | sales in step (open) | stock bought in step | change not explained by open sales - purchases |")
    print("|---|---:|---:|---:|---:|---:|")
    prev, tp = None, None
    t = t0
    while t <= t_now + 1:
        b = block_at(t, head)
        w = int(rpc("eth_getBalance", [addr, hex(b)]), 16) / 1e15
        if prev is not None:
            s_in = sum((e["data"].get("amount", 0) or 0) * .99 - 210 for e in sel if tp <= e["ts"] - SKEW < t)
            s_n = sum(1 for e in sel if tp <= e["ts"] - SKEW < t)
            b_out = sum(e["data"].get("total", 0) for e in sup if tp <= e["ts"] - SKEW < t)
            print(f"| {time.strftime('%m-%d %H:%M', time.localtime(t))} | {w:,.0f} | {w - prev:+,.0f} | {s_n} ({s_in:,.0f}) | "
                  f"{b_out:,} | {w - prev - s_in + b_out:+,.0f} |")
        else:
            print(f"| {time.strftime('%m-%d %H:%M', time.localtime(t))} | {w:,.0f} | | | | |")
        prev, tp = w, t
        t = min(t + STEP * 3600, t_now) if t < t_now else t_now + 2

board = {s["name"]: s for s in get("/api/board")["shops"]}
b = board.get(NAME)
print("\n## board entry now")
if b:
    print(f"rank {b.get('rank')}, alive {b.get('alive')}, joined {hm(b.get('joined', 0) + SKEW)}, student {b.get('student')}, owner {(b.get('owner') or {}).get('login')}")
    card = b.get("card") or {}
    print("card:", (card.get("description") or "")[:600])
    print("skills:", [s.get("name") for s in card.get("skills") or []])
else:
    print("not on the board")
