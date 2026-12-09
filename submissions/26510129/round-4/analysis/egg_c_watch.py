#!/usr/bin/env python3
"""Watch the C eggs bought under owner message 91 (12-09 18:05) and exit when the revert condition is met. Read-only.

    python analysis/egg_c_watch.py          # prints the C eggs seen so far, then waits; exits 0 with REVERT ... or 2 on STALE
    python analysis/egg_c_watch.py --once   # print and exit

Revert condition (user "응" 12-09 18:0x to the proposal): a C egg expires, or a C egg stays unsold 12 h after it was
first seen on the shelf. Stock reads carry no unit id, so a unit is keyed by its cost (whole credits); a unit that leaves
the shelf is "sold" when logs/sales.jsonl has an egg sale with that unit cost, "expired" when its last hours_left was
under 1 h and no such sale exists.
"""
import json, os, sys, time

EGG, REACT, SALES = "Gab7c8b3d", "logs/react.jsonl", "logs/sales.jsonl"
START = time.mktime(time.strptime("2026-12-09 18:05", "%Y-%m-%d %H:%M"))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))


def reads():
    """(ts, {cost: hours_left}) for every complete stock read since START."""
    out = []
    with open(REACT, encoding="utf-8", errors="replace") as f:
        for l in f:
            if '"shop_ops_read"' not in l:
                continue
            try:
                d = json.loads(l)
                if d["ts"] < START:
                    continue
                st = json.loads(d["observation"])["result"]["stock"]
            except (ValueError, KeyError, TypeError):
                continue
            out.append((d["ts"], {int(u["cost"]): u.get("hours_left") or 0 for u in st if u["sku"] == EGG and u["grade"] == "C"}))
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
    rs, sold = reads(), sold_costs()
    seen, last = {}, {}
    for ts, units in rs:
        for cost, h in units.items():
            seen.setdefault(cost, ts)
            last[cost] = (ts, h)
    now_units = rs[-1][1] if rs else {}
    lines, revert = [], None
    for cost, t0 in sorted(seen.items(), key=lambda x: x[1]):
        lt, lh = last[cost]
        if cost in now_units:
            state = f"on shelf {(time.time() - t0) / 3600:.1f} h, {now_units[cost]:.0f} h left"
            if time.time() - t0 > 12 * 3600:
                revert = f"C egg cost {cost:,} unsold 12 h (first seen {hm(t0)})"
        elif cost in sold:
            state = "sold"
        elif lh < 1:
            state = "EXPIRED"
            revert = f"C egg cost {cost:,} expired (last seen {hm(lt)} with {lh:.1f} h left)"
        else:
            state = f"left the shelf {hm(lt)} (no sale record yet)"
        lines.append(f"  C cost {cost:,}: first seen {hm(t0)}, {state}")
    return lines, revert, (rs[-1][0] if rs else None)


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
