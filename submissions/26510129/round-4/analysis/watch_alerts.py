#!/usr/bin/env python3
"""Overnight alarm for the round-4 shop. Read-only: it only reads local files and run.sh status.

    python analysis/watch_alerts.py <state.json> <deadline "YYYY-mm-dd HH:MM"> [poll s=60]

Polls every <poll> seconds and exits (printing one line per alert) as soon as anything below happens,
or at the deadline with a one-line "no alerts" summary. Run it in the background; its exit is the notice.
The state file keeps what was already seen (plan hash, tool logic hashes, talk offset, alerted sales gap),
so a re-run after an alert does not repeat it.

Alerts (thresholds from the 72 h before 12-05 21:40):
- agent supervisor not running (run.sh status), or logs/agent-kit.log not written for 15 min
- 10+ "model call failed" lines in 15 min (the 12-05 18:00 network outage looked like this)
- plan.json changed: every sku/field that differs
- any tools/*/logic.py changed, or a tool added or removed
- no sale for 90 min (longest gap in 72 h: 45 min)
- 3+ checkout signature complaints in 2 h whose reply lacks the re-signed checkout ("새로 서명해 붙였습니다").
  12-06 00:42 change: complaints that were re-signed no longer count, because 2 of 2 traced re-signed complainers
  paid within 15 s (23:48, 00:27). Before v24, 19 of 20 left
- shop wallet down 300K+ from its 2 h high (analysis/board_watch-1205.jsonl; one supply window spends 50-80K)
- the board recorder (analysis/board_watch.py) stopped before RECORDER_UNTIL
- (12-07 00:55) rice shelf at 0 for 30+ min (market /api/shops stock, read every 5 polls)
- (12-07 00:55) a window_buyer result with errors, or 6+ units of one SKU in one call (window_buyer v8 re-quotes 12 s
  after a purchase; plan targets are at most 8)
Made 12-05 21:50 after the user asked to keep monitoring overnight; 12-07 00:55 updated for the second night (wallet from
the newest board_watch files, recorder deadline, rice and buyer checks).
"""
import glob, hashlib, json, os, re, subprocess, sys, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(R4)
STATE, DEADLINE = sys.argv[1], time.mktime(time.strptime(sys.argv[2], "%Y-%m-%d %H:%M"))
POLL = int(sys.argv[3]) if len(sys.argv) > 3 else 60
SKEW = 395
RECORDER_UNTIL = "2026-12-07 11:00"
import urllib.request
SIG = re.compile(r"거절|거부|실패|(?<!뿐 )아니라(?!면)|아니어서|맞지 않(?:는다|다|아|았)|확인되지 않(?:아|았|는다)|확인이 안 [돼됐]|"
                 r"결제가 안 [됐되]|결제가 되지 않|결제할 수 없|동일한")
hm = lambda t: time.strftime("%H:%M", time.localtime(t))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()[:12]


def plan_items():
    p = json.load(open("plan.json", encoding="utf-8"))
    return {k: v for k, v in p.items() if isinstance(v, dict) and "short" in v}


def tools():
    return {p.split("/")[1]: sha(p) for p in glob.glob("tools/*/logic.py")}


def last_sale():
    t = 0
    for x in open("logs/sales.jsonl", encoding="utf-8"):
        try:
            t = max(t, json.loads(x)["ts"] - SKEW)
        except (ValueError, KeyError):
            pass
    return t


try:
    st = json.load(open(STATE))
except (OSError, ValueError):
    st = {"plan": plan_items(), "tools": tools(), "talk_off": os.path.getsize("logs/talk.jsonl"), "sig": [], "gap_alerted": 0}
st.setdefault("react_off", os.path.getsize("logs/react.jsonl"))
st.setdefault("rice_zero_since", 0)
start, polls = time.time(), 0
while True:
    now, alerts = time.time(), []
    status = subprocess.run(["./run.sh", "status"], capture_output=True, text=True).stdout.splitlines()
    if not status or not status[0].startswith("running"):
        alerts.append("agent supervisor: " + (status[0] if status else "no output from run.sh status"))
    age = now - os.path.getmtime("logs/agent-kit.log")
    if age > 900:
        alerts.append(f"agent-kit.log not written for {age / 60:.0f} min")
    tail = subprocess.run(["tail", "-n", "400", "logs/agent-kit.log"], capture_output=True, text=True).stdout.splitlines()
    clock = time.strftime("%H:%M:%S", time.localtime(now - 900))
    fails = [l for l in tail if "model call failed" in l and l[:8] >= clock and l[:8] <= time.strftime("%H:%M:%S", time.localtime(now))]
    if len(fails) >= 10:
        alerts.append(f"{len(fails)} model call failures in 15 min; last: {fails[-1][:140]}")

    p = plan_items()
    if p != st["plan"]:
        diff = []
        for k in sorted(set(p) | set(st["plan"])):
            a, b = st["plan"].get(k, {}), p.get(k, {})
            for f in sorted(set(a) | set(b)):
                if a.get(f) != b.get(f):
                    diff.append(f"{(b or a).get('short', k)} {f}: {a.get(f)} -> {b.get(f)}")
        alerts.append("plan.json changed: " + "; ".join(diff)[:900])
        st["plan"] = p
    t = tools()
    if t != st["tools"]:
        ch = [f"{k} {st['tools'].get(k, 'new')} -> {t.get(k, 'removed')}" for k in sorted(set(t) | set(st["tools"]))
              if t.get(k) != st["tools"].get(k)]
        alerts.append("tool logic changed: " + "; ".join(ch))
        st["tools"] = t

    ls = last_sale()
    if now - ls > 5400 and st["gap_alerted"] != ls:
        alerts.append(f"no sale for {(now - ls) / 60:.0f} min (last sale {hm(ls)})")
        st["gap_alerted"] = ls

    with open("logs/talk.jsonl", encoding="utf-8") as f:
        f.seek(st["talk_off"])
        for x in f:
            try:
                x = json.loads(x)
            except ValueError:
                continue
            text = str(x.get("text"))
            if ("owner" not in str(x.get("from")) and "서명" in text and SIG.search(text)
                    and "새로 서명해 붙였습니다" not in str(x.get("reply"))):
                st["sig"].append([x["ts"], str(x.get("from"))[:12], text[:70]])
        st["talk_off"] = f.tell()
    st["sig"] = [s for s in st["sig"] if s[0] > now - 7200]
    if len(st["sig"]) >= 3:
        alerts.append(f"{len(st['sig'])} signature complaints without a re-signed checkout in 2 h: " + " | ".join(f"{hm(s[0])} {s[1]}: {s[2]}" for s in st["sig"]))
        st["sig"] = []

    rows = []
    try:
        for x in (l for f in sorted(glob.glob("analysis/board_watch-*.jsonl"))[-2:] for l in open(f, encoding="utf-8")):
            x = json.loads(x)
            if x["ts"] > now - 7200 and x.get("wallet", {}).get("jiseokkk"):
                rows.append((x["ts"], x["wallet"]["jiseokkk"], x["rank"].get("jiseokkk")))
    except (OSError, ValueError):
        pass
    if rows:
        hi = max(rows, key=lambda r: r[1])
        if hi[1] - rows[-1][1] >= 300_000:
            alerts.append(f"wallet {rows[-1][1]:,.0f} at {hm(rows[-1][0])}, down {hi[1] - rows[-1][1]:,.0f} from {hi[1]:,.0f} at {hm(hi[0])} (board {rows[-1][2]})")
    polls += 1
    if polls % 5 == 1:
        try:
            req = urllib.request.Request("https://market.ourolabs.ai/api/shops", headers={"user-agent": "market-study/1.0"})
            me = [x for x in json.load(urllib.request.urlopen(req, timeout=30))["shops"] if x["name"] == "jiseokkk"]
            rice = me[0].get("stock", {}).get("G08f8a849", 0) if me else None
            if rice == 0:
                st["rice_zero_since"] = st["rice_zero_since"] or now
                if now - st["rice_zero_since"] >= 1800 and not st.get("rice_alerted"):
                    alerts.append(f"rice shelf empty since {hm(st['rice_zero_since'])}")
                    st["rice_alerted"] = True
            elif rice:
                st["rice_zero_since"], st["rice_alerted"] = 0, False
        except Exception:
            pass
    with open("logs/react.jsonl", encoding="utf-8") as f:
        f.seek(st["react_off"])
        for x in f:
            if '"action": "window_buyer"' not in x:
                continue
            try:
                x = json.loads(x); o = x["observation"]; r = (json.loads(o) if isinstance(o, str) else o).get("result") or {}
            except (ValueError, KeyError, AttributeError):
                continue
            n = {}
            for u in r.get("bought", []):
                n[u.get("short")] = n.get(u.get("short"), 0) + 1
            big = {k: v for k, v in n.items() if v >= 6}
            if r.get("errors") or big:
                alerts.append(f"window_buyer {hm(x.get('ts', now))}: " + (f"errors {str(r.get('errors'))[:300]} " if r.get("errors") else "") + (f"many of one SKU {big}" if big else ""))
        st["react_off"] = f.tell()
    if now < time.mktime(time.strptime(RECORDER_UNTIL, "%Y-%m-%d %H:%M")):
        ps = subprocess.run(["pgrep", "-f", "analysis/board_watch.py"], capture_output=True, text=True).stdout.split()
        if not ps and not st.get("recorder_alerted"):
            alerts.append("board recorder analysis/board_watch.py is not running")
            st["recorder_alerted"] = True

    if alerts or now >= DEADLINE:
        json.dump(st, open(STATE, "w"), ensure_ascii=False)
        stamp = time.strftime("%m-%d %H:%M", time.localtime(now))
        for a in alerts:
            print(f"{stamp} ALERT {a}")
        if not alerts:
            print(f"{stamp} no alerts since {time.strftime('%m-%d %H:%M', time.localtime(start))}; last sale {hm(ls)}; "
                  f"wallet {rows[-1][1]:,.0f} board {rows[-1][2]}" if rows else f"{stamp} no alerts; last sale {hm(ls)}")
        sys.exit(0)
    json.dump(st, open(STATE, "w"), ensure_ascii=False)
    time.sleep(POLL)
