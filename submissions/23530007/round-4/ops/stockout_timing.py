#!/usr/bin/env python3
"""When, inside the ~20-minute gap between buying windows, does each item run out of A/B stock? (owner 12-04 12:30:
"매입 수량을 조금 줄여서 품절되는 타이밍을 재보자. 약 20분의 판매기간동안 언제쯤 품절되는지").

The A/B level of a SKU is rebuilt backwards from what is held now, our buys (state/buys.jsonl rows with took) and our
A/B sales (ledger settles), like depth.empty_share. For each window (the "win" stamp of the buys) the level right after
the window, and the minute after the window's first buy at which the level first reaches 0 before the next window.
Units that turn C or expire are not in the events, so a stock-out may come earlier than shown.

    .venv/bin/python ops/stockout_timing.py [hours=6] [top=12]
"""
import json
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import detect  # noqa: E402
import market_db  # noqa: E402
import status as S  # noqa: E402


def timing(hours=6.0, top=12, now=None):
    now = now or time.time()
    cfg = S.config()
    c = detect.Ctx(cfg)
    t0 = now - hours * 3600
    buys = [x for x in market_db.jsonl(cfg["dir"] / "state" / "buys.jsonl")[-20000:] if (x.get("t") or 0) >= t0]
    wins = sorted({int(x["win"]) for x in buys if str(x.get("win", "")).isdigit()})
    if len(wins) < 2:
        return {"windows": len(wins), "rows": []}
    inv = ((S.read_json(cfg["dir"] / "state" / "a2a_inv.json", {}) or {}).get("inv") or {}).get("units") or []
    held = Counter(u.get("sku") for u in inv if str(u.get("grade") or "")[:1] in ("A", "B"))
    ev = defaultdict(list)
    for x in buys:
        if x.get("took") and x.get("sku"):
            ev[x["sku"]].append((x["t"], int(x.get("qty") or 1)))
    sold = Counter()
    for ts, w, d in c.settles:
        s = c.sku(d)
        if w == c.me and ts >= t0 and s and str(d.get("grade") or "")[:1] in ("A", "B"):
            ev[s].append((ts, -1))
            sold[s] += 1
    rows = []
    for s, n_sold in sold.most_common(top):
        es = sorted(ev[s])
        lvl = held[s]                                   # walk back to the level at t0
        for t, dq in reversed(es):
            lvl = max(0, lvl - dq)
        timeline, cur = [(t0, lvl)], lvl
        for t, dq in es:
            cur = max(0, cur + dq)
            timeline.append((t, cur))
        per = []
        for a, b in zip(wins, wins[1:]):
            first_buy = min((t for t, dq in es if a <= t < a + 400 and dq > 0), default=a + 180)
            after = [v for t, v in timeline if t <= first_buy + 200][-1:]  # level once the window's buys are in
            start = after[0] if after else 0
            out = next((t for t, v in timeline if first_buy + 200 < t < b and v == 0), None)
            if start == 0:
                per.append(("empty", 0.0))
            elif out is None:
                per.append(("lasted", None))
            else:
                per.append(("out", (out - first_buy) / 60.0))
        mins = [m for k, m in per if k == "out"]
        rows.append({"sku": s, "name": str(c.name(s))[:18], "sold": n_sold, "windows": len(per),
                     "empty_at_open": sum(1 for k, _ in per if k == "empty"),
                     "ran_out": len(mins), "lasted": sum(1 for k, _ in per if k == "lasted"),
                     "median_min": round(statistics.median(mins), 1) if mins else None})
    gaps = [b - a for a, b in zip(wins, wins[1:])]
    return {"windows": len(wins), "gap_min": round(statistics.median(gaps) / 60.0, 1), "rows": rows}


if __name__ == "__main__":
    h = float(sys.argv[1]) if len(sys.argv) > 1 else 6
    k = int(sys.argv[2]) if len(sys.argv) > 2 else 12
    r = timing(h, k)
    print(f"{r['windows']} windows, gap {r.get('gap_min')} min")
    print("item | sold | windows | empty right after buying | ran out (median minute) | lasted to next window")
    for x in r["rows"]:
        print(f"{x['name']} | {x['sold']} | {x['windows']} | {x['empty_at_open']} | {x['ran_out']} ({x['median_min']}) | {x['lasted']}")
