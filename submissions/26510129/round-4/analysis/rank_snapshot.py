#!/usr/bin/env python3
"""One snapshot of every ranked shop: board rank, wallet, stock (from the ledger, unit by unit), flows. Read-only.

    python analysis/rank_snapshot.py <cache folder> [out.json]
"""
import collections, json, os, statistics as st, sys, time, urllib.request
MARKET, RPC = "https://market.ourolabs.ai", "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0", "content-type": "application/json"}
C = sys.argv[1].rstrip("/")            # cache folder: ledger.json, ledger-tail-now.json (analysis/standing.py --cache)
SKEW = 395
def get(p):
    return json.load(urllib.request.urlopen(urllib.request.Request(MARKET + p, headers=UA), timeout=90))
def bal(a):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [a, "latest"]}).encode()
    return int(json.load(urllib.request.urlopen(urllib.request.Request(RPC, data=body, headers=UA), timeout=20))["result"], 16) / 1e15
old = json.load(open(C + "/ledger.json")); tail = json.load(open(C + "/ledger-tail-now.json"))
after = (tail or old)[-1]["seq"]
while True:
    page = get(f"/api/ledger?after={after}"); tail += page
    if len(page) < 500: break
    after = page[-1]["seq"]
json.dump(tail, open(C + "/ledger-tail-now.json", "w"), ensure_ascii=False)
L = [e for e in old + tail if e.get("round") == 4]
board = get("/api/board"); shops = {s["name"]: s for s in get("/api/shops")["shops"]}
ranked = sorted((s for s in board["shops"] if s.get("rank")), key=lambda s: s["rank"])
url2name, pub, joined = {}, {}, {}
for e in L:
    d = e["data"]
    if e["kind"] == "join" and d.get("role") == "shop":
        pub[d["name"]] = d["pubkey"]; joined.setdefault(d["name"], e["ts"])
        if d.get("url"): url2name[d["url"].rstrip("/")] = d["name"]
shop_of = lambda u: url2name.get((u or "").rstrip("/"), "?")
t1 = L[-1]["ts"]
unit_cost, unit_shop, unit_sku = {}, {}, {}
F = collections.defaultdict(lambda: collections.Counter())
for e in L:
    d = e["data"]; k = e["kind"]
    if k == "supply" and d.get("qty"):
        n = d["shop"]; c = d["total"] / d["qty"]
        F[n]["supply"] += d["total"]; F[n]["storage"] += (d.get("storage") or 0); F[n]["fees"] += (d.get("fees") or 0); F[n]["lots"] += 1
        for h in (1, 6, 24):
            if e["ts"] > t1 - h * 3600: F[n][f"supply{h}"] += d["total"] + (d.get("storage") or 0) + (d.get("fees") or 0)
        for u in d.get("units") or []:
            if isinstance(u, str): unit_cost[u] = c; unit_shop[u] = n; unit_sku[u] = d["sku"]
    elif k == "settle":
        n = shop_of(d["shop"]); F[n]["deals"] += 1
        for h in (1, 6, 24):
            if e["ts"] > t1 - h * 3600: F[n][f"deals{h}"] += 1
        if d.get("sealed"): F[n]["sealed"] += 1
        else:
            F[n]["revenue"] += d["amount"]; F[n]["shop_fee"] += d.get("shop_fee") or 0
            for h in (1, 6, 24):
                if e["ts"] > t1 - h * 3600: F[n][f"rev{h}"] += d["amount"]
            u = d.get("unit")
            if u in unit_cost: F[n]["cogs"] += unit_cost.pop(u)
    elif k == "expire":
        for u in d.get("units") or []:
            if u in unit_cost: F[d["shop"]]["expired"] += unit_cost.pop(u)
        F[d["shop"]]["expired_n"] += len(d.get("units") or [])
    elif k == "broken":
        F[shop_of(d.get("shop"))]["broken"] += 1
    elif k == "grant":
        F[d.get("shop") or d.get("name") or "?"]["grant"] += d.get("amount") or d.get("credits") or 0
stock = collections.Counter(); stock_n = collections.Counter()
for u, c in unit_cost.items():
    stock[unit_shop[u]] += c; stock_n[unit_shop[u]] += 1
rows = []
for s in ranked:
    n = s["name"]
    try: w = bal(pub[n]) - 5e6
    except Exception: w = None
    f = F[n]; listed = sum((shops.get(n, {}).get("stock") or {}).values())
    rows.append(dict(rank=s["rank"], name=n, cash=w, stock=stock[n], stock_n=stock_n[n], listed=listed, sealed=f["sealed"], deals=f["deals"], revenue=f["revenue"],
                     supply=f["supply"], storage=f["storage"], fees=f["fees"], lots=f["lots"], expired=f["expired"], broken=f["broken"], grant=f["grant"],
                     deals1=f["deals1"], deals6=f["deals6"], deals24=f["deals24"], rev1=f["rev1"], rev6=f["rev6"], rev24=f["rev24"],
                     supply1=f["supply1"], supply6=f["supply6"], supply24=f["supply24"], joined=joined.get(n), alive=s.get("alive"), online=n in shops))
out = dict(ts=time.time(), ledger_ts=t1, rows=rows)
name = sys.argv[2] if len(sys.argv) > 2 else time.strftime("snap-%m%d-%H%M.json")
json.dump(out, open(name, "w"), ensure_ascii=False)
print(time.strftime("%H:%M:%S"), "saved", name, len(rows), "shops")
print("rank shop                    cash   stock@cost (units/listed)  book    deals  d24  d6  d1 | rev24K rev6K | sealed | expired | joined")
for r in rows[:16]:
    c = r["cash"] or 0
    print(f"{r['rank']:>3} {r['name'][:22]:<22} {c/1000:>+8.0f} {r['stock']/1000:>7.0f} ({r['stock_n']:>3}/{r['listed']:>3}) {(c+r['stock'])/1000:>+7.0f} {r['deals']:>6} {r['deals24']:>4} {r['deals6']:>3} {r['deals1']:>3} | {r['rev24']/1000:>6.0f} {r['rev6']/1000:>5.0f} | {r['sealed']:>5} | {r['expired']/1000:>5.0f} | {time.strftime('%m-%d %H:%M', time.localtime(r['joined']-SKEW)) if r['joined'] else '-'}")
