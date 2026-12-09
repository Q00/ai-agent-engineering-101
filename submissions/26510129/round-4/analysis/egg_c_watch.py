#!/usr/bin/env python3
"""Watch the C eggs bought under owner message 91 (12-09 18:05) and exit when the revert condition is met. Read-only.

    python analysis/egg_c_watch.py          # prints the C eggs seen so far, then waits; exits 0 with REVERT ... or 2 on STALE
    python analysis/egg_c_watch.py --once   # print and exit

Revert condition (user "응" 12-09 18:0x to the proposal): a C egg expires, or a C egg stays unsold 12 h after it was
first seen on the shelf. Purchases carry no unit id, so a unit is keyed by its cost (whole credits); a unit that leaves
the shelf is "sold" when logs/sales.jsonl has a C egg sale with that unit cost, "expired" when its life (hours_left at
purchase) ran out and no such sale exists. Units come from window_buyer purchases, not from stock reads.
"""
import json, os, sys, time

EGG, REACT, SALES = "Gab7c8b3d", "logs/react.jsonl", "logs/sales.jsonl"
START = time.mktime(time.strptime("2026-12-09 18:05", "%Y-%m-%d %H:%M"))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))


def bought():
    """{cost: (bought ts, hours_left at purchase)} for every C egg window_buyer bought since START.
    12-09 23:0x: switched from stock reads, because the log cuts shop_ops_read at 2,000 characters and with 29+ units
    on the shelf no read after 20:53 was complete (the watcher kept showing the 20:53 shelf)."""
    out = {}
    with open(REACT, encoding="utf-8", errors="replace") as f:
        for l in f:
            if '"window_buyer"' not in l:
                continue
            try:
                d = json.loads(l)
                if d["ts"] < START:
                    continue
                r = json.loads(d["observation"])["result"]
            except (ValueError, KeyError, TypeError):
                continue
            for u in r.get("bought", []):
                if u.get("sku") == EGG and u.get("grade") == "C":
                    out.setdefault(int(u["cost"]), (d["ts"], u.get("hours_left") or 0))
    return out


def sold_costs():
    c = set()
    with open(SALES, encoding="utf-8") as f:
        for l in f:
            s = json.loads(l)
            if s.get("sku") == EGG and s["ts"] + 395 >= START and (s.get("ledger_data") or {}).get("grade") == "C":
                c.add(int(s.get("unit_cost") or 0))
    return c


def check():
    bs, sold, now = bought(), sold_costs(), time.time()
    lines, revert = [], None
    for cost, (t0, h0) in sorted(bs.items(), key=lambda x: x[1][0]):
        ends = t0 + h0 * 3600
        if cost in sold:
            state = "sold"
        elif now >= ends:
            state = "EXPIRED (no sale record by its end of life)"
            revert = f"C egg cost {cost:,} expired at {hm(ends)} (bought {hm(t0)})"
        else:
            state = f"unsold {(now - t0) / 3600:.1f} h, {(ends - now) / 3600:.0f} h left"
            if now - t0 > 12 * 3600:
                revert = f"C egg cost {cost:,} unsold 12 h (bought {hm(t0)})"
        lines.append(f"  C cost {cost:,}: bought {hm(t0)}, {state}")
    return lines, revert, None


if __name__ == "__main__":
    once = "--once" in sys.argv
    while True:
        lines, revert, last_read = check()
        if once or revert:
            print(f"egg C watch {hm(time.time())}: {len(lines)} C eggs seen since {hm(START)}")
            print("\n".join(lines) or "  none yet")
            if revert:
                print("REVERT", revert)
            sys.exit(0)
        if time.time() - os.path.getmtime(REACT) > 900:
            print(f"STALE react.jsonl not written since {hm(os.path.getmtime(REACT))}"); sys.exit(2)
        time.sleep(120)
