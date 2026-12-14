#!/usr/bin/env python3
"""Numbers behind REPORT.md (Round 4, shop yms979), recomputed from the local market mirror and our own logs.

    python ops/report_numbers.py <market.db> logs/rank_track.jsonl

market.db is the ops mirror of the public market ledger (kinds supply / settle / expire) and /api/village feelings;
rank_track.jsonl is the board-rank log that ops/rank_track.py writes every ~10 minutes. Days are KST.
Profit = settle amount x 0.99 - 210 (market fee) - the unit's purchase cost; expired units are charged at cost.
Big goods = non-food catalog items with a list price of 30,000 or more (furniture and appliances).
After the daily tables it prints the hourly board rank (first snapshot at :40 or later, after the :20-:39 update),
the latest board, the forge and tool-use counts, the on-chain payment lines in logs/agent-kit.log, model spend and
parameter changes. Started as final-report/phase_numbers.py (12-03); copied here for the final report (12-14).
"""
import collections
import datetime as dt
import json
import sqlite3
import statistics
import sys

SHOP = "yms979"
PROBES = ("운영점검", "점검손님", "주문시험", "시뮬손님")   # our own test customers, not counted
KST = dt.timezone(dt.timedelta(hours=9))


def day(ts):
    return dt.datetime.fromtimestamp(ts, KST).strftime("%m-%d")


def main(db_path, rank_path):
    db = sqlite3.connect(db_path)
    ours = {u for (u,) in db.execute("select url from shops where name=?", (SHOP,))} | {SHOP}
    cat = {s: (lp or 0, k) for s, lp, k in db.execute("select sku, list_price, kind from catalog")}

    ucost, buy_qty, buy_spend = {}, collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    for ts, d in db.execute("select ts, data from ledger where kind='supply'"):
        d = json.loads(d)
        if d.get("shop") in ours:
            for u in d.get("units") or []:
                ucost[u] = d["total"] / max(1, d.get("qty", 1))
            buy_qty[day(ts)][d["sku"]] += d.get("qty", 1)
            buy_spend[day(ts)][d["sku"]] += d.get("total", 0)

    all_deals, our_deals = collections.Counter(), collections.Counter()
    rev = collections.defaultdict(collections.Counter)
    P = collections.defaultdict(lambda: collections.defaultdict(float))
    for ts, d in db.execute("select ts, data from ledger where kind='settle'"):
        d = json.loads(d)
        if "amount" not in d or str(d.get("buyer", "")).startswith(PROBES):
            continue
        k = day(ts)
        all_deals[k] += 1
        if d.get("shop") not in ours:
            continue
        our_deals[k] += 1
        sku = d.get("sku") or d.get("item")
        rev[k][sku] += d["amount"]
        lp, kind = cat.get(sku, (0, ""))
        g = "big" if kind != "food" and lp >= 30000 else "other"
        P[k][g + "_n"] += 1
        P[k][g + "_rev"] += d["amount"]
        P[k][g + "_profit"] += d["amount"] * 0.99 - 210 - ucost.get(d.get("unit"), 0)
    for ts, d in db.execute("select ts, data from ledger where kind='expire'"):
        d = json.loads(d)
        if d.get("shop") in ours:
            P[day(ts)]["expired"] += sum(ucost.get(u, 0) for u in d.get("units") or [])

    print("day   | deals ours/all share | bought SKUs top5-spend | sold SKUs top5-rev | big n  big rev  big profit | "
          "other rev other profit | expired | net")
    for k in sorted(set(our_deals) | set(buy_qty)):
        q, s, r, p = buy_qty[k], buy_spend[k], rev[k], P[k]
        t5b = sum(v for _, v in s.most_common(5)) / max(1, sum(s.values()))
        t5s = sum(v for _, v in r.most_common(5)) / max(1, sum(r.values()))
        net = p["big_profit"] + p["other_profit"] - p["expired"]
        print(f"{k} | {our_deals[k]:4d}/{all_deals[k]:4d} {our_deals[k] / max(1, all_deals[k]):5.1%} | "
              f"{len(q):3d} {t5b:4.0%} | {len(r):3d} {t5s:4.0%} | {int(p['big_n']):3d} {p['big_rev'] / 1e6:6.2f}M "
              f"{p['big_profit'] / 1e6:5.2f}M | {p['other_rev'] / 1e6:5.2f}M {p['other_profit'] / 1e6:5.2f}M | "
              f"{p['expired'] / 1e6:4.2f}M | {net / 1e6:5.2f}M")

    print("\nfeelings (good share, shops with 20+ feelings that day)")
    F = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    for at, shop, good in db.execute("select feeling_at, shop, good from feelings"):
        c = F[day(at)][shop]
        c[0] += 1
        c[1] += 1 if good else 0
    for k in sorted(F):
        s, o = F[k], F[k].get(SHOP, [0, 0])
        n, g = sum(v[0] for v in s.values()), sum(v[1] for v in s.values())
        rates = sorted(((v[1] / v[0], sh) for sh, v in s.items() if v[0] >= 20), reverse=True)
        rk = next((i + 1 for i, (_, sh) in enumerate(rates) if sh == SHOP), None)
        print(f"{k} ours {o[0]:4d} {o[1] / max(1, o[0]):4.0%} · market {n:5d} {g / max(1, n):4.0%} · rank {rk} of {len(rates)}")

    print("\nboard rank (snapshots)")
    R = collections.defaultdict(list)
    for line in open(rank_path, encoding="utf-8"):
        try:
            x = json.loads(line)
        except ValueError:
            continue
        if x.get("rank"):
            R[day(x["ts"])].append((x["ts"], x["rank"], x.get("cash")))
    for k in sorted(R):
        r = [v for _, v, _ in R[k]]
        end_cash = R[k][-1][2]
        print(f"{k} n {len(r):3d} · 1st {r.count(1) / len(r):4.0%} · top3 {sum(v <= 3 for v in r) / len(r):4.0%} · "
              f"median {statistics.median(r)} · last {r[-1]} · cash at last {end_cash / 1e6 if end_cash else 0:.2f}M")


def extras(rank_path):
    """Hourly board rank, latest board, tools, chain lines, spend, parameter changes (paths relative to round-4/)."""
    import os
    import re
    base = os.path.dirname(os.path.abspath(rank_path)) + "/.."

    print("\nhourly board rank (first snapshot at :40+ each hour), last 3 days")
    H = {}
    for line in open(rank_path, encoding="utf-8"):
        try:
            x = json.loads(line)
        except ValueError:
            continue
        t = dt.datetime.fromtimestamp(x["ts"], KST)
        if x.get("rank") and t.minute >= 40:
            H.setdefault(t.strftime("%m-%d %H"), x["rank"])
    days = sorted({k[:5] for k in H})[-3:]
    for d in days:
        print(d, " ".join(f"{k[6:]}h:{v}" for k, v in sorted(H.items()) if k.startswith(d)))

    try:
        b = json.loads(open(base + "/logs/board.jsonl", encoding="utf-8").readlines()[-1])
        print("\nlatest board", dt.datetime.fromtimestamp(b["ts"], KST).strftime("%m-%d %H:%M"))
        rows = b.get("rows") or b.get("board") or b.get("shops") or []
        for r in rows[:10]:
            print(f"  {r.get('rank')}. {r.get('name')}  cash {(r.get('cash') or 0) / 1e6:.2f}M")
        top_cash = sorted(rows, key=lambda r: -(r.get("cash") or 0))[:3]
        print("  highest cash:", ", ".join(f"{r.get('name')} {(r.get('cash') or 0) / 1e6:.2f}M (rank {r.get('rank')})"
                                          for r in top_cash))
    except (OSError, ValueError, IndexError, KeyError) as e:
        print("board", e)

    F = [json.loads(l) for l in open(base + "/logs/forge.jsonl", encoding="utf-8") if l.strip()]
    names = collections.Counter(f.get("tool") for f in F)
    print(f"\nforge: {len(F)} forge events, {len(names)} tool names, passed {sum(1 for f in F if f.get('passed'))}; "
          f"most forged {names.most_common(6)}")
    ix = json.load(open(base + "/tools/index.json", encoding="utf-8"))
    print("tool uses:", ", ".join(f"{k} {v.get('uses')} (fails {v.get('fails')})"
                                  for k, v in sorted(ix.items(), key=lambda kv: -(kv[1].get("uses") or 0))[:6]))

    kinds = collections.Counter()
    for line in open(base + "/logs/agent-kit.log", encoding="utf-8", errors="replace"):
        m = re.search(r"\[maroo\] (\S+) sent", line)
        if m:
            kinds[m.group(1)] += 1
    print(f"on-chain payments from the shop wallet (agent-kit.log [maroo] ... sent): {sum(kinds.values())} {dict(kinds)}")

    cost = collections.Counter()
    for line in open(base + "/logs/llm_usage.jsonl", encoding="utf-8"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        cost[(d.get("client") or "?", d.get("model") or "?")] += d.get("cost_usd") or 0
    print(f"model spend: ${sum(cost.values()):.2f}",
          ", ".join(f"{c}/{m.replace('claude-', '')} ${v:.2f}" for (c, m), v in cost.most_common(8)))

    P = collections.Counter()
    for line in open(base + "/logs/params.jsonl", encoding="utf-8"):
        try:
            P[json.loads(line).get("role") or "?"] += 1
        except ValueError:
            pass
    print(f"parameter changes: {sum(P.values())}", dict(P.most_common(8)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
    extras(sys.argv[2])
