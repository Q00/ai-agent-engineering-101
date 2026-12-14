#!/usr/bin/env python3
"""What does the Round 4 board rank by, and which products leave cash? Public data only, standard library.

    python score_and_demand.py > score-$(date +%m%d-%H%M).md

1. The board publishes ranks only; the order comes from the operator's private scorer (market/server.py,
   ranked_view: MARKET_SCORER). This fits the published ranks against what anyone can measure for each shop:
   wallet on Maroo (cash), stock still listed (at its recent unit cost), deals and revenue on the ledger.
2. The last hours of the ledger by SKU: deals, sellers, median price, recent unit cost, cash left per deal after the
   shop's fee (1% + 210 credits).
"""
import collections
import json
import statistics as st
import sys
import time
import urllib.request

MARKET = "https://market.ourolabs.ai"
RPC = "https://rpc-testnet.maroo.io"
UA = {"user-agent": "market-study/1.0"}          # the Maroo RPC answers 403 to Python's default User-Agent
HOURS = float(sys.argv[1]) if len(sys.argv) > 1 else 6.0


def get(path):
    with urllib.request.urlopen(urllib.request.Request(MARKET + path, headers=UA), timeout=60) as r:
        return json.load(r)


def balance(address):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance", "params": [address, "latest"]}).encode()
    req = urllib.request.Request(RPC, data=body, headers=dict(UA, **{"content-type": "application/json"}))
    with urllib.request.urlopen(req, timeout=20) as r:
        return int(json.load(r)["result"], 16) / 10 ** 15


def ledger():
    out, after = [], 0
    while True:
        page = get(f"/api/ledger?after={after}")
        out += page
        if len(page) < 500:
            return [e for e in out if e.get("round") == 4]
        after = page[-1]["seq"]


def pct(vals):
    n = len(vals)
    return [(sum(w < v for w in vals) + 0.5 * (sum(w == v for w in vals) - 1)) / (n - 1) for v in vals]


def spearman(xs, ys):
    def rk(v):
        order, r = sorted(range(len(v)), key=lambda i: v[i]), [0] * len(v)
        for pos, i in enumerate(order):
            r[i] = pos
        return r
    a, b = rk(xs), rk(ys)
    m = (len(a) - 1) / 2
    return sum((x - m) * (y - m) for x, y in zip(a, b)) / (sum((x - m) ** 2 for x in a) * sum((y - m) ** 2 for y in b)) ** 0.5


def main():
    L = ledger()
    board, live = get("/api/board"), {s["name"]: s for s in get("/api/shops")["shops"]}
    catalog = {c["sku"]: c for c in get("/api/catalog")}
    t1 = L[-1]["ts"]
    pubkey, url2name = {}, {}
    for e in L:
        d = e["data"]
        if e["kind"] == "join" and d.get("role") == "shop":
            pubkey[d["name"]] = d["pubkey"]
            if d.get("url"):
                url2name[d["url"].rstrip("/")] = d["name"]
    cost = collections.defaultdict(list)
    for e in L:
        d = e["data"]
        if e["kind"] == "supply" and d["qty"] and e["ts"] >= t1 - 24 * 3600:
            cost[d["sku"]].append((d["total"] - (d.get("storage") or 0) - (d.get("fees") or 0)) / d["qty"])

    def unit_cost(sku):
        return st.mean(cost[sku]) if cost[sku] else (catalog.get(sku, {}).get("list_price") or 0) * 0.5

    deals, revenue = collections.Counter(), collections.Counter()
    for e in L:
        if e["kind"] == "settle":
            n = url2name.get((e["data"].get("shop") or "").rstrip("/"), e["data"].get("shop"))
            deals[n] += 1
            revenue[n] += e["data"].get("amount") or 0
    rows = []
    for s in board["shops"]:
        if s.get("rank") is None or s["name"] not in pubkey:
            continue
        try:
            w = balance(pubkey[s["name"]]) - 5_000_000
        except Exception:
            continue
        stock = sum(q * unit_cost(k) for k, q in ((live.get(s["name"]) or {}).get("stock") or {}).items())
        rows.append({"name": s["name"], "rank": s["rank"], "cash": w, "book": w + stock, "stock": stock,
                     "deals": deals[s["name"]], "revenue": revenue[s["name"]]})
    target = [-r["rank"] for r in rows]
    p = print
    p(f"# Round 4 board and demand, {time.strftime('%Y-%m-%d %H:%M', time.localtime(t1))} KST\n")
    p(f"## 1. What the rank follows ({len(rows)} ranked shops)\n")
    p("| measure | Spearman with rank |\n|---|---:|")
    for k in ("cash", "book", "stock", "deals", "revenue"):
        p(f"| {k} | {spearman(target, [r[k] for r in rows]):+.3f} |")
    P = {k: pct([r[k] for r in rows]) for k in ("cash", "book", "deals", "revenue")}
    fits = []
    for a in range(11):
        for b in range(11 - a):
            for base in ("cash", "book"):
                for act in ("deals", "revenue"):
                    s = [a / 10 * P[base][i] + b / 10 * P[act][i] for i in range(len(rows))]
                    fits.append((spearman(target, s), f"{a / 10:.1f} x pct({base}) + {b / 10:.1f} x pct({act})"))
    fits.sort(reverse=True)
    p("\nBest percentile mixes:\n")
    for sc, f in fits[:4]:
        p(f"- {f}: {sc:.3f}")
    p("\n| rank | shop | cash vs 5M | stock at cost | deals | revenue |\n|---:|---|---:|---:|---:|---:|")
    for r in sorted(rows, key=lambda r: r["rank"]):
        p(f"| {r['rank']} | {r['name']} | {r['cash']:+,.0f} | {r['stock']:,.0f} | {r['deals']} | {r['revenue']:,} |")

    t0 = t1 - HOURS * 3600
    S = [e["data"] for e in L if e["kind"] == "settle" and e["ts"] >= t0 and e["data"].get("sku")]
    by = collections.defaultdict(list)
    for d in S:
        by[d["sku"]].append(d)
    p(f"\n## 2. The last {HOURS:g} hours by product ({len(S) / HOURS:.0f} open settles an hour)\n")
    p("Cash per deal = median price - 1% - 210 - recent unit cost.\n")
    p("| deals | shops | product | shelf h | list | median | median/list | unit cost | cash per deal |")
    p("|---:|---:|---|---:|---:|---:|---:|---:|---:|")
    out = []
    for sku, ds in by.items():
        c = catalog.get(sku, {})
        mp = st.median(d["amount"] for d in ds)
        uc = unit_cost(sku)
        out.append((len(ds), len({d["shop"] for d in ds}), c.get("name", sku)[:34], c.get("shelf_hours"),
                    c.get("list_price") or 0, mp, uc, mp - mp * 0.01 - 210 - uc))
    for r in sorted(out, reverse=True)[:25]:
        p(f"| {r[0]} | {r[1]} | {r[2]} | {r[3] or '-'} | {r[4]:,} | {r[5]:,.0f} | {r[5] / (r[4] or 1):.2f} | "
          f"{r[6]:,.0f} | {r[7]:+,.0f} |")


if __name__ == "__main__":
    main()
