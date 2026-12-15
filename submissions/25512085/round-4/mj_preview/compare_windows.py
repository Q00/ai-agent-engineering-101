"""Read a completed capture and its independent radar JSONL. Never open a wallet.

Pair unique source updates, not repeated file reads. Within each source-time
period maximize the number of non-reused pairs within 15 seconds, then minimize
their total absolute lag. Facts near the two boundaries are also checked separately.
"""

import argparse
from collections import Counter
from contextlib import closing
import json
import math
from pathlib import Path
import sqlite3
from statistics import median

from live_capture import MAX_EDGE_GAP, PAIR_SECONDS, PRIVATE, RADAR_MAX_AGE, iso, rest_point, windows
from observation import _shops


def number(v):
    return type(v) in (float, int) and math.isfinite(v)


def qty(v):
    return type(v) is int and v >= 0


def village_view(p):
    if not isinstance(p, dict):
        return None
    keys = ("weekday", "part", "weather", "market_day", "payday")
    if not all(isinstance(p.get(k), str) and p[k] for k in keys[:3]):
        return None
    if not all(type(p.get(k)) is bool for k in keys[3:]):
        return None
    return tuple(p[k] for k in keys)


def align(left, right, limit=PAIR_SECONDS):
    """Return ordered index pairs. Inputs: sorted (source_time, value) observations."""
    previous = [(0, 0.)] * (len(right)+1)
    steps = [bytearray(len(previous))]
    for lt, _ in left:
        row, codes = [(0, 0.)], bytearray(len(previous))
        for j, (rt, _) in enumerate(right, 1):
            best, code = previous[j], 1
            if row[-1] > best:
                best, code = row[-1], 2
            diff = abs(lt-rt)
            if diff <= limit:
                n, score = previous[j-1]
                candidate = n+1, score-diff
                if candidate >= best:
                    best, code = candidate, 3
            row.append(best)
            codes[j] = code
        previous = row
        steps.append(codes)
    i, j, out = len(left), len(right), []
    while i and j:
        code = steps[i][j]
        if code == 3:
            out.append((i-1, j-1))
            i, j = i-1, j-1
        elif code == 1:
            i -= 1
        else:
            j -= 1
    return out[::-1]


def new_groups():
    return {"restock": [], "stock": [], "village": []}


def read_mj(path):
    groups, points, quality = new_groups(), [], Counter()
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        for stamp, kind, raw, err in db.execute(
                "SELECT utc,endpoint,payload,error FROM samples "
                "WHERE endpoint IN ('shops','restock','village') ORDER BY id"):
            quality[kind + "_attempts"] += 1
            if err or raw is None:
                quality[kind + "_failed"] += 1
                continue
            try:
                data = json.loads(raw)
            except (ValueError, TypeError):
                quality[kind + "_invalid"] += 1
                continue
            if kind == "restock":
                p = rest_point(stamp, data)
                if p:
                    now, a, b, flag = p
                    points.append(p)
                    groups[kind].append((now, (flag, a, b)))
                else:
                    quality["restock_invalid"] += 1
            elif kind == "shops":
                view = _shops({"state": "fresh"}, data)
                own = view.get("own_public_stock")
                if own is not None:
                    groups["stock"].append((stamp, (own["skus"], own["units"])))
                else:
                    quality["shops_unknown"] += 1
            else:
                view = village_view(data)
                if view is not None:
                    groups["village"].append((stamp, view))
                else:
                    quality["village_unknown"] += 1
        attempts = dict(db.execute("SELECT endpoint, count(*) FROM samples GROUP BY endpoint"))
        errors = dict(db.execute("SELECT endpoint,count(*) FROM samples WHERE error IS NOT NULL GROUP BY endpoint"))
        n, current, deferred, start, end = db.execute(
            "SELECT count(*),sum(ledger_current),sum(deferred),min(start),max(end) FROM runs").fetchone()
        led = db.execute("SELECT count(*),min(seq),max(seq) FROM ledger").fetchone()
    return groups, points, {"cycles": n, "start": start, "end": end, "complete_ledger_cycles": current,
                            "deferred": deferred, "endpoint_attempts": attempts, "endpoint_errors": errors,
                            "ledger_count_min_max_seq": led, "checks": dict(quality)}


def load_radar(lines):
    groups, references, quality, ages = new_groups(), {}, Counter(), []
    reads, points = [], []
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, TypeError):
            quality["bad_line"] += 1
            continue
        quality["reads"] += 1
        if not isinstance(row, dict) or not number(row.get("read_at")):
            quality["invalid_read"] += 1
            continue
        t = row["read_at"]
        reads.append(t)
        if row.get("error") or row.get("shop_match") is not True or not number(row.get("ts")):
            quality["missing_or_invalid"] += 1
            continue
        ts = row["ts"]
        age = t-ts
        ages.append(age)
        if not -2 <= age <= RADAR_MAX_AGE:
            quality["late_or_future_reads"] += 1
            continue
        if ts in references:
            quality["repeated_file_reads"] += 1
            continue
        references[ts] = row
    for ts, row in sorted(references.items()):
        p = {"now": row.get("now"), "opens_at": row.get("opens_at"), "closes_at": row.get("closes_at"),
             "open": row.get("open"), "round": 4}  # same dated R4 shop; radar has no top-level round
        point = rest_point(ts, p)
        if point:
            now, a, b, flag = point
            points.append(point)
            groups["restock"].append((now, (flag, a, b)))
        else:
            quality["restock_unknown_unique"] += 1
        if qty(row.get("stock_skus")) and qty(row.get("stock_units")):
            groups["stock"].append((ts, (row["stock_skus"], row["stock_units"])))
        else:
            quality["stock_unknown_unique"] += 1
        village = village_view(row)
        if village is not None:
            groups["village"].append((ts, village))
        else:
            quality["village_unknown_unique"] += 1
    return groups, points, {"checks": dict(quality), "unique_fresh_updates": len(references),
                            "first_read": min(reads, default=None), "last_read": max(reads, default=None),
                            "read_minus_update_s_median": median(ages) if ages else None,
                            "read_minus_update_s_max": max(ages, default=None)}


def interval(t, spans):
    for i, w in enumerate(spans, 1):
        if w["opens_at"] <= t < w["closes_at"]:
            return f"window_{i}"
    return "outside"


def metrics(left, right, keys, changes, group, period):
    pairs = align(left, right)
    equal = Counter()
    lags, values, full = [], set(), 0
    for i, j in pairs:
        lt, lv = left[i]
        rt, rv = right[j]
        lags.append(abs(rt-lt))
        values.add(lv)
        for k, a, b in zip(keys, lv, rv):
            if a == b:
                equal[k] += 1
        if lv == rv:
            full += 1
        else:
            changes.append({"period": period, "metric": group, "mj_at": iso(lt), "radar_at": iso(rt),
                            "delta_s": round(rt-lt, 2), "differences": {
                                k: [a, b] for k, a, b in zip(keys, lv, rv) if a != b}})
    out = {"mj": len(left), "radar": len(right), "paired": len(pairs), "all_equal": full,
           "field_equal": {k: equal[k] for k in keys}, "unpaired_mj": len(left)-len(pairs),
           "unpaired_radar": len(right)-len(pairs), "median_abs_lag_s": round(median(lags), 2) if lags else None,
           "max_abs_lag_s": round(max(lags), 2) if lags else None}
    if group == "stock":
        out["distinct_paired_mj_stock"] = sorted(values)
    return out


def edges(w, radar_points):
    a, b = w["opens_at"], w["closes_at"]
    flags = [(n, f) for n, start, end, f in radar_points if (start, end) == (a, b)]
    before = [n for n, f in flags if not f and a-MAX_EDGE_GAP <= n < a]
    opened = [n for n, f in flags if f and a <= n < b]
    after = [n for n, _, _, f in radar_points if not f and b <= n <= b+MAX_EDGE_GAP]
    return {"confirmed": bool(before and opened and after), "before": max(before, default=None),
            "both_edges_within_90s": bool(before and opened and after and min(opened)-a <= MAX_EDGE_GAP
                                          and b-max(opened) <= MAX_EDGE_GAP),
            "open_count": len(opened), "first_open": min(opened, default=None),
            "last_open": max(opened, default=None), "first_closed": min(after, default=None),
            "first_open_difference_from_mj_s": min(opened)-w["first_open"] if opened else None,
            "first_closed_difference_from_mj_s": min(after)-w["first_closed"] if after else None}


def compare(run):
    mj, observed, mq = read_mj(run / "observer.sqlite3")
    with (run / "radar.jsonl").open(encoding="utf-8-sig") as f:
        radar, other, rq = load_radar(f)
    spans = windows(observed)[:2]
    keys = {"restock": ("open","opens_at","closes_at"), "stock": ("skus","units"),
            "village": ("weekday","part","weather","market_day","payday")}
    changed, periods = [], {}
    # A pair must use observations from the same period, not opposite sides of an edge.
    for period in ["outside"] + [f"window_{i}" for i in range(1, len(spans)+1)]:
        group = {}
        for metric, fields in keys.items():
            left = sorted(x for x in mj[metric] if interval(x[0], spans) == period)
            right = sorted(x for x in radar[metric] if interval(x[0], spans) == period)
            group[metric] = metrics(left, right, fields, changed, metric, period)
        periods[period] = group
    return {"method": "actual R4 closed/open/closed; independent source timestamps; one-to-one within period, <=15s",
            "mj": mq, "radar": rq, "windows": [{**w, "radar": edges(w, other)} for w in spans],
            "periods": periods, "mismatches": changed}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=Path)
    ap.add_argument("--output", type=Path, help="New aggregate-only JSON. Never overwrites.")
    args = ap.parse_args()
    run = args.run_dir.resolve()
    if run.parent != PRIVATE.resolve():
        ap.error("unexpected run directory")
    data = compare(run)
    print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
    if args.output:
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.write("\n")


if __name__ == "__main__":
    main()
