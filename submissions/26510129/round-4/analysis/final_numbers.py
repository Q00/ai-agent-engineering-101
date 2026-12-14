#!/usr/bin/env python3
"""Final numbers of Round 4 for REPORT.md, from the files in this folder only (no market call except hourly_status.py
for the board). Written 12-14 22:5x for the close at 23:59; run after the close:

    python3 analysis/final_numbers.py            -> prints markdown and writes analysis/final-<mmdd-hhmm>.md

Sources: logs/sales.jsonl (each settled sale with its unit cost and fee), logs/react.jsonl (every step; "by": "kernel"
marks the kit copy's kernel since 12-14 20:36), logs/forge.jsonl, tool_lifecycle.jsonl, logs/agent-kit.log (the
"[maroo] ... sent ... tOKRW" payment lines), INTERVENTIONS.md (owner messages), the last shop_ops_read (wallet, stock).
"""
import collections, json, os, re, subprocess, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(R4)
START = 5_000_000
SWITCH = time.mktime(time.strptime("2026-12-14 20:36", "%Y-%m-%d %H:%M"))   # kernel kit copy live
CLOSE = time.mktime(time.strptime("2026-12-15 00:00", "%Y-%m-%d %H:%M"))
day = lambda t: time.strftime("%m-%d", time.localtime(t))


def jl(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for l in f:
            try:
                yield json.loads(l)
            except ValueError:
                continue


out = []
w = out.append

# wallet and stock: the newest complete shop_ops_read
last = None
for d in jl("logs/react.jsonl"):
    if d.get("action") == "shop_ops_read" and str(d.get("observation", "")).endswith("}"):
        last = d
res = json.loads(last["observation"])["result"]
w(f"# Round 4 final numbers ({time.strftime('%m-%d %H:%M')})\n")
w(f"- wallet {res['balance']:,} (start {START:,}, {res['balance'] - START:+,}); read at {time.strftime('%m-%d %H:%M', time.localtime(last['ts']))}")
w(f"- stock left {res['stock_units']} units at cost {res['stock_value_at_cost']:,}")

# board (hourly_status prints "board top 6: ... | us N | yeonsong2 M")
try:
    hs = subprocess.run(["python3", "analysis/hourly_status.py"], capture_output=True, text=True, timeout=150).stdout
    b = next((l for l in hs.splitlines() if l.startswith("board top")), "")
    w(f"- {b}")
    for l in hs.splitlines():
        if re.match(r"\s+\d+ .+: [\d,]+ ", l):
            w(f"  - cash {l.strip()}")
except Exception as e:
    w(f"- board: hourly_status failed ({type(e).__name__})")

# sales
sales = [s for s in jl("logs/sales.jsonl") if s.get("ts", 0) < CLOSE]
rev = sum(s.get("price") or 0 for s in sales)
left = sum(s.get("cash_left") or 0 for s in sales)
w(f"\n## Sales (logs/sales.jsonl)\n\n- {len(sales):,} sales, revenue {rev:,}, cash left after unit cost and fee {left:,.0f}")
by = collections.defaultdict(lambda: [0, 0, 0.0])
for s in sales:
    k = (s.get("name") or s.get("sku"))[:28]
    by[k][0] += 1
    by[k][1] += s.get("price") or 0
    by[k][2] += s.get("cash_left") or 0
w("\n| product | sold | revenue | cash left |\n|---|---|---|---|")
for k, (n, r, c) in sorted(by.items(), key=lambda x: -x[1][2])[:12]:
    w(f"| {k} | {n} | {r:,} | {c:,.0f} |")
per_day = collections.Counter(day(s["ts"]) for s in sales)
w("\nper day: " + ", ".join(f"{d} {n}" for d, n in sorted(per_day.items())))

# steps: LLM (the Mind) vs kernel
steps = list(jl("logs/react.jsonl"))
llm = [d for d in steps if d.get("by") != "kernel"]
ker = [d for d in steps if d.get("by") == "kernel"]
w(f"\n## Steps (logs/react.jsonl)\n\n- {len(steps):,} steps: LLM {len(llm):,}, kernel {len(ker):,}")
pre = [d for d in llm if SWITCH - 6 * 3600 <= d.get("ts", 0) < SWITCH]
post_l = [d for d in llm if SWITCH <= d.get("ts", 0) < CLOSE]
post_k = [d for d in ker if d.get("ts", 0) < CLOSE]
hrs = max((min(time.time(), CLOSE) - SWITCH) / 3600, 0.01)
w(f"- 6 h before the switch: LLM {len(pre)} steps ({len(pre) / 6:.0f}/h); after (to the close, {hrs:.1f} h): "
  f"LLM {len(post_l)} ({len(post_l) / hrs:.0f}/h), kernel {len(post_k)} ({len(post_k) / hrs:.0f}/h)")
post_actions = collections.Counter(d.get("action") for d in post_l)
w(f"- the LLM's moves after the switch: {dict(post_actions.most_common())}")
kw = [d for d in post_k if d.get("action") == "window_buyer" and "call 1" in str(d.get("thought"))]
kb = 0
kerr = 0
for d in post_k:
    if d.get("action") == "window_buyer":
        try:
            r = json.loads(d["observation"])
            kb += len((r.get("result") or {}).get("bought") or [])
            kerr += 0 if r.get("ok") and not (r.get("result") or {}).get("errors") else 1
        except (ValueError, KeyError, TypeError):
            pass
w(f"- kernel supply windows run: {len(kw)}, units bought {kb}, window_buyer calls with an error {kerr}")
skipped = [d for d in llm if SWITCH - 6 * 3600 <= d.get("ts", 0) < SWITCH and "12시간" in str(d.get("thought"))]
w(f"- the LLM's steps citing its '12 hours before the close, no buying' note in the 6 h before the switch: {len(skipped)}")

# forge and tools
fg = list(jl("logs/forge.jsonl"))
vers = collections.Counter(f.get("tool") for f in fg if f.get("passed"))
life = list(jl("tool_lifecycle.jsonl")) if os.path.exists("tool_lifecycle.jsonl") else []
w(f"\n## Tools\n\n- forge attempts {len(fg)}, passed {sum(1 for f in fg if f.get('passed'))}, tools {len(vers)}; "
  f"most versions: {', '.join(f'{k} {v}' for k, v in vers.most_common(5))}")
w(f"- lifecycle records {len(life)}: {dict(collections.Counter(str(x.get('decision') or x.get('event') or x.get('action')) for x in life))}")

# payments and owner messages
kit = open("logs/agent-kit.log", encoding="utf-8", errors="replace").read()
pays = re.findall(r"\[maroo\] (\w+) sent ([\d.]+) tOKRW", kit)
w(f"\n## Payments and owner\n\n- payment lines in logs/agent-kit.log: {len(pays)} ({dict(collections.Counter(t for t, _ in pays))})")
iv = open("INTERVENTIONS.md", encoding="utf-8").read()
nums = [int(x) for x in re.findall(r"Owner message (\d+)", iv)]
w(f"- owner messages: {max(nums) if nums else 0} (INTERVENTIONS.md); sent by the server crontab: {iv.count('sent by harness/owner_cron.py')}")
try:
    st = subprocess.run(["./run.sh", "status"], capture_output=True, text=True, timeout=30).stdout
    w("- " + next((l for l in st.splitlines() if "OpenAI spend" in l), "spend: n/a"))
except Exception:
    pass

text = "\n".join(out) + "\n"
print(text)
path = f"analysis/final-{time.strftime('%m%d-%H%M')}.md"
open(path, "w", encoding="utf-8").write(text)
print("wrote", path)
