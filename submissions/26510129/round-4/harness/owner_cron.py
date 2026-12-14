#!/usr/bin/env python3
"""Owner messages that must go out even when no Claude session is open. Run by the system crontab (the person
12-12 22:5x, "응" to moving the 12-14 wind-down and the rice C floor rule out of the Claude session, which stops
when VSCode closes).

    owner_cron.py cfloor [--dry]                 every 5 min: rice C floor rule (approved 12-07 13:4x), until 12-14 12:00;
                                                 also ends the temporary rice A buying (message 94) once rice is back to 10
    owner_cron.py stage A|B|C|D|price [--dry]    12-14 wind-down stages, messages built by analysis/winddown.py

Each message is sent the way the Claude session sends one by hand:
  wait (up to 20 min) until the agent sleeps with >= 25 s left and the next supply window is > 2 min away,
  copy plan.json to agent-market/owner-msgs/plan-before-<tag>.json, send with owner/owner_say.py,
  wait up to 90 s for write_plan and write_note, diff plan.json against the copy,
  append a row to INTERVENTIONS.md and a line to harness/out/owner_cron.log.
If the agent does not write the plan (luna declined a message once, 12-09), the same message is sent once more at its
next sleep. A lock file keeps two runs from sending at the same time. Nothing here changes tools or the kit.
"""
import fcntl, json, os, re, shutil, subprocess, sys, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(R4)
OUT = os.path.join(R4, "harness", "out")
MSGS = os.path.expanduser("~/Desktop/han/agent-market/owner-msgs")
STATE = os.path.join(OUT, "owner_cron_state.json")
RICE = "G08f8a849"
WIND_DOWN = time.mktime(time.strptime("2026-12-14 12:00", "%Y-%m-%d %H:%M"))
CLOSE = time.mktime(time.strptime("2026-12-15 00:00", "%Y-%m-%d %H:%M"))
DRY = "--dry" in sys.argv
hm = lambda t: time.strftime("%m-%d %H:%M:%S", time.localtime(t))


def log(msg):
    line = f"{hm(time.time())} {msg}"
    print(line, flush=True)


def react_tail(n=60):
    with open("logs/react.jsonl", "rb") as f:
        f.seek(max(0, os.path.getsize("logs/react.jsonl") - 400_000))
        lines = f.read().decode("utf-8", "replace").splitlines()[1:]
    out = []
    for l in lines[-n:]:
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def window_opens_at(ds):
    """Market time of the next supply window from the newest shop_ops_read, as local epoch; None when unknown."""
    for d in reversed(ds):
        if d.get("action") != "shop_ops_read":
            continue
        o = d.get("observation") or ""
        m = re.search(r'"opens_in_seconds": (-?\d+)', o)
        op = re.search(r'"open": (true|false)', o)
        if m:
            return d["ts"] + int(m.group(1)), (op and op.group(1) == "true")
    return None, None


def agent_ready():
    ds = react_tail(200)
    mind = [d for d in ds if d.get("by") != "kernel"]     # 12-14 20:4x: the kit's kernel logs its own steps in between
    if not mind:
        return False, "no react log"
    last = mind[-1]
    if last.get("action") != "sleep":
        return False, f"agent busy ({last.get('action')})"
    left = last["ts"] + float((last.get("args") or {}).get("seconds") or 0) - time.time()
    if left < 25:
        return False, f"sleep ends in {left:.0f} s"
    opens, is_open = window_opens_at(ds)
    if is_open:
        return False, "supply window open"
    if opens is not None and -240 < time.time() - opens and opens - time.time() < 120:
        return False, f"supply window at {hm(opens)}"
    return True, f"asleep {left:.0f} s more"


def next_msg_no():
    nums = [int(x) for x in re.findall(r"Owner messages? (\d+)", open("INTERVENTIONS.md", encoding="utf-8").read())]
    return max(nums) + 1 if nums else 0


def plan_diff(a, b):
    out = []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k) or {}, b.get(k) or {}
        if x != y and isinstance(x, dict) and isinstance(y, dict):
            ch = {f: (x.get(f), y.get(f)) for f in set(x) | set(y) if x.get(f) != y.get(f) and f != "max_cost"}
            if ch:
                out.append(f"{(y or x).get('short')} " + ", ".join(f"{f} {v[0]} -> {v[1]}" for f, v in ch.items()))
    return "; ".join(out) or "no change"


def send(path, tag, why):
    """Send one owner message file with the full procedure; True when the agent wrote the plan."""
    for attempt in (1, 2):
        t_wait = time.time()
        while True:
            ok, how = agent_ready()
            if ok:
                break
            if time.time() - t_wait > 1200:
                log(f"{tag}: gave up waiting for the agent (last: {how})")
                return False
            time.sleep(10)
        if DRY:
            log(f"{tag}: DRY would send {os.path.basename(path)} now ({how})")
            return True
        before = os.path.join(MSGS, f"plan-before-{tag}.json")
        shutil.copy("plan.json", before)
        t0 = time.time()
        r = subprocess.run([sys.executable, "owner/owner_say.py", path], capture_output=True, text=True, timeout=500)
        reply = (r.stdout or r.stderr).strip()[:200]
        acts = set()
        while time.time() - t0 < 90:
            acts = {d.get("action") for d in react_tail(30) if d["ts"] >= t0 - 2}
            if {"write_plan", "write_note"} <= acts:
                break
            time.sleep(5)
        diff = plan_diff(json.load(open(before, encoding="utf-8")), json.load(open("plan.json", encoding="utf-8")))
        done = "write_plan" in acts
        log(f"{tag}: sent {os.path.basename(path)} (try {attempt}) reply {reply!r}; write_plan {done}; diff: {diff}")
        if done:
            no = next_msg_no()
            with open("INTERVENTIONS.md", "a", encoding="utf-8") as f:
                f.write(f"| {time.strftime('%H:%M (%m-%d)', time.localtime(t0))} | Owner message {no} "
                        f"(agent-market/owner-msgs/{os.path.basename(path)}), sent by harness/owner_cron.py from the system "
                        f"crontab ({tag}, try {attempt}); reply {reply[:80]!r}; plan.json diff against plan-before-{tag}.json: "
                        f"{diff} | {why} |\n")
            return True
        time.sleep(60)
    return False


def rice_grades():
    """(ts, B, C) of the newest stock read whose rice group is whole, or None."""
    for d in reversed(react_tail(300)):
        if d.get("action") != "shop_ops_read":
            continue
        o = d.get("observation") or ""
        try:
            g = [u.get("grade") for u in json.loads(o)["result"]["stock"] if u.get("sku") == RICE]
        except (ValueError, KeyError, TypeError):
            ms = list(re.finditer(r'\{"sku": "%s", "grade": "([ABC])"' % RICE, o))
            if not ms or '{"sku": "G' not in o[ms[-1].end():]:
                continue
            g = [m.group(1) for m in ms]
        return d["ts"], g.count("B"), g.count("C"), g.count("A")
    return None


def public_rice():
    import urllib.request
    try:
        shops = json.load(urllib.request.urlopen(urllib.request.Request(
            "https://market.ourolabs.ai/api/shops", headers={"user-agent": "market-study/1.0"}), timeout=30))["shops"]
        return next(s for s in shops if s["name"] == "jiseokkk")["stock"].get(RICE, 0)
    except Exception:
        return None


def cfloor():
    if time.time() >= WIND_DOWN:
        return   # the rule is off during the 12-14 wind-down
    st = json.load(open(STATE)) if os.path.exists(STATE) else {}
    plan = json.load(open("plan.json", encoding="utf-8"))[RICE]
    c_on = "C" in (plan.get("buy") or [])
    g = rice_grades()
    if not g or time.time() - g[0] > 900 or g[0] < st.get("last_send", 0) + 30:
        return   # no fresh read, or none since the last message (the 12-08 stale-read lesson)
    ts, b, c, a = g
    if "A" in (plan.get("buy") or []) and not c_on and a + b + c >= 10:
        # 12-12 23:2x (person: "필요하다 생각되는 것들 고치고"): rice A was switched on while B supply was thin; back to B
        # only once the shelf holds 10 again
        why = f"Rice A buying (owner message 94, 12-12) ends: ops read {hm(ts)} A {a} / B {b} / C {c} = {a + b + c} >= 10"
        if send(os.path.join(MSGS, "rice-a-off.txt"), time.strftime("rice-a-off-%m%d-%H%M"), why) and not DRY:
            st["last_send"] = time.time()
    elif not c_on:
        tot = public_rice()
        if c <= 1 or (tot is not None and tot <= 1):
            why = f"Rice C floor rule (approved 12-07): ops read {hm(ts)} B {b} / C {c}, public rice {tot} -> buy B and C"
            if send(os.path.join(MSGS, "rice-c-floor-on.txt"), time.strftime("cfloor-on-%m%d-%H%M"), why) and not DRY:
                st["last_send"] = time.time()
    elif c >= 2:
        why = f"Rice C floor rule (approved 12-07): ops read {hm(ts)} B {b} / C {c} -> back to B only"
        if send(os.path.join(MSGS, "rice-c-floor-off.txt"), time.strftime("cfloor-off-%m%d-%H%M"), why) and not DRY:
            st["last_send"] = time.time()
    json.dump(st, open(STATE, "w"))


def stage(s):
    if not DRY and not (WIND_DOWN - 600 <= time.time() < CLOSE):
        log(f"stage {s}: refused outside 12-14 11:50-24:00")
        return
    for attempt in range(7 if s in ("price", "final") else 1):    # the price stage needs a complete stock read; retry 30 min
        r = subprocess.run([sys.executable, "analysis/winddown.py", s], capture_output=True, text=True)
        if r.returncode == 0:
            break
        log(f"stage {s}: winddown.py failed: {(r.stderr or r.stdout).strip()[:200]}")
        if attempt < 6:
            time.sleep(300)
    else:
        return
    files = [l.split()[0] for l in r.stdout.splitlines() if l.startswith(MSGS)]
    changes = next((l for l in r.stdout.splitlines() if l.startswith("changes:")), "")
    if not files:
        log(f"stage {s}: nothing to change")
        return
    why = f"12-14 wind-down stage {s} (schedule set 12-08, close 12-14 23:59 per the person 12-08 19:0x). {changes}"
    for n, path in enumerate(files, 1):
        send(path, f"winddown-{s}-{n}-{time.strftime('%m%d')}", why)


if __name__ == "__main__":
    lock = open(os.path.join(OUT, "owner_cron.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if sys.argv[1] == "cfloor" else 0))
    except BlockingIOError:
        sys.exit(0)   # a stage or an earlier cfloor run is sending; the next cfloor run checks again
    if sys.argv[1] == "cfloor":
        cfloor()
    elif sys.argv[1] == "stage":
        stage(sys.argv[2])
    else:
        sys.exit(__doc__)
