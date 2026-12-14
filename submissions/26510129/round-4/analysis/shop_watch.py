#!/usr/bin/env python3
"""What one competitor shop does, from public data only. Standard library.

    python analysis/shop_watch.py <shop name> <ledger cache json> [hours=72] > analysis/shop_watch-<name>-$(date +%m%d-%H%M).txt

Public data: the ledger (supply, settle, expire, broken), /api/shops (stock and reviews), /api/catalog, the shop's
agent card, the board recorder files (analysis/board_watch-*.jsonl) and the wallet on Maroo.
Prints: board rank by hour, cash flow and sales per 6-hour block, what it sells and at what price against
jiseokkk, its buyers (repeat share, overlap with ours), its stock now, and its agent card.
Made 12-06 17:40 after the user asked how seochanit climbed the board.
"""
import collections, glob, json, statistics, sys, time, urllib.request

MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}
NAME, CACHE = sys.argv[1], sys.argv[2]
HOURS = float(sys.argv[3]) if len(sys.argv) > 3 else 72
SKEW = 395


def get(url, timeout=60):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout))


def bal(addr):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [addr, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    return int(json.load(urllib.request.urlopen(req, timeout=20))["result"], 16) / 1e15


L = json.load(open(CACHE))
while True:
    page = get(f"{MARKET}/api/ledger?after={L[-1]['seq']}", 90)
    L += page
    if len(page) < 500:
        break
json.dump(L, open(CACHE, "w"), ensure_ascii=False)

url2name, me_urls, pubkey = {}, set(), None
for r in L:
    if r["kind"] == "join" and r["data"].get("role") == "shop":
        url2name[r["data"]["url"]] = r["data"]["name"]
        if r["data"]["name"] == NAME:
            me_urls.add(r["data"]["url"]); pubkey = r["data"]["pubkey"]
shop_of = lambda d: url2name.get(d.get("shop"), d.get("shop"))
now = L[-1]["ts"]
t0 = now - HOURS * 3600
loc = lambda t: time.localtime(t - SKEW)
hm = lambda t: time.strftime("%m-%d %H:%M", loc(t))
cat = {c["sku"]: c for c in get(MARKET + "/api/catalog")}
cname = lambda s: (cat.get(s, {}).get("name") or s)[:22]
print(f"{NAME}: ledger to {hm(now)} KST, window {HOURS:.0f} h; urls used {len(me_urls)}; pubkey {pubkey}")
try:
    print(f"wallet now {bal(pubkey):,.0f}")
except Exception as e:
    print("wallet: rpc failed", e)

print("\n## board rank by hour (analysis/board_watch-*.jsonl, KST)")
hours = collections.OrderedDict()
for f in sorted(glob.glob("analysis/board_watch-*.jsonl")):
    for x in open(f, encoding="utf-8"):
        try:
            x = json.loads(x)
        except ValueError:
            continue
        r = x["rank"].get(NAME)
        hours.setdefault(time.strftime("%m-%d %H", time.localtime(x["ts"])), []).append(r)
print("  " + " | ".join(f"{h[6:]}h {min(v, key=lambda z: z or 99)}-{max(v, key=lambda z: z or 0)}" if len(set(v)) > 1 else f"{h[6:]}h {v[0]}"
                        for h, v in hours.items()))

rows = [r for r in L if r["ts"] >= t0 and r["kind"] in ("supply", "settle", "expire", "broken")]
mine = [r for r in rows if shop_of(r["data"]) == NAME]
print(f"\n## per 6-hour block (KST): sales (open/sealed), revenue on open rows, stock bought, expired at cost, broken")
blk = collections.defaultdict(lambda: collections.Counter())
for r in mine:
    d, b = r["data"], time.strftime("%m-%d %H", loc(r["ts"] - (loc(r["ts"]).tm_hour % 6) * 3600))
    if r["kind"] == "settle":
        blk[b]["sales"] += 1
        if d.get("sku"):
            blk[b]["open"] += 1; blk[b]["rev"] += d.get("amount", 0)
        else:
            blk[b]["sealed"] += 1
    elif r["kind"] == "supply":
        blk[b]["bought"] += d.get("qty", 1); blk[b]["spent"] += d.get("total", 0)
    elif r["kind"] == "expire":
        blk[b]["expired"] += len(d.get("units", [])); blk[b]["exp_cost"] += d.get("cost", 0)
    else:
        blk[b]["broken"] += 1
for b in sorted(blk):
    c = blk[b]
    print(f"  {b}h  sales {c['sales']:3} ({c['open']} open/{c['sealed']} sealed) rev {c['rev']:>8,}  bought {c['bought']:3} for {c['spent']:>9,}"
          f"  expired {c['expired']} ({c['exp_cost']:,})  broken {c['broken']}")

sell = [r["data"] for r in mine if r["kind"] == "settle" and r["data"].get("sku")]
ours = collections.defaultdict(list)
for r in rows:
    if r["kind"] == "settle" and shop_of(r["data"]) == "jiseokkk" and r["data"].get("sku"):
        ours[r["data"]["sku"]].append(r["data"]["amount"])
print(f"\n## what it sells (open rows, {len(sell)} of {sum(1 for r in mine if r['kind'] == 'settle')}): units, median price, grades | jiseokkk median")
by = collections.defaultdict(list)
for d in sell:
    by[d["sku"]].append(d)
for s, v in sorted(by.items(), key=lambda kv: -len(kv[1])):
    g = collections.Counter(x.get("grade") for x in v)
    o = f"{statistics.median(ours[s]):,.0f} ({len(ours[s])})" if ours.get(s) else "-"
    print(f"  {cname(s):22} {len(v):3}  {statistics.median(x['amount'] for x in v):>8,.0f}  {dict(g)} | {o}")
bought = collections.Counter()
for r in mine:
    if r["kind"] == "supply":
        bought[r["data"]["sku"]] += r["data"].get("qty", 1)
print("\n## stock bought by sku: " + ", ".join(f"{cname(s)} {n}" for s, n in bought.most_common(20)))

buyers = collections.Counter(d.get("buyer") for d in sell)
our_buyers = {r["data"].get("buyer") for r in rows if r["kind"] == "settle" and shop_of(r["data"]) == "jiseokkk" and r["data"].get("buyer")}
rep = sum(n for b, n in buyers.items() if n > 1)
print(f"\n## buyers on open rows: {len(buyers)} distinct, {rep} of {len(sell)} sales by repeat buyers; "
      f"{len(set(buyers) & our_buyers)} of them also bought from jiseokkk in the window")
print("  top: " + ", ".join(f"{b} {n}" for b, n in buyers.most_common(8)))

sh = next((s for s in get(MARKET + "/api/shops")["shops"] if s["name"] == NAME), {})
st = sh.get("stock", {})
print(f"\n## stock now: {sum(st.values())} units over {len(st)} skus; reviews {len(sh.get('reviews', []))}")
print("  " + ", ".join(f"{cname(s)} {n}" for s, n in sorted(st.items(), key=lambda kv: -kv[1])))
for u in [sh.get("url")] if sh.get("url") else []:
    try:
        card = get(u + "/.well-known/agent-card.json", 20)
        print("\n## agent card\n" + json.dumps({k: card.get(k) for k in ("name", "description", "skills", "version")}, ensure_ascii=False)[:2500])
    except Exception as e:
        print("\n## agent card: not reachable", type(e).__name__)
