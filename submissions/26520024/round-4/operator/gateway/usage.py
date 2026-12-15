#!/usr/bin/env python3
"""Token and cost report from logs/subagents.jsonl, by day and by role.

    python gateway/usage.py                       # round-4/logs/subagents.jsonl
    python gateway/usage.py --log path --days 3
"""
import argparse
import json
import time
from collections import defaultdict
from pathlib import Path


def main():
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--log", default=str(here / "round-4" / "logs" / "subagents.jsonl"))
    ap.add_argument("--days", type=int, default=7)
    a = ap.parse_args()
    rows = defaultdict(lambda: {"calls": 0, "fails": 0, "usd": 0.0, "in": 0, "out": 0, "cache_write": 0,
                                "cache_read": 0, "ms": 0})
    idle = defaultdict(int)
    for line in Path(a.log).read_text(encoding="utf-8").splitlines():
        e = json.loads(line)
        day = time.strftime("%Y-%m-%d", time.localtime(e["ts"]))
        if e.get("purpose") == "idle_sleep":
            idle[day] += 1
        if "model" not in e:
            continue
        r = rows[(day, e["role"], e["model"])]
        r["calls"] += 1
        if not e.get("ok"):
            r["fails"] += 1
            continue
        r["usd"] += e.get("cost_usd") or 0
        r["ms"] += e.get("ms") or 0
        for k, v in (e.get("tokens") or {}).items():
            r[k] += v or 0
    days = sorted({k[0] for k in rows} | set(idle))[-a.days:]
    for day in days:
        mine = {k: v for k, v in rows.items() if k[0] == day}
        total = sum(v["usd"] for v in mine.values())
        read = sum(v["cache_read"] for v in mine.values())
        fresh = sum(v["in"] + v["cache_write"] for v in mine.values())
        print(f"\n{day}  ${total:.2f} API-equivalent, cache hit {read / max(1, read + fresh):.0%}, "
              f"idle sleeps without a call: {idle.get(day, 0)}")
        print(f"  {'role':11} {'model':18} {'calls':>6} {'fail':>5} {'USD':>8} {'in+write':>10} {'cache_read':>11} "
              f"{'out':>8} {'avg s':>6}")
        for (_, role, model), v in sorted(mine.items(), key=lambda kv: -kv[1]["usd"]):
            ok = v["calls"] - v["fails"]
            print(f"  {role:11} {model:18} {v['calls']:6} {v['fails']:5} {v['usd']:8.2f} "
                  f"{v['in'] + v['cache_write']:10,} {v['cache_read']:11,} {v['out']:8,} "
                  f"{v['ms'] / max(1, ok) / 1000:6.1f}")


if __name__ == "__main__":
    main()
