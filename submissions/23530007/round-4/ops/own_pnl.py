#!/usr/bin/env python3
"""Our own P&L (12-05). The public ledger has shown our sales sealed (no amount) since 11-28, so ops/pnl.py and every
margin number read from the ledger miss them. This reads our own record instead.

    .venv/bin/python ops/own_pnl.py                 net per window: last 6, 24, 24-48, 48-72 h (bands of price over cost)
    .venv/bin/python ops/own_pnl.py --lines 24      the worst and best product lines of the last 24 h
    .venv/bin/python ops/own_pnl.py --bands 30 6    food units bought 30-6 h ago, by hours to grade C when bought

Sales: state/sales_private.jsonl (unit, amount, shop_fee, grade, expires_at). Unit cost and purchase time: the ledger's
supply rows (lot total / units: a mixed-grade lot is averaged). Expiry: the ledger's expire rows. `storage` on a supply
row is the accrued storage charge for the goods we hold, collected with any supply payment; it is shown as its own line.
Net = sales - cost of the sold units - fees - cost of expired units - storage."""
import collections
import json
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import status as S  # noqa: E402

C_LINE = 0.45


def load(cfg):
    db = sqlite3.connect(f"file:{cfg['state_dir']}/market.db?mode=ro", uri=True)
    cat = {s: (n, lp, k, h) for s, n, lp, k, h in db.execute("select sku,name,list_price,kind,shelf_hours from catalog")}
    me = cfg["name"]
    unit, buys, exps = {}, [], []
    for t, k, x in db.execute("select ts,kind,data from ledger where kind in ('supply','expire') and round>=4 order by ts"):
        d = json.loads(x)
        if d.get("shop") != me:
            continue
        if k == "supply":
            us = d.get("units") or []
            c = d.get("total", 0) / max(len(us), 1)
            for u in us:
                unit[u] = {"cost": c, "sku": d.get("sku"), "bought": t, "exp": None, "out": None}
            buys.append({"t": t, "sku": d.get("sku"), "total": d.get("total", 0), "n": len(us), "storage": d.get("storage", 0) or 0})
        else:
            for u in d.get("units") or []:
                if u in unit and unit[u]["out"] is None:
                    unit[u]["exp"], unit[u]["out"] = t, ("expired", t)
                    exps.append({"t": t, "sku": unit[u]["sku"], "cost": unit[u]["cost"]})
    db.close()
    sales = []
    p = cfg["dir"] / "state" / "sales_private.jsonl"
    with open(p, encoding="utf-8") as f:
        for line in f:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if r.get("kind") != "settle":
                continue
            for raw in (r.get("data") or {}).get("raw") or []:
                d = raw.get("data") or {}
                u = d.get("unit")
                if "amount" not in d or u not in unit:
                    continue
                amt = int(d["amount"])
                fee = int(d.get("shop_fee") or (amt // 100 + 210))
                unit[u]["exp"] = d.get("expires_at")
                unit[u]["out"] = ("sold", r["ts"], amt, fee, d.get("grade"))
                sales.append({"t": r["ts"], "sku": d.get("sku"), "amt": amt, "fee": fee, "cost": unit[u]["cost"], "grade": d.get("grade")})
    return {"cat": cat, "unit": unit, "buys": buys, "exps": exps, "sales": sales}


BANDS = ((0, 0.55, "<=0.55 x cost"), (0.55, 0.85, "0.55-0.85"), (0.85, 0.995, "0.85-0.995"), (0.995, 1.045, "at cost"),
         (1.045, 1.10, "1.045-1.10"), (1.10, 1.25, "1.10-1.25"), (1.25, 99, ">1.25"))


def window(d, now, h0, h1):
    """Numbers of the window (now - h0 h, now - h1 h]."""
    a, b = now - h0 * 3600, now - h1 * 3600
    ss = [s for s in d["sales"] if a < s["t"] <= b]
    rev, fee, cogs = sum(s["amt"] for s in ss), sum(s["fee"] for s in ss), sum(s["cost"] for s in ss)
    ex = [e for e in d["exps"] if a < e["t"] <= b]
    bu = [x for x in d["buys"] if a < x["t"] <= b]
    exc, st = sum(e["cost"] for e in ex), sum(x["storage"] for x in bu)
    day = 24.0 / (h0 - h1)
    bands = []
    for lo, hi, lab in BANDS:
        g = [s for s in ss if lo < s["amt"] / max(s["cost"], 1) <= hi]
        bands.append((lab, len(g), sum(s["amt"] for s in g), sum(s["amt"] - s["fee"] - s["cost"] for s in g)))
    return {"sales": len(ss), "rev": rev, "gross": rev - cogs, "fees": fee, "expiry": exc, "expired_units": len(ex), "storage": st,
            "net": rev - cogs - fee - exc - st, "net_day": (rev - cogs - fee - exc - st) * day, "rev_day": rev * day,
            "margin_after_fee": (rev - cogs - fee) / rev if rev else 0.0, "buys_day": sum(x["total"] for x in bu) * day,
            "lots": len(bu), "bands": bands, "_sales": ss, "_exps": ex}


def lines(d, w):
    by = collections.defaultdict(lambda: [0, 0.0, 0, 0.0])          # sold, net after fee, expired units, expired cost
    for s in w["_sales"]:
        r = by[s["sku"]]
        r[0] += 1
        r[1] += s["amt"] - s["fee"] - s["cost"]
    for e in w["_exps"]:
        by[e["sku"]][2] += 1
        by[e["sku"]][3] += e["cost"]
    return sorted(((r[1] - r[3], sku, r) for sku, r in by.items()), key=lambda x: x[0])


def to_c(d, now, h0, h1):
    """Food units bought in (now - h0 h, now - h1 h], by hours to grade C at purchase: [(label, n, cost, sold, net, expired, result)]."""
    a, b = now - h0 * 3600, now - h1 * 3600
    cls = ((0, 3, "<3 h to C"), (3, 6, "3-6 h"), (6, 12, "6-12 h"), (12, 24, "12-24 h"), (24, 48, "24-48 h"), (48, 1e9, "48 h+"))
    acc = collections.defaultdict(lambda: [0, 0.0, 0, 0.0, 0, 0.0])
    for u in d["unit"].values():
        k = d["cat"].get(u["sku"])
        if not (a < u["bought"] <= b) or not k or k[2] != "food" or not k[3]:
            continue
        if u["exp"] is None or u["out"] is None:
            lab = "still held"
        else:
            hc = max((u["exp"] - u["bought"]) / 3600.0 - C_LINE * k[3], 0.0)
            lab = next(l for lo, hi, l in cls if lo <= hc < hi)
        r = acc[lab]
        r[0] += 1
        r[1] += u["cost"]
        if u["out"] and u["out"][0] == "sold":
            r[2] += 1
            r[3] += u["out"][2] - u["out"][3] - u["cost"]
        elif u["out"]:
            r[4] += 1
            r[5] += u["cost"]
    return [(lab, *acc[lab], acc[lab][3] - acc[lab][5]) for lab in [l for _, _, l in cls] + ["still held"] if lab in acc]


def main(argv):
    cfg = S.config()
    d = load(cfg)
    now = time.time()
    if argv[:1] == ["--bands"]:
        h0, h1 = (float(argv[1]), float(argv[2])) if len(argv) >= 3 else (30.0, 6.0)
        print(f"food units bought {h0:g}-{h1:g} h ago, by hours to grade C when bought")
        for lab, n, cost, sold, net, exp, expc, res in to_c(d, now, h0, h1):
            print(f"  {lab:12s} bought {n:4d} (cost {cost:>10,.0f}) | sold {sold:4d} net {net:>9,.0f} | expired {exp:3d} ({expc:>8,.0f}) | "
                  f"result {res:>9,.0f} = {res / cost if cost else 0:+.1%} of cost")
        return
    if argv[:1] == ["--lines"]:
        h = float(argv[1]) if len(argv) >= 2 else 24.0
        w = window(d, now, h, 0)
        rows = lines(d, w)
        name = lambda s: ((d["cat"].get(s) or ("?",))[0] or "?")[:22]
        for title, part in (("worst", rows[:15]), ("best", rows[-10:][::-1])):
            print(f"{title} lines of the last {h:g} h (net after fees minus expiry)")
            for tot, sku, r in part:
                print(f"  {sku} {name(sku):22s} sold {r[0]:3d} net {r[1]:>9,.0f} | expired {r[2]:2d} ({r[3]:>8,.0f}) | {tot:>9,.0f}")
        return
    for h0, h1 in ((6, 0), (24, 0), (48, 24), (72, 48)):
        w = window(d, now, h0, h1)
        print(f"{h0:g}-{h1:g} h ago: {w['sales']} sales, revenue {w['rev']:,.0f} | gross {w['gross']:,.0f} - fees {w['fees']:,.0f} - expiry "
              f"{w['expiry']:,.0f} ({w['expired_units']} u) - storage {w['storage']:,.0f} = NET {w['net']:,.0f} ({w['net_day']:,.0f} a day) | "
              f"margin after fee {w['margin_after_fee']:.1%} | buys {w['buys_day']:,.0f} a day")
        if (h0, h1) in ((6, 0), (24, 0)):
            for lab, n, rev, net in w["bands"]:
                if n:
                    print(f"     price/cost {lab:13s} {n:4d} sales, revenue {rev:>10,.0f}, net after fee {net:>9,.0f}")


if __name__ == "__main__":
    main(sys.argv[1:])
