"""Bounded, one-shot R4 public observation into an exclusively new local DB.

This is not a trading or scheduling service. The independent VM radar reader
does not use this DB. Raw public ledger/forum rows must not be committed.
"""

import argparse
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import time


HOME = Path(__file__).resolve().parents[1]
PACKAGE = HOME.parent / "MJ-market-agent-v2" / "MJ-market-observer.py"
PRIVATE = HOME / ".kit" / "mj_window_runs"
KST = timezone(timedelta(hours=9))
MAX_EDGE_GAP = 90
PAIR_SECONDS = 15
RADAR_MAX_AGE = 120
TAIL_SECONDS = 75


def iso(t):
    return datetime.fromtimestamp(t, KST).isoformat(timespec="seconds")


def rest_point(received, payload):
    if not isinstance(payload, dict) or type(payload.get("round")) is not int or payload["round"] != 4:
        return None
    flag = payload.get("open")
    now, start, end = (payload.get(k) for k in ("now", "opens_at", "closes_at"))
    if type(flag) is not bool or any(type(t) is not int for t in (now, start, end)):
        return None
    if start >= end or abs(now - received) > 15 or flag != (start <= now < end):
        return None
    return now, start, end, flag


def windows(points):
    """Evidence on the *server clock*: scheduled + observed open + observed closed."""
    pts = sorted(points)
    result = []
    for a, b in sorted({(start, end) for _, start, end, flag in pts if flag}):
        before = [n for n, start, end, flag in pts if not flag and (start, end) == (a, b)
                  and a-MAX_EDGE_GAP <= n < a]
        within = [n for n, start, end, flag in pts if flag and (start, end) == (a, b) and a <= n < b]
        after = [n for n, _, _, flag in pts if not flag and b <= n <= b+MAX_EDGE_GAP]
        if before and within and after:
            result.append({"opens_at": a, "closes_at": b, "last_before": max(before),
                           "first_open": min(within), "last_open": max(within),
                           "first_closed": min(after), "open_samples": len(within)})
    return result


def record_summary(run_dir, name, value):
    with (run_dir / name).open("x", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run_dir", type=Path)
    args = ap.parse_args()
    run = args.run_dir.resolve()
    if run.parent != PRIVATE.resolve() or not run.is_dir():
        ap.error("use a dedicated run directory under round-4/.kit/mj_window_runs/")
    path = run / "observer.sqlite3"
    path.touch(exist_ok=False)
    spec = importlib.util.spec_from_file_location("mj_observer", PACKAGE)
    obs = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obs)
    public = obs.PublicAPI()
    start, deadline = time.time(), time.monotonic() + 3600
    record_summary(run, "capture-settings.json", {"started": start, "package_sha256":
                   hashlib.sha256(PACKAGE.read_bytes()).hexdigest(), "empty_db": True, "max_minutes": 60,
                   "edge_gap_s": MAX_EDGE_GAP, "pair_s": PAIR_SECONDS, "radar_max_age_s": RADAR_MAX_AGE,
                   "tail_s": TAIL_SECONDS, "market_interval_default_s": 25, "pages_per_round": 3})
    print("START", iso(start), "empty DB", path, flush=True)
    points, completed, last_row, cycles, state = [], [], 0, 0, None
    with closing(sqlite3.connect(path, timeout=2)) as db:
        db.execute("CREATE TABLE runs (cycle INTEGER PRIMARY KEY, start REAL, end REAL, "
                   "deferred INTEGER, ledger_current INTEGER, error_endpoints TEXT)")
        db.commit()
        while time.monotonic() < deadline:
            began = time.time()
            result = obs.observe(path, public.get, max_pages=3, interval=25)
            cycles += 1
            problems = sorted(result["errors"])
            rows = db.execute("SELECT id,utc,endpoint,payload,error FROM samples WHERE id>? ORDER BY id",
                              (last_row,)).fetchall()
            for row, stamp, endpoint, raw, err in rows:
                last_row = row
                if endpoint != "restock" or err or not raw:
                    continue
                point = rest_point(stamp, json.loads(raw))
                if not point:
                    continue
                points.append(point)
                now, a, b, flag = point
                if (a, b, flag) != state:
                    print("RESTOCK", iso(now), "open=", flag, "window=", iso(a), iso(b), flush=True)
                    state = a, b, flag
            finished = time.time()
            db.execute("INSERT INTO runs VALUES(?,?,?,?,?,?)", (cycles, began, finished,
                       int(bool(result.get("deferred"))), int(result["ledger_current"]), json.dumps(problems)))
            db.commit()
            completed = windows(points)
            if cycles == 1 or problems or cycles % 20 == 0:
                print("CYCLE", cycles, iso(finished), "ledger_current=", result["ledger_current"],
                      "complete_windows=", len(completed), "error_endpoints=", problems, flush=True)
            if len(completed) >= 2 and finished >= completed[1]["closes_at"] + TAIL_SECONDS:
                break
            # Do not override Retry-After. On healthy reads align refreshes to the
            # cycling clock, with denser observations near transitions and while open.
            delay = result["next_in"]
            if not result.get("deferred") and not problems and state:
                a, b, flag = state
                boundary = b if flag else a
                period = 12 if flag or abs(boundary-finished) < 55 else 25
                delay = min(delay, max(2, period - (finished - began)))
            time.sleep(max(0, min(delay, deadline - time.monotonic())))
    record_summary(run, "capture-result.json", {"start": start, "end": time.time(), "cycles": cycles,
                   "windows": completed, "status": "complete" if len(completed) >= 2 else "partial"})
    print("END", iso(time.time()), "cycles=", cycles, "confirmed_windows=", len(completed), flush=True)
    return 0 if len(completed) >= 2 else 2


if __name__ == "__main__":
    raise SystemExit(main())
