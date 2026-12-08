#!/usr/bin/env python3
"""Wait until the rice C floor rule needs an owner message, then print why and exit. Read-only.

    python analysis/rice_c_floor_watch.py on    # exits when rice C <= 1 (or all rice <= 1): time to send the C-on message
    python analysis/rice_c_floor_watch.py off   # exits when rice C >= 2: time to send the B-only message

Rice grades come from the newest shop_ops_read in logs/react.jsonl: complete JSON, or a cut observation (the log cuts
at 2000 chars, about half the reads) when another sku's unit follows the rice group, i.e. the rice group is whole. The public /api/shops rice count (all grades) is a
second trigger for "on": total rice <= 1 means C <= 1 whatever the grades. Exits with a STALE line when react.jsonl has
not moved for 15 min (agent down), so silence never hides an outage.
Rule approved by the user 12-07 13:4x ("응"): C <= 1 -> C buying on; C >= 2 -> back to B only.
"""
import json, os, re, sys, time, urllib.request

MODE, RICE, REACT = sys.argv[1], "G08f8a849", "logs/react.jsonl"
START = time.time()   # 12-08 20:52: only stock reads made after the watcher started count (the off-watcher fired on the
                      # pre-message read that had triggered the on-message, C 2 with one unit already sold)
UA = {"user-agent": "market-study/1.0"}
hm = lambda t: time.strftime("%m-%d %H:%M:%S", time.localtime(t))


def grades():
    with open(REACT, "rb") as f:
        f.seek(max(0, os.path.getsize(REACT) - 400_000))
        lines = f.read().decode("utf-8", "replace").splitlines()[1:]
    for l in reversed(lines):
        if '"shop_ops_read"' not in l:
            continue
        try:
            d = json.loads(l)
            if d.get("ts", 0) < START:
                return None
            o = d.get("observation") or ""
        except ValueError:
            continue
        try:
            stock = json.loads(o)["result"]["stock"]
            g = [u.get("grade") for u in stock if u.get("sku") == RICE and (u.get("hours_left") or 1) > 0]
        except (ValueError, KeyError, TypeError):
            # cut observation: units are grouped by sku, so the rice group is whole when another sku's unit follows it
            ms = list(re.finditer(r'\{"sku": "%s", "grade": "([ABC])"' % RICE, o))
            if not ms or '{"sku": "G' not in o[ms[-1].end():]:
                continue
            g = [m.group(1) for m in ms]
        return d["ts"], g.count("B"), g.count("C"), g.count("A")
    return None


def public_total():
    try:
        shops = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://market.ourolabs.ai/api/shops", headers=UA), timeout=30))["shops"]
        return next(s for s in shops if s["name"] == "jiseokkk")["stock"].get(RICE, 0)
    except Exception:
        return None


last_pub = 0
while True:
    if time.time() - os.path.getmtime(REACT) > 900:
        print(f"STALE react.jsonl not written since {hm(os.path.getmtime(REACT))}"); sys.exit(2)
    g = grades()
    tot = None
    if MODE == "on" and time.time() - last_pub > 120:
        tot, last_pub = public_total(), time.time()
    if g:
        ts, b, c, a = g
        if MODE == "on" and (c <= 1 or (tot is not None and tot <= 1)):
            print(f"C-ON needed: ops {hm(ts)} rice B {b} C {c} A {a}; public total {tot}"); sys.exit(0)
        if MODE == "off" and c >= 2:
            print(f"C-OFF needed: ops {hm(ts)} rice B {b} C {c} A {a}"); sys.exit(0)
    elif MODE == "on" and tot is not None and tot <= 1:
        print(f"C-ON needed: no complete ops read; public total {tot}"); sys.exit(0)
    time.sleep(30)
