#!/usr/bin/env python3
"""Our board rank next to our shelf by grade, per block of hours (owner 12-04 11:50: option 1, let C expire and watch rank).

    .venv/bin/python ops/shelf_rank.py [--since "12-03 12:00"] [--block 6]

Reads only what is already logged: logs/board.jsonl (rank, shelf, every ~10 min) and logs/efficiency.jsonl (hourly food
units by grade, units that turned C since the hour before, sales in the last 6 h). Per block (KST) it prints our mean
rank, best and worst, shelf, A/B/C, turned C and sold, plus the mean rank of the shops that were in the top 6 most often,
so a market-wide shift is not read as our own. At the end: rank-order correlation between our hourly rank and our C count
and shelf over the whole span (hourly points follow each other, so read it as a hint, not a test).
"""
import argparse
import collections
import datetime
import json
import statistics as st
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent
KST = datetime.timezone(datetime.timedelta(hours=9))
ME = "yms979"


def kst(t):
    return datetime.datetime.fromtimestamp(t, KST)


def spear(a, b):
    if len(a) < 5 or len(set(a)) < 2 or len(set(b)) < 2:
        return float("nan")

    def rnk(x):
        o = sorted(range(len(x)), key=lambda i: x[i])
        r = [0.0] * len(x)
        for p, i in enumerate(o):
            r[i] = p
        return r
    return st.correlation(rnk(a), rnk(b))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--since", default="12-03 12:00", help="KST, MM-DD HH:MM (year 2026)")
    ap.add_argument("--block", type=int, default=6, help="hours per row")
    a = ap.parse_args()
    t0 = datetime.datetime.strptime("2026-" + a.since, "%Y-%m-%d %H:%M").replace(tzinfo=KST).timestamp()

    hourly = {}                                   # hour -> (rank list, shelf list, rivals rank)
    top_count = collections.Counter()
    for line in open(DIR / "logs" / "board.jsonl", encoding="utf-8"):
        b = json.loads(line)
        if b["ts"] < t0:
            continue
        h = int(b["ts"] // 3600)
        row = hourly.setdefault(h, {"rank": [], "shelf": [], "riv": collections.defaultdict(list)})
        for s in b["shops"]:
            if not s.get("student") or s.get("rank") is None:
                continue
            if s["name"] == ME:
                row["rank"].append(s["rank"])
                row["shelf"].append(s.get("shelf") or 0)
            else:
                row["riv"][s["name"]].append(s["rank"])
                if s["rank"] <= 6:
                    top_count[s["name"]] += 1
    rivals = [n for n, _ in top_count.most_common(5)]

    eff = {}
    for line in open(DIR / "logs" / "efficiency.jsonl", encoding="utf-8"):
        e = json.loads(line)
        if e["t"] >= t0 and e.get("grades"):
            eff[int(e["t"] // 3600)] = e

    blocks = collections.OrderedDict()
    xs = []
    for h in sorted(hourly):
        r = hourly[h]
        if not r["rank"]:
            continue
        key = int((h * 3600 - t0) // (a.block * 3600))
        blocks.setdefault(key, []).append(h)
        g = (eff.get(h) or {}).get("grades")
        if g:
            xs.append((st.mean(r["rank"]), g["C"], st.mean(r["shelf"])))

    print(f"since {a.since} KST, {a.block} h blocks; rivals = most often in the top 6: {', '.join(rivals)}")
    print(f"{'block (KST)':17s} {'rank':>5s} {'best':>4s} {'worst':>5s} {'shelf':>5s} {'A':>3s} {'B':>3s} {'C':>4s} "
          f"{'->C':>3s} {'sold6h':>6s} {'rivals':>6s}")
    for key, hs in blocks.items():
        rk = [x for h in hs for x in hourly[h]["rank"]]
        sh = [x for h in hs for x in hourly[h]["shelf"]]
        effs = [eff[h] for h in hs if h in eff]
        last = effs[-1]["grades"] if effs else {}
        turned = sum(e["grades"].get("turned_C", 0) for e in effs)
        sold = (effs[-1].get("h6") or {}).get(ME, {}).get("sold") if effs else None
        riv = [x for h in hs for n in rivals for x in hourly[h]["riv"].get(n, [])]
        start = kst(hs[0] * 3600).strftime("%m-%d %H:%M")
        print(f"{start + f' +{len(hs)}h':17s} {st.mean(rk):5.2f} {min(rk):4d} {max(rk):5d} {st.mean(sh):5.0f} "
              f"{last.get('A', '-'):>3} {last.get('B', '-'):>3} {last.get('C', '-'):>4} {turned:3d} "
              f"{sold if sold is not None else '-':>6} {st.mean(riv) if riv else float('nan'):6.2f}")
    if xs:
        print(f"hourly rank vs C count: {spear([x[1] for x in xs], [x[0] for x in xs]):+.2f}, "
              f"vs shelf: {spear([x[2] for x in xs], [x[0] for x in xs]):+.2f} (n {len(xs)} hours; + = more C/shelf, worse rank)")


if __name__ == "__main__":
    main()
