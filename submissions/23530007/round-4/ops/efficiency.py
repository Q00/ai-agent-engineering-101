#!/usr/bin/env python3
"""Food efficiency metrics, ours vs SUNGJINHO (owner 11-29 16:50: "얼마나 효율적으로 잘 관리하고 잘 파느냐"; targets set
16:55 "쭉 해봐 목표에 맞춰서"; stock-out rate dropped by the owner as not the problem).

    .venv/bin/python ops/efficiency.py            print the last 24 h (and 6 h) metrics
    .venv/bin/python ops/efficiency.py --mark     also append a row to logs/efficiency.jsonl (watch does this hourly)

Food = catalog list price under 30,000. From the market ledger (supply, settle, expire) and the shops table:
  replenish   units bought / units sold                       target ~1.0 (SUNGJINHO 1.11 on 11-29)
  turnover    cost of food sold per day / food stock cost now  target >= 2.5 (SUNGJINHO 2.75)
  waste       expired cost / bought cost                      target ~3% (SUNGJINHO 3.1%)
  c_new       our units that turned C in the window: read from state/a2a_inv.json snapshots kept by --mark in
              state_dir/eff_grades.json (unit -> grade); a unit seen as A/B before and C now counts once.
"""
import argparse
import collections
import json
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import market_db  # noqa: E402
import status as S  # noqa: E402

TARGETS = {"replenish": (0.95, 1.15), "turnover": 2.5, "waste": 0.03}
SHOPS = ("yms979", "SUNGJINHO")


def metrics(cfg, hours=24.0):
    con = market_db.connect(cfg)
    now = time.time()
    t0 = now - hours * 3600
    cat = {s: lp for s, lp in con.execute("select sku, list_price from catalog")}
    food = lambda s: s in cat and (cat[s] or 0) < 30000  # noqa: E731
    url2name = {u.rstrip("/"): n for n, u in con.execute("select name, url from shops") if u}
    ucost = {sh: collections.defaultdict(list) for sh in SHOPS}
    out = {sh: collections.Counter() for sh in SHOPS}
    for ts, d in con.execute("select ts, data from ledger where ts > ? and kind = 'supply'", (now - 3 * 86400,)):
        d = json.loads(d)
        sh, s = d.get("shop"), d.get("sku")
        if sh in out and food(s):
            q = d.get("qty") or 1
            ucost[sh][s].append(d["total"] / q)
            if ts > t0:
                out[sh]["bought_u"] += q
                out[sh]["bought_cost"] += d["total"]
    for (d,) in con.execute("select data from ledger where ts > ? and kind = 'settle'", (t0,)):
        d = json.loads(d)
        sh, s = url2name.get(str(d.get("shop", "")).rstrip("/")), d.get("sku")
        if sh in out and food(s):
            c = ucost[sh].get(s)
            out[sh]["sold_u"] += 1
            out[sh]["sold_C"] += d.get("grade") == "C"
            out[sh]["cogs"] += (sum(c) / len(c)) if c else d.get("amount", 0) * 0.75
    for (d,) in con.execute("select data from ledger where ts > ? and kind = 'expire'", (t0,)):
        d = json.loads(d)
        if d.get("shop") in out:
            out[d["shop"]]["exp_cost"] += d.get("cost", 0)
            out[d["shop"]]["exp_u"] += len(d.get("units") or [])
    res = {}
    for sh in SHOPS:
        row = con.execute("select stock from shops where name = ? order by ts desc limit 1", (sh,)).fetchone()
        st = json.loads(row[0]) if row and row[0] else {}
        stock = sum(n * ((sum(ucost[sh][s]) / len(ucost[sh][s])) if ucost[sh].get(s) else (cat[s] or 0) * 0.5)
                    for s, n in st.items() if food(s))
        o = out[sh]
        res[sh] = {"replenish": round(o["bought_u"] / max(o["sold_u"], 1), 2),
                   "turnover": round(o["cogs"] * (24 / hours) / max(stock, 1), 2),
                   "waste": round(o["exp_cost"] / max(o["bought_cost"], 1), 3),
                   "sold": o["sold_u"], "sold_C": o["sold_C"], "bought": o["bought_u"], "expired": o["exp_u"],
                   "stock_cost": int(stock), "stock_units": sum(n for s, n in st.items() if food(s))}
    return res


def grade_track(cfg, mark):
    """Our food units by grade now, and how many turned C since the last --mark."""
    inv = (S.read_json(Path(cfg["dir"]) / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}
    units = [u for u in inv.get("units") or [] if (u.get("list_price") or 0) < 30000]
    now = {u["unit"]: u.get("grade") for u in units}
    p = cfg["state_dir"] / "eff_grades.json"
    prev = S.read_json(p, {}) or {}
    before = prev.get("units") or {}
    turned = sum(1 for k, g in now.items() if g == "C" and before.get(k) in ("A", "B"))
    by = collections.Counter(now.values())
    if mark:
        p.write_text(json.dumps({"at": time.time(), "units": now}) + "\n", encoding="utf-8")
    return {"A": by.get("A", 0), "B": by.get("B", 0), "C": by.get("C", 0), "turned_C": turned,
            "since_h": round((time.time() - prev.get("at", time.time())) / 3600, 1) if prev else None}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mark", action="store_true")
    a = ap.parse_args()
    cfg = S.config()
    r24, r6 = metrics(cfg, 24), metrics(cfg, 6)
    g = grade_track(cfg, a.mark)
    row = {"t": int(time.time()), "h24": r24, "h6": r6, "grades": g}
    for sh in SHOPS:
        x, y = r24[sh], r6[sh]
        print(f"{sh:10} 24h 매입/판매 {x['replenish']:.2f} 회전 {x['turnover']:.2f}/일 폐기율 {x['waste']:.1%} "
              f"판매 {x['sold']} (C {x['sold_C']}) 재고 {x['stock_cost']:,}원 {x['stock_units']}개 | "
              f"6h 매입/판매 {y['replenish']:.2f} 회전 {y['turnover']:.2f} 폐기율 {y['waste']:.1%} 판매 {y['sold']}")
    print(f"우리 식품 등급: A {g['A']} B {g['B']} C {g['C']} · 지난 기록 뒤 C로 떨어진 것 {g['turned_C']}개 ({g['since_h']} h)")
    print(f"목표: 매입/판매 {TARGETS['replenish'][0]}-{TARGETS['replenish'][1]}, 회전 >= {TARGETS['turnover']}, 폐기율 <= {TARGETS['waste']:.0%}")
    if a.mark:
        with open(Path(cfg["dir"]) / "logs" / "efficiency.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
