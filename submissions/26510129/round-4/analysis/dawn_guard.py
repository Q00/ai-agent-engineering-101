#!/usr/bin/env python3
"""Night guard for the last night of Round 4 (12-08 00:4x, user: "새벽 시장 동태가 중요해"). Read-only.

    python analysis/dawn_guard.py [until HH:MM, default 08:00]

Every 5 minutes, until the given time: (1) is our shop reachable (its Agent Card over the public tunnel URL from
/api/shops), (2) is the agent moving (logs/react.jsonl written in the last 15 min), (3) are we selling while the
market sells (our settles in the last 45 min vs the market's, public ledger). Prints one ALERT line and exits on the
first problem that holds for two checks in a row, so whoever started it is woken up; prints DONE at the end time.
"""
import json, os, sys, time, urllib.request

UA = {"user-agent": "market-study/1.0"}
END = time.mktime(time.strptime(time.strftime("%Y-%m-%d ") + (sys.argv[1] if len(sys.argv) > 1 else "08:00"), "%Y-%m-%d %H:%M"))
hm = lambda t: time.strftime("%H:%M", time.localtime(t))


def get(url, timeout=30):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout))


ledger = json.load(open(os.path.expanduser("~/Desktop/han/agent-market/harness-cache/ledger.json")))
after = ledger[-1]["seq"]
mine = {r["data"]["url"].rstrip("/") for r in ledger if r.get("round") == 4 and r["kind"] == "join" and r["data"].get("name") == "jiseokkk"}
recent = [(r["ts"] - 457, (r["data"].get("shop") or "").rstrip("/")) for r in ledger[-6000:] if r["kind"] == "settle"]
del ledger
strikes = {}
while time.time() < END:
    problems = []
    try:
        while True:
            page = get(f"https://market.ourolabs.ai/api/ledger?after={after}", 60)
            for r in page:
                after = r["seq"]
                if r.get("round") == 4 and r["kind"] == "join" and r["data"].get("name") == "jiseokkk":
                    mine.add(r["data"]["url"].rstrip("/"))
                if r["kind"] == "settle":
                    recent.append((r["ts"] - 457, (r["data"].get("shop") or "").rstrip("/")))
            if len(page) < 500:
                break
        cut = time.time() - 45 * 60
        recent = [x for x in recent if x[0] >= cut - 3600]
        mkt = sum(1 for t, s in recent if t >= cut)
        ours = sum(1 for t, s in recent if t >= cut and s in mine)
        if mkt >= 40 and ours == 0:
            problems.append(f"no sale of ours in 45 min while the market had {mkt}")
    except Exception as e:
        problems.append(f"ledger read failed: {type(e).__name__}")
    try:
        url = next(s for s in get("https://market.ourolabs.ai/api/shops")["shops"] if s["name"] == "jiseokkk")["url"].rstrip("/")
        get(url + "/.well-known/agent-card.json", 20)
    except Exception as e:
        problems.append(f"shop card not reachable: {type(e).__name__}")
    age = time.time() - os.path.getmtime("logs/react.jsonl")
    if age > 900:
        problems.append(f"react.jsonl not written for {age / 60:.0f} min")
    for k in list(strikes):
        if not any(p.split(":")[0] == k for p in problems):
            del strikes[k]
    for p in problems:
        k = p.split(":")[0]
        strikes[k] = strikes.get(k, 0) + 1
        if strikes[k] >= 2:
            print(f"ALERT {hm(time.time())} {p}", flush=True)
            sys.exit(1)
    time.sleep(300)
print(f"DONE {hm(time.time())} no problem held for two checks", flush=True)
