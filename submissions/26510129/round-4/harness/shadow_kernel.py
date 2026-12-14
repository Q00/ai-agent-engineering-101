#!/usr/bin/env python3
"""Shadow operations kernel: what the proposed two-speed structure would have done, measured on the live shop's own
records. Read-only: it never calls the market, the kit or the agent. (The person, 12-12 23:4x, "일단 그러자" to building the
new structure in shadow mode instead of switching the live shop two days before the close.)

    python harness/shadow_kernel.py            # recompute everything, write harness/out/shadow/summary.{json,md}

The proposed structure: a code kernel runs the routine rhythm on the market clock (supply-window buys, forum posts,
stock reads, ledger records) and executes the shop's rules as data (harness/shadow_rules.json); an LLM strategist runs
about once an hour on a KPI table. This script replays logs/react.jsonl, logs/sales.jsonl and the window_buyer records
against that design:

  1. LLM steps per day and the share a timer could replace (the routine actions).
  2. Supply windows (from shop_ops_read opens_at): how many the LLM loop covered with a window_buyer call, how late;
     windows during gaps with no reads are inferred from the median window spacing and counted as missed.
  3. Rules as data: on the quotes window_buyer actually saw, what the rules would have added (rice fallback grades
     while A+B rice is under the floor). The base buy logic is the same code as window_buyer, so it matches by design.
  4. Missed windows priced at the average of the covered windows of the 72 h before (units, spend, margin per unit).
  5. Product trial rule evaluated now: products with a target but few sales in 24 h.
"""
import collections, json, os, re, statistics, time

R4 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(R4, "harness", "out", "shadow")
os.makedirs(OUT, exist_ok=True)
RULES = json.load(open(os.path.join(R4, "harness", "shadow_rules.json"), encoding="utf-8"))
PLAN = json.load(open(os.path.join(R4, "plan.json"), encoding="utf-8"))
ROUTINE = set(RULES["routine_actions"])
RICE = "G08f8a849"
day = lambda t: time.strftime("%m-%d", time.localtime(t))
hm = lambda t: time.strftime("%m-%d %H:%M", time.localtime(t))


def events():
    with open(os.path.join(R4, "logs", "react.jsonl"), encoding="utf-8", errors="replace") as f:
        for l in f:
            try:
                yield json.loads(l)
            except ValueError:
                continue


def rice_group(o):
    """(A, B, C) rice units in a stock read, or None when the read is cut before the rice group ends."""
    try:
        g = [u.get("grade") for u in json.loads(o)["result"]["stock"] if u.get("sku") == RICE]
    except (ValueError, KeyError, TypeError):
        ms = list(re.finditer(r'\{"sku": "%s", "grade": "([ABC])"' % RICE, o))
        if not ms or '{"sku": "G' not in o[ms[-1].end():]:
            return None
        g = [m.group(1) for m in ms]
    return g.count("A"), g.count("B"), g.count("C")


steps = collections.defaultdict(collections.Counter)
kernel_steps = collections.defaultdict(collections.Counter)   # 12-14 20:4x: the live kernel's own steps ("by": "kernel")
llm_hour, kernel_hour = collections.Counter(), collections.Counter()   # per hour, for before/after the switch
opens, buys, rice_at = [], [], []          # window opening times, window_buyer calls, (ts, A, B, C)
for d in events():
    ts, act, o = d.get("ts", 0), d.get("action"), d.get("observation") or ""
    if d.get("by") == "kernel":
        kernel_steps[day(ts)][act] += 1
        kernel_hour[time.strftime("%m-%d %H", time.localtime(ts))] += 1
    else:
        steps[day(ts)][act] += 1
        llm_hour[time.strftime("%m-%d %H", time.localtime(ts))] += 1
    if act == "shop_ops_read":
        m = re.search(r'"opens_in_seconds": (-?\d+)', o)
        if m:
            opens.append(ts + int(m.group(1)))
        r = rice_group(o)
        if r:
            rice_at.append((ts,) + r)
    elif act == "window_buyer":
        try:
            res = json.loads(o)["result"]
        except (ValueError, KeyError, TypeError):
            continue
        if "bought" in res or "declined" in res:
            buys.append((ts, res))

# 1. LLM steps a timer could replace
step_rows = []
for k in sorted(steps):
    tot = sum(steps[k].values())
    rout = sum(v for a, v in steps[k].items() if a in ROUTINE)
    step_rows.append({"day": k, "steps": tot, "routine": rout, "judgment": tot - rout,
                      "kernel_steps": sum(kernel_steps[k].values())})
hours_tbl = [{"hour": h, "llm": llm_hour[h], "kernel": kernel_hour[h]} for h in sorted(set(llm_hour) | set(kernel_hour))[-8:]]

# 2. supply windows and coverage
opens.sort()
wins = []
for t in opens:
    if not wins or t - wins[-1] > 120:
        wins.append(t)
gaps = [b - a for a, b in zip(wins, wins[1:]) if b - a < 3600]
spacing = statistics.median(gaps) if gaps else 1200
known = list(wins)
for a, b in zip(known, known[1:]):            # inferred windows inside gaps with no stock reads (agent down)
    t = a + spacing
    while t < b - spacing / 2:
        wins.append(t)
        t += spacing
inferred = set(wins) - set(known)
wins.sort()
buy_ts = [t for t, _ in buys]
win_rows = []
for w in wins:
    calls = [t for t in buy_ts if w - 90 <= t <= w + 240]
    win_rows.append({"open": w, "inferred": w in inferred, "covered": bool(calls),
                     "latency_s": round(min(calls) - w) if calls else None})

# 3. rules as data on the quotes the agent actually saw
fb = RULES["rice_fallback"]
max_cost = PLAN[RICE].get("max_cost", {})
extra, win_need = [], {}
for ts, res in buys:
    prev = [r for r in rice_at if r[0] <= ts]
    if not prev or ts - prev[-1][0] > 1800 or ts < time.mktime(time.strptime(fb["from"], "%Y-%m-%d %H:%M")):
        continue
    _, a, b, c = prev[-1]
    bought_rice = sum(1 for u in res.get("bought", []) if u.get("sku") == RICE)
    need = (res.get("still_needed") or {}).get(RICE, 0)
    wk = next((w for w in wins if w - 90 <= ts <= w + 240), ts)
    need = min(need, win_need.setdefault(wk, need))
    if a + b + bought_rice >= fb["floor_ab"] or need <= 0:
        continue
    for u in res.get("declined", []):
        if (u.get("sku") == RICE and u.get("why") == "매입 등급 아님" and u.get("grade") in fb["extra_grades"]
                and float(u.get("cost") or 0) <= float(max_cost.get(u["grade"], 0))
                and float(u.get("hours_left") or 0) >= fb["min_hours"] and need > 0):
            price = PLAN[RICE]["price"][u["grade"]]
            extra.append({"ts": ts, "grade": u["grade"], "cost": u["cost"], "left": round(price * 0.99 - 210 - u["cost"])})
            need -= 1
            win_need[wk] -= 1
seen, extra_u = set(), []
for e in extra:                               # the same quote is re-shown for 120 s; count it once
    k = (e["grade"], e["cost"])
    if k not in seen:
        seen.add(k)
        extra_u.append(e)

t_rule = time.mktime(time.strptime(fb["from"], "%Y-%m-%d %H:%M"))
r_since = [r for r in rice_at if r[0] >= t_rule]
b0 = sum(min(t2 - t1, 900) for (t1, a1, b1, c1), (t2, *_rest) in zip(r_since, r_since[1:]) if b1 == 0)
all0 = sum(min(t2 - t1, 900) for (t1, a1, b1, c1), (t2, *_rest) in zip(r_since, r_since[1:]) if a1 + b1 + c1 == 0)

# 4. missed windows priced from the covered windows of the 72 h before
sales = [json.loads(l) for l in open(os.path.join(R4, "logs", "sales.jsonl"), encoding="utf-8") if l.strip()]
miss = [w for w in win_rows if not w["covered"] and w["open"] >= time.mktime(time.strptime("2026-12-01 00:00", "%Y-%m-%d %H:%M"))]   # 11-27/28 were the build days
cost_missed = []
for w in miss:
    base = [x for x in win_rows if x["covered"] and w["open"] - 72 * 3600 <= x["open"] < w["open"]]
    units = [sum(len(r.get("bought", [])) for t, r in buys if x["open"] - 90 <= t <= x["open"] + 240) for x in base]
    s72 = [s for s in sales if w["open"] - 72 * 3600 <= s["ts"] + 395 < w["open"]]
    per_unit = sum(s.get("cash_left") or 0 for s in s72) / max(len(s72), 1)
    cost_missed.append({"open": w["open"], "units": statistics.mean(units) if units else 0, "left_per_unit": per_unit})

# 5. product trial rule, now
tr = RULES["product_trial"]
now = time.time()
sold24 = collections.Counter(s["sku"] for s in sales if s["ts"] + 395 >= now - 24 * 3600)
trial_flags = [{"sku": k, "short": p.get("short"), "target": p.get("target"), "sold_24h": sold24[k]}
               for k, p in PLAN.items() if isinstance(p, dict) and (p.get("target") or 0) > 0 and sold24[k] < tr["min_sold_24h"]]

# 6. outcome-based tool evaluation (added 12-12 23:5x, the person: "그림자로 돌고 있는거에 남은 한계 반영해줘"):
# the live audit only asks whether a tool crashed; here each core tool is judged by what it achieved in the last 24 h
# and a shadow ticket is raised when it falls short. Nothing is sent: the tickets are what the kernel would open.
to = RULES["tool_outcomes"]
day0 = now - 24 * 3600
missed, partial = {}, []
for ts, res in buys:
    if ts >= now - 72 * 3600 and res.get("errors"):
        partial.append({"ts": ts, "error": str(res["errors"][0].get("error"))[:80]})
    if ts < day0:
        continue
    need = res.get("still_needed") or {}
    for u in res.get("declined", []):
        p = PLAN.get(u.get("sku"))
        if not p or need.get(u.get("sku"), 0) <= 0 or u.get("why") in ("매입 등급 아님", "남은 시간 부족"):
            continue                    # grade and shelf-life declines are rules on purpose; cost and budget ones are the question
        left = round((p.get("price") or {}).get(u.get("grade"), 0) * 0.99 - 210 - float(u.get("cost") or 0))
        if left >= to["window_buyer_missed_left_min"]:
            missed[(u["sku"], u.get("grade"), u.get("cost"))] = {"short": p.get("short"), "why": u.get("why"), "left": left}
talk = []
with open(os.path.join(R4, "logs", "talk.jsonl"), encoding="utf-8", errors="replace") as f:
    for l in f:
        try:
            e = json.loads(l)
        except ValueError:
            continue
        if e.get("ts", 0) >= day0 and "owner" not in str(e.get("from")):
            talk.append(e)
quotes = sum(1 for e in talk if "첨부한 결제서" in str(e.get("reply") or ""))
paid = sum(1 for s in sales if s["ts"] + 395 >= day0)
sig = re.compile(r"서명[이가]?\s*(확인되지|확인이 안|확인 안|검증되지|맞지 않|일치하지)|결제가 거절|거절됐")
complaints = sum(1 for e in talk if sig.search(str(e.get("text") or "")))
shadow_tickets = []
by_why = collections.Counter(m["why"] for m in missed.values())
if len(missed) >= to["window_buyer_missed_per_day_ticket"]:
    shadow_tickets.append({"tool": "window_buyer", "kind": "tune",
                           "reason": f"24시간 동안 거절한 견적 {len(missed)}개는 사도 1개에 {to['window_buyer_missed_left_min']}원 넘게 남았어요 "
                                     f"({', '.join(f'{k} {v}' for k, v in by_why.items())}, 합계 약 {sum(m['left'] for m in missed.values()):,}원): 원가 상한과 예산을 품목별 plan 데이터로"})
if len(partial) >= to["partial_failures_72h_ticket"]:
    shadow_tickets.append({"tool": "window_buyer", "kind": "repair",
                           "reason": f"72시간 동안 결제 후 확인이 안 된 매입 {len(partial)}건 (마지막 {hm(partial[-1]['ts'])}): 다시 사기 전에 거래 해시부터 조회"})
conv = paid / quotes if quotes else None
if conv is not None and conv < to["handler_conversion_min"]:
    shadow_tickets.append({"tool": "shop_handler", "kind": "improve",
                           "reason": f"24시간 결제서 {quotes}장 중 판매 {paid}건 ({conv:.0%}): 등급 사다리(B와 알뜰 C) 제시"})
if complaints >= to["signature_complaints_24h_ticket"]:
    shadow_tickets.append({"tool": "shop_handler", "kind": "investigate",
                           "reason": f"24시간 동안 손님 {complaints}명이 결제서 서명이 확인되지 않는다고 함"})

# 7. event-driven maintenance: the agent lists tickets every few minutes; the kernel would call maintenance only when
# the audit opens a ticket (one list + one record each)
life = [json.loads(l) for l in open(os.path.join(R4, "tool_lifecycle.jsonl"), encoding="utf-8") if l.strip()]
maint = []
for r in step_rows[-8:]:
    tickets_that_day = sum(1 for e in life if day(e.get("ts", 0)) == r["day"])
    maint.append({"day": r["day"], "calls": steps[r["day"]]["tool_maintenance"],
                  "needed": tickets_that_day * RULES["maintenance"]["calls_per_ticket"]})

summary = {
    "generated": hm(now),
    "tool_outcomes_24h": {"window_buyer_missed": len(missed), "missed_by_reason": dict(by_why),
                          "missed_left": sum(m["left"] for m in missed.values()),
                          "partial_failures_72h": len(partial), "handler_quotes": quotes, "sales": paid,
                          "signature_complaints": complaints},
    "shadow_tickets": shadow_tickets,
    "maintenance_calls": maint,
    "llm_steps_by_day": step_rows[-8:],
    "steps_by_hour": hours_tbl,
    "windows": {"known": len(known), "inferred_in_gaps": len(inferred), "covered": sum(w["covered"] for w in win_rows),
                "missed": len(miss), "spacing_s": spacing,
                "median_latency_s": statistics.median([w["latency_s"] for w in win_rows if w["latency_s"] is not None] or [0])},
    "missed_windows_by_day": dict(collections.Counter(day(w["open"]) for w in miss)),
    "missed_estimate": {"units": round(sum(c["units"] for c in cost_missed)),
                        "left": round(sum(c["units"] * c["left_per_unit"] for c in cost_missed))},
    "rice_b_empty_hours_since_rule_start": round(b0 / 3600, 1), "rice_all_empty_hours": round(all0 / 3600, 1),
    "rule_rice_fallback": {"since": fb["from"], "extra_units": len(extra_u),
                           "by_grade": dict(collections.Counter(e["grade"] for e in extra_u)),
                           "left_estimate": sum(e["left"] for e in extra_u)},
    "product_trial_flags_now": trial_flags,
}
json.dump(summary, open(os.path.join(OUT, "summary.json"), "w"), ensure_ascii=False, indent=1)
with open(os.path.join(OUT, "windows.jsonl"), "w") as f:
    for w in win_rows:
        f.write(json.dumps(w) + "\n")

md = [f"# Shadow kernel ({summary['generated']})", "",
      "| day | LLM steps | routine (a timer could do it) | judgment |", "|---|---|---|---|"]
md += [f"| {r['day']} | {r['steps']} | {r['routine']} ({r['routine'] / max(r['steps'], 1):.1%}) | {r['judgment']} |" for r in step_rows[-8:]]
md += ["", "Live kernel (kit/ copy, since 12-14 20:4x): steps per hour, LLM (the Mind) vs kernel (code)", "",
       "| hour | LLM steps | kernel steps |", "|---|---|---|"] + [f"| {r['hour']} | {r['llm']} | {r['kernel']} |" for r in hours_tbl]
W = summary["windows"]
md += ["", f"Supply windows: {W['known']} seen in stock reads + {W['inferred_in_gaps']} inferred in gaps (every {W['spacing_s'] / 60:.0f} min); "
       f"covered by a window_buyer call {W['covered']}, missed {W['missed']}, median start {W['median_latency_s']} s after opening.",
       f"Missed windows since 12-01 by day: {summary['missed_windows_by_day']}; priced at the 72 h average: about {summary['missed_estimate']['units']} units, "
       f"{summary['missed_estimate']['left']:,} credits left on them.",
       f"Rice fallback rule (as data, since {fb['from']}): {len(extra_u)} more units on quotes the agent declined "
       f"({summary['rule_rice_fallback']['by_grade']}), about {summary['rule_rice_fallback']['left_estimate']:,} credits left IF every one sold (upper bound; "
       f"rice B was at 0 for {summary['rice_b_empty_hours_since_rule_start']} h and all rice for {summary['rice_all_empty_hours']} h of the read time since then, "
       f"which is where extra units would sell instead of replacing a B sale).",
       "Product trial rule now (target > 0, under %d sold in 24 h): " % tr["min_sold_24h"]
       + (", ".join(f"{x['short']} ({x['sold_24h']})" for x in trial_flags) or "none")]
O = summary["tool_outcomes_24h"]
md += ["", "## Tools judged by outcome (24 h; the live audit only counts crashes)",
       f"- window_buyer: {O['window_buyer_missed']} declined quotes would have left >= {to['window_buyer_missed_left_min']} each "
       f"({O['missed_by_reason']}), about {O['missed_left']:,}; paid-but-unconfirmed buys in 72 h: {O['partial_failures_72h']}",
       f"- shop_handler: checkouts quoted {O['handler_quotes']}, sales {O['sales']}"
       + (f" ({O['sales'] / O['handler_quotes']:.0%})" if O['handler_quotes'] else "") + f"; signature complaints {O['signature_complaints']}",
       "- shadow tickets the kernel would open: " + ("; ".join(f"[{t['kind']}] {t['tool']}: {t['reason']}" for t in shadow_tickets) or "none"),
       "", "## Maintenance calls: the agent's polling vs event-driven",
       "| day | tool_maintenance calls | needed (tickets x %d) |" % RULES["maintenance"]["calls_per_ticket"], "|---|---|---|"]
md += [f"| {m['day']} | {m['calls']} | {m['needed']} |" for m in maint]
open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
print("\n".join(md))
