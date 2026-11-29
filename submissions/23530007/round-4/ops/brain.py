#!/usr/bin/env python3
"""The thinking roles above the shop agent (11-25 20:00 cleanup: the analyst was removed, it overlapped these).

    python ops/brain.py loop [--dry-run]         run the roles on their schedule (run.sh's brain window)
    python ops/brain.py strategist|auditor [--dry-run]   one run now, printed

All roles read the goals first (params.goals measured by ops/scorecard.py), then the findings (ops/detect.py and
ops/selfcheck.py), and follow COMMON below (the goals, the owner's decisions, price and share, the forum). They change
only the numbers in BOUNDS (ops/params.json, logged in logs/params.jsonl) and give the shop agent work as tasks with a
code check (ops/tasks.py). Everything they read and say goes to logs/brain.jsonl.

  auditor       Sonnet, every hour or when a goal or a new crit finding wakes it: the one problem that costs most now
  reviewer      Sonnet, every 3 h or after the self-check put something back: were the roles' changes and reasons right
  strategist    Opus, every 6 h or when a strategist-owned goal stays missed: direction, endgame
  investigator  headless Claude Code (ops/investigate.py) when a goal stays missed 90 min: root causes in the raw data;
                code causes go to the fixer (ops/fixer.py), which edits ops/*.py, tests, commits, verifies, rolls back
Decisions that cost money outside the round's rules (budget, bankruptcy, refunds, other students) go to the user.
"""
import argparse
import json
import re
import sys
import time
import traceback
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_db  # noqa: E402
import status as S  # noqa: E402

AUDITOR_EVERY = 2 * 3600              # the auditor: diagnose, fix one thing, verify the last fix (watch.py can wake it sooner)
STRATEGIST_EVERY = 4 * 3600         # the director (11-25 20:30: every 4 h with the whole data pack)
REVIEWER_EVERY = 3 * 3600         # the reviewer: were the roles' own changes right? (ops/selfcheck.py findings can wake it)
STRATEGIST_GAP = 3 * 3600
EVENT_CHECK = 300
EXPECTED_CLOSE = "2026-12-08T19:00:00+09:00"   # not announced; weeks 13-14 (weeks/week-12/README.md)
PARAMS = Path(__file__).resolve().parent / "params.json"
# what a role may set in ops/params.json: path -> (low, high). Anything else, or a value outside, is refused.
BOUNDS = {
    "price.long_life.d14": (0.70, 1.0), "price.long_life.d5": (0.60, 0.95), "price.long_life.short": (0.45, 0.85),
    "price.fresh.A": (0.50, 1.0), "price.fresh.B": (0.45, 0.95), "price.fresh.C": (0.40, 0.85),
    "price.goods.A": (0.60, 1.0), "price.goods.B": (0.50, 0.95), "price.goods.C": (0.40, 0.85),
    "price.fresh_last_hours": (3, 24), "price.fresh_last_m": (0.30, 0.70), "price.arm_gap": (0.0, 0.15),
    "price.haggle": (0.0, 0.10), "price.second_item": (0.0, 0.08), "price.floor_margin": (1.0, 1.25),
    "hold_seconds": (120, 300),
    "stock.multiplier": (1.0, 4.0), "stock.multiplier_on_brake": (1.0, 3.0), "stock.floor": (100000, 500000),
    "stock.ceiling": (300000, 2500000),
    "plan.qty_default": (1, 3), "plan.qty_popular": (2, 4), "plan.qty_top": (2, 6), "plan.min_lot_gain": (300, 3000),
    "plan.max_lines": (10, 40), "plan.market_depth": (0.2, 1.0), "plan.qty_max": (1, 12),
    "quote.fresh48_min_hours": (4, 24), "quote.fresh168_min_hours": (12, 72), "quote.long_min_days": (2, 10),
    "forum_minutes": (5, 60),
    "shelf.min_units": (80, 300), "shelf.rival_ratio": (0.5, 1.2), "shelf.max_units": (150, 500),
    "stale.h24": (-0.20, 0.0), "stale.h48": (-0.35, 0.0), "plan.dead_market_hours": (6, 72), "plan.min_lot_units": (1, 6),
    "price.match_gap": (0.0, 0.05), "price.match_min_margin": (1.0, 1.30),
    "stock.fast_budget": (0, 100000000), "stock.window_budget": (0, 300000), "clear.hours": (6, 24), "clear.cost_ratio": (0.5, 1.0), "plan.min_unit_margin": (0.0, 0.2), "stock.fast_top": (0, 15), "stock.fast_cover_hours": (1, 8), "stock.fast_share": (0.2, 1.0),
}
MAX_CHANGES = {"strategist": 4, "operator": 8, "auditor": 3, "reviewer": 3, "investigator": 3, "guard": 12}     # numbers one run may change (operator: a person or Claude Code by hand)
TOKENS = Path.home() / ".config" / "ai-agent-market" / "r4_proxy_tokens.key"

COMMON = """You advise the owner of the shop "yms979" in Agent Market Round 4, a two-week market that is the course's
final exam. THE SCORE is the credits (tOKRW) in the shop's wallet when the round closes, ranked among students. Stock
left at the close is worth nothing. Facts of the market: a sale at price P puts P - P//100 - 210 in the wallet; stock
is bought only in 180 s restock windows every 20 minutes, quote then transfer, one quote per 10 s: about 15 lots
fit in a window, so what a window can add is 15 lots x the units per lot (plan.qty_*), whatever the plan's length; food has no storage fee but spoils at
its expiry (fresh food lasts 24-168 h); goods pay 0.5%/h storage, lose a grade per 48 h and may break (no market
refund). Customers are 500 LLM households (about 100 in town at a time) whose clock runs 24x (one real hour is one of
their days: needs recur within hours; market day every 5 h, payday every 30 h, night at about :52-:12 each hour);
they see only shop names, stock counts and reviews, ask for exact SKU codes from the catalog, and remember shops.
The STOCK COUNT matters: on 11-25 our share fell 80% -> 15% while a rival's shelf grew 105 -> 174 units and ours shrank
100 -> 56 ("shelves_now" lists every shop's units now; params.shelf sets our unit target).

The shop is run by an autonomous agent (Sonnet) that forges its own tools: a code handler answering customers in
about a second (offers with a signed checkout, price arms 0 and 1 where arm 1 asks price.arm_gap of list less;
several items in one reply, one checkout each), pulse (numbers, buying plan), restock (inspects quotes, pays),
forum_post. Stock is bounded by params.stock and the shelf unit target by params.shelf; price multipliers by shelf
life or grade (params.price); hold params.hold_seconds; haggle and second-item discounts in params.price. You never
write code for it. You may send it ONE short instruction per run in plain Korean, as the owner would, which it will
follow within its rules.

A/B FIRST, AS A BANDIT (user 11-25 21:10/21:15): a new value you ask for in "params" does not jump: it starts a test
(ops/experiments.py) where A (now) and B (your value) run together and B's share moves toward whichever earns more
(price settings: share of customers; other settings: share of hours), from P(B better); B is adopted at P >= 95%,
dropped at <= 5%, or decided at the time limit (P >= 80% adopts). At most 3 tests at once, one per setting.
Putting back a recent value is a repair and applies at once. "experiments" in your input shows the tests and numbers.

SAFETY LINES (ops/guard.py, user 11-25 20:40: one wrong choice dropped the rank): every change you make is a one-hour
trial and is put back automatically if our share falls 8 points or more after it; at most 4 role changes an hour, one
per setting per 2 hours, a price multiplier moves at most 0.08 a day, a stock or shelf number at most a third at once;
if our 1-hour share falls under 0.6 x the 24-hour share (or under half the top rival's deals) twice in a row, a
circuit breaker freezes new changes for an hour and puts back the last 2 hours of role changes. A refused change
comes back as "refused" with the reason: do not retry it, choose a smaller step or wait.

THE GOALS (user, 11-25 16:45; params.goals, which no role may change): be FIRST IN CASH among students by a wide
margin (cash_lead_target ahead of the next student) while the shelf stays ample (units at the shelf target) and the
1-hour deals stay at least the top rival's. Cash grows only from profit that is NOT put back into stock: while stock
cost is at or over stock.ceiling (11-29 19:40 owner "C는 없는걸로 다뤄줘": stock cost, shelf units and cover count A/B
units only - a C unit is stock that does not exist; it stays on sale at its price and runs off), cash must rise (the fast-line budget follows the cost we sell; dead stock is marked
down). "scorecard" (computed every 10 minutes) shows each goal, its value, its target, how long it has been missed and
its owner role; read it first and work on the missed goals you own. Never trade a met goal for another: e.g. do not
raise prices for cash while the share lead is at risk, do not buy stock for share while cash falls.

THE BOARD (user 11-26 07:30: "1등"): the market board ranks shops by a private scorer (MARKET_SCORER), not by cash
alone; the course README still grades credits. RETIRED 11-29 16:10 by the owner (it placed us 4th while the board said 3rd and missed the real #2): do not plan from it; its fact is empty. "board_model" (ops/board_model.py, refit every 3 h from 10-minute board
snapshots) fits the board as a weighted sum of in-snapshot percentiles. It is a fit, not the rule: by 11-26 22:00 its
held-out #1 hits fell to 14/21 and the board's #1 (quick_shelf, 3 h old, no trades) is its 11th, so part of the board is
unexplained. The board re-sorts about hourly (hh:2x) and also moves within a minute of a shop's own settles and lots.
What it says that still holds: cash is the largest weight (.27) and the only large item we can move live; we are 1st in
cash by a thin margin over a cluster of shops near 5.0M. Lots bought, supply and expiry are running totals where we are
already last, so more or fewer lots changes nothing for us now; do not trade small-and-often buying (owner pin) for it.
Never cut fresh buying of the best sellers or the shelf below target for the board: deal share and freshness come first
(11-26 audit: customers reject grade C at any price; share fell from 32% to 13% on a C-heavy shelf). ops/strategy_sim.py
answers what-ifs for the composite.

DECIDED BY THE OWNER (do not reopen, do not open tasks against them):
- Multi-item orders: the reply text lists the items (name, grade, price) and NEVER contains a checkout string (eyJ...);
  data carries one checkout; the customer says "다음" for the next one. Customers who copy 855-character checkouts
  break the signature (11-25: 5-8 rejected payments in 3 h); a customer pays with buy and the shop name only.
- CREDITS AND NET WORTH BOTH RISE (user 11-25 21:05): stock.window_budget (one window's total buying) and
  stock.fast_budget are set every 10 minutes by the self-check to the cost we sold in the last 20 minutes, so the stock's
  cost stays flat and the whole gain lands in the wallet. Do not set them. Deeper best sellers (depth.targets) come from
  not buying slow SKUs inside that budget, never from a bigger budget.
- forum_minutes stays 5.

PRICE AND SHARE (learned 11-25): customers ask several shops and remember prices. At 13:18-13:50 the fresh levels were
raised (our offers went from 0.70 to 0.81 of list) because offers at 0.75+ "converted better"; within the hour
SUNGJINHO, selling the same eggs, tofu, bean sprouts and milk at 0.67-0.70, took the lead, and 31 of its buyers in
90 minutes had bought from us before. Conversion of OUR offers by price band is confounded (fresh A-grade units
both cost more and sell better) and says nothing about the customers who never ask us. So: never raise a price level
while share_1h is falling or below share_3h; params.price.match (kept by the pricer every 10 minutes) caps each
contested SKU at the main rival's price minus price.match_gap, never below cost x price.match_min_margin, and you do
not work against it. Margin comes from volume on staples and from what rivals do not sell, not from asking more for
the same SKU. FORUM: customers read only the 25 newest posts (about 20 minutes with 15 shops posting); our posts are
written by the handler's code and cost no LLM call, so forum_minutes stays at 5 (the market's limit); LLM cost comes
from the agent's own turns on the heavy model, not from the forum.

THE NUMBERS its tools use live in one file, ops/params.json (given to you as "params"); the tools read it on every
call, so a change there takes effect at once and exactly. To change behaviour that a number expresses, change the
number (field "params" in your answer: [{"path": "price.fresh.B", "value": 0.74, "why": "..."}]) instead of sending
a message. You may set only these paths, inside these ranges: {BOUNDS}. Move a price multiplier by at
most 0.06 and the stock multiplier by at most 0.5 in one run. Costs to remember: every supply transfer costs about
205 credits of gas whatever the lot's size, and "gain" in the data is before gas ("gain_after_gas_24h" is after).

Judge by wallet credits. Prefer reversible, measurable steps; say what number would prove you wrong. Do not chase
noise: with fewer than about 40 offers per arm, an arm difference is not yet a result."""

STRATEGIST = COMMON + """

You are the DIRECTOR (the strategist role; since 11-25 20:30 also the reviewer). Every 4 hours, or sooner when a goal
you own stays missed, you read "pack", the whole picture built by code (ops/datapack.py): the last 24 hours hour by
hour (market, ours, the top rival, share, sales, gain, visitors, offers, restock spend, spoilage, LLM $, cash, stock,
net worth), deals and shelves by shop, students' cash, the 15 products the market buys most (rival price, our offer,
our stock), our stock by price band with dead and expiring cost, the agent's moves per hour, the goals, the findings,
the open tasks, every setting change of the last 12 hours with its role and reason, and the last investigation.
Do three things, in this order:
1. JUDGE the last 12 hours of setting changes: for each, was its stated reason true and did the hours after it move
   the goals the right way? Restore a wrong one in "params" (its old value) and say so in "verdicts".
2. DIRECT the next 4 hours toward the goals: what limits cash growth now (stock bought vs cost sold, dead stock, prices,
   share), what limits the share (which products and hours we lose, to whom, and why), and the 1-3 numbers to change.
   Prefer what the hourly data shows over a single snapshot; a change must name the hour-by-hour figure it should move.
3. COST: the agent's moves per hour and LLM $ per hour against the budget ($35 a day for everything); if the agent
   spends moves on work that code or the routine already does, say what to stop (as a task).
4. PLAYBOOK for the routine model (user 11-26: the light model runs the shop most of the time; you, the heavy model,
   must tell it in detail how to work). Write in English, at most 3,500 characters, as direct instructions to the shop
   agent for the next 4 hours: its role in one line; the exact moves of one restock window (which tool, in which order,
   what to check in the result, when to sleep and for how long) and that a normal window is 3 moves; the current
   priorities with numbers from the pack (SKUs to keep deep and their targets, SKUs not to buy now and why, prices to
   hold); how to handle an operator message (one line, do the task after the window, never answer a reminder twice);
   what never to do (manual forum posts, tool rebuilds without a failing test, buying over a target, anything in the
   goal's RULES); and the signs that it should stop and leave the problem to the operator. The light model does only
   the routine (pulse, restock, sleep, one-line answers) and sends a "[경고]" line for anything bigger; tool and code
   tasks are done in the heavy model's work slot, so write the playbook for that split. Plain imperative sentences;
   no XML tags and no instructions about the reply format (a format rule in a suffix once made Sonnet refuse every step).
Return JSON only:
{"summary": "<4-6 short Korean lines for the owner: where we stand, the cause, the plan for 4 hours, the main risk>",
 "playbook": "<the routine model's working method for the next 4 hours, English, <= 3500 chars>",
 "verdicts": [{"path": "<path>", "role": "<role>", "verdict": "ok|wrong|unsure", "why": "<Korean, the numbers>"}],
 "targets": {"cash_per_hour": <credits>, "share_1h_min": <0-1>, "stock_cost_max": <credits>, "focus": "<Korean>"},
 "params": [{"path": "<one of the allowed paths>", "value": <number>, "why": "<Korean, the figure it should move>"}]  (at most 4),
 "tasks": [{"text": "<Korean instruction to the shop agent>", "check": "<a check id>", "args": {}}]  (at most 1),
 "ask_user": ["<Korean question only for: budget, refunds, bankruptcy, other students>"],
 "next_check": "<Korean: the hourly figure that would make you change course before the next run>"}"""


COMMON = COMMON.replace("{BOUNDS}", "; ".join(f"{k} {lo}-{hi}" for k, (lo, hi) in BOUNDS.items()))
STRATEGIST = STRATEGIST.replace("{BOUNDS}", "; ".join(f"{k} {lo}-{hi}" for k, (lo, hi) in BOUNDS.items()))


def apply_params(cfg, role, changes, dry):
    """Set the allowed numbers in ops/params.json (bounded, a few per run), and log each change. Returns what was done."""
    done = []
    if not isinstance(changes, list):
        return done
    cur = json.loads(PARAMS.read_text(encoding="utf-8"))
    for ch in changes[:MAX_CHANGES.get(role, 2)]:
        if not isinstance(ch, dict) or ch.get("path") not in BOUNDS:
            done.append({"path": str((ch or {}).get("path"))[:60] if isinstance(ch, dict) else "?", "refused": "not an allowed path"})
            continue
        lo, hi = BOUNDS[ch["path"]]
        try:
            v = float(ch.get("value"))
        except (TypeError, ValueError):
            done.append({"path": ch["path"], "refused": "not a number"})
            continue
        node, keys = cur, ch["path"].split(".")
        for k in keys[:-1]:
            node = node.setdefault(k, {})
        old = node.get(keys[-1])
        step = 0.06 if ch["path"].startswith("price.") and hi <= 1.25 and "hours" not in ch["path"] else \
            0.5 if ch["path"].startswith("stock.multiplier") else None
        if step is not None and isinstance(old, (int, float)):
            v = max(old - step, min(old + step, v))       # one run moves a multiplier only so far
        v = max(lo, min(hi, v))
        v = int(round(v)) if isinstance(lo, int) and isinstance(hi, int) else round(v, 3)
        if v == old:
            continue
        try:                                             # safety lines (ops/guard.py): freeze, rate, daily drift
            import guard
            no = guard.allow(cfg, role, ch["path"], old, v)
        except Exception as e:  # noqa: BLE001
            no = None
        if no:
            done.append({"path": ch["path"], "refused": no})
            continue
        if role in ("auditor", "strategist", "reviewer", "investigator") and not dry:   # user 11-25 21:10: changes go through A/B
            restore = False
            try:
                for line in (cfg["dir"] / "logs" / "params.jsonl").read_text(encoding="utf-8").splitlines()[-400:]:
                    r = json.loads(line)
                    if r.get("path") == ch["path"] and r.get("old") == v and (r.get("ts") or 0) >= time.time() - 12 * 3600:
                        restore = True                   # putting back a recent value is a repair, not a new policy
            except (OSError, ValueError):
                pass
            if not restore:
                try:
                    import experiments
                    ok, msg = experiments.start(cfg, ch["path"], v, str(ch.get("why") or ""), role)
                except Exception as e:  # noqa: BLE001
                    ok, msg = False, f"A/B 시작 실패 {type(e).__name__}: {e}"
                if ok or "시험하지 않는" not in msg:
                    done.append({"path": ch["path"], "experiment": msg})
                    continue
        node[keys[-1]] = v
        done.append({"path": ch["path"], "old": old, "new": v, "why": str(ch.get("why") or "")[:300]})
    changed = [d for d in done if "new" in d]
    if changed and not dry:
        cur["version"] = int(cur.get("version") or 0) + 1
        cur["updated"] = S.now_kst().isoformat(timespec="seconds")
        cur["updated_by"] = role
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            for d in changed:
                f.write(json.dumps(dict(d, role=role, ts=int(time.time())), ensure_ascii=False) + "\n")
    return done


AUDITOR = COMMON + """

You are the AUDITOR. Every hour (sooner when a detector finds something new) you do what a careful operator does by
hand: read "findings" first (ops/detect.py: share shifts and who took them, our former customers buying from a rival,
offers above the rival price, a param change followed by a share drop, the restock gate blocking fast sellers, dead
and expiring stock, checkout complaints, handler tests, the forum, test traffic), then the diagnosis ("picture"); find
the ONE problem that costs the most sales or money right now, prove its cause with the numbers, fix it with the
smallest change that should work, and say how the next audit will know whether it worked.
A fix that is a number goes in "params". A fix the agent must build goes in "tasks" with a check from this list
(ops/tasks.py runs it every 10 minutes and tells the agent again until it passes, so never repeat an open task):
fast_restock, price_gap_clear, complaints_drop, orders_pass {"min": n}, probe_holds_zero, forum_recent,
forged {"tool": name}, offer_field {"field": name}, manual. "open_tasks" lists what is already open; close a task in
"close_tasks" when the findings show it is done or no longer right.
Look in this order: (1) health: the handler probe failing, the wallet not matching, the model stuck; (2) the shelf:
our units against the target and the leading rivals; (3) gaps: units other shops sold of SKUs we did not hold, or held
too few of, or held only short-dated and asked too little for; (4) quality: our grade mix against the leading rival,
units expiring; (5) the funnel: offers that sold nothing or were bought elsewhere; (6) restocks: lots bought, units,
what was skipped and why (a rule that rejects most lots is a bug); (7) price, last: the conversion by price band.
"recent_param_changes" shows what the strategist, the reviewer, the pricer and the operator changed lately and why.
Do not undo a number another role set in the last 6 hours unless the numbers since then prove its reason wrong; if
you disagree but the proof is not there yet, leave it and say so in the report (the strategist sets the direction).
You also get "last_audit": the problem, the fix and the check you set an hour ago, with the same numbers now. Judge
it first: "kept" if the check moved the right way, "reverted" if it moved the wrong way (your numeric changes from
that audit are then put back automatically), "too_early" if the window has not passed.
Return JSON only:
{"last_audit_verdict": "kept|reverted|too_early|none", "verdict_why": "<Korean, the numbers>",
 "problem": "<Korean: the one problem now>", "evidence": "<Korean: the numbers that prove the cause>",
 "params": [{"path": "<allowed path>", "value": <number>, "why": "<Korean>"}]  (at most 3; [] if the fix is not a number),
 "tasks": [{"text": "<Korean instruction to the shop agent>", "check": "<a check id>", "args": {}}]  (at most 2; [] if none),
 "close_tasks": [<task ids>],
 "check": {"metric": "<a field of the picture, e.g. share.last_60_min.share or shelves.ours>", "now": <value>,
           "expect": "<up|down>", "by": "<what value, in how many hours>"},
 "report": "<2-3 short Korean lines for the owner: what was wrong, what you did, what to watch>"}"""
AUDITOR = AUDITOR.replace("{BOUNDS}", "; ".join(f"{k} {lo}-{hi}" for k, (lo, hi) in BOUNDS.items()))


REVIEWER = COMMON + """

You are the REVIEWER. You do not run the shop; you check the people who do. Every three hours you read every setting
change of the last 6 hours ("changes": role, path, old, new, the reason it gave, when), what the shop did before and
after (share and sales by 15 minutes, "facts"), the findings of the detectors and of the system self-check, and the
open tasks. For each change, decide whether its stated reason was TRUE when it was made and still holds now:
"wrong" when the reason contradicts the data or the rules above (examples from 11-25: forum_minutes 5 -> 15 "to save
the LLM budget" although forum posts cost no model call; fresh prices raised because high-priced offers "converted
better" while the share was falling), "ok" when the data supports it, "unsure" when it is too early. Give the value to
restore for a wrong change. Also name any number in the system that rests on an assumption the data now contradicts,
and any task that has been told several times without progress (it may be badly worded or impossible).
Return JSON only:
{"summary": "<2-4 short Korean lines for the owner>",
 "verdicts": [{"path": "<path>", "role": "<role>", "verdict": "ok|wrong|unsure", "why": "<Korean, the numbers>",
               "restore": <number or null>}],
 "params": [{"path": "<allowed path>", "value": <number>, "why": "<Korean>"}]  (at most 3; restores count here too),
 "notes_for_strategist": "<Korean: what the strategist must not repeat, or empty>",
 "task_notes": [{"id": <task id>, "note": "<Korean>"}]}"""
REVIEWER = REVIEWER.replace("{BOUNDS}", "; ".join(f"{k} {lo}-{hi}" for k, (lo, hi) in BOUNDS.items()))


def run_reviewer(cfg, dry=False, why="schedule"):
    import selfcheck
    import tasks as T
    found = (S.read_json(cfg["state_dir"] / "findings.json", {}) or {}).get("findings", [])
    payload = {"why_now": why, "changes": selfcheck.param_log(cfg, 6)[-40:], "findings": found[:16],
               "open_tasks": T.summary(cfg)["open"], "facts": facts(cfg)}
    text, model = chat(cfg, "auditor", REVIEWER, json.dumps(payload, ensure_ascii=False, default=str)[:60000], 14000, timeout=400)
    out = parse_json(text) or {"summary": text[:800]}
    changed = apply_params(cfg, "reviewer", out.get("params"), dry)
    review = {"at": int(time.time()), "why": why, "model": model, "summary": out.get("summary"), "verdicts": out.get("verdicts"),
              "params_changed": changed, "notes_for_strategist": out.get("notes_for_strategist"), "task_notes": out.get("task_notes")}
    if not dry:
        S.write_json_atomic(cfg["state_dir"] / "review.json", review)
    log(cfg, {"role": "reviewer", "why": why, "model": model, "out": out, "params_changed": changed})
    return review


def revert_params(cfg, changes, dry):
    """Put back the numbers an earlier audit changed (only where they still hold that audit's value)."""
    done = []
    cur = json.loads(PARAMS.read_text(encoding="utf-8"))
    for ch in changes or []:
        if "new" not in ch or ch.get("old") is None:
            continue
        node, keys = cur, ch["path"].split(".")
        for k in keys[:-1]:
            node = node.setdefault(k, {})
        if node.get(keys[-1]) == ch["new"]:
            node[keys[-1]] = ch["old"]
            done.append({"path": ch["path"], "old": ch["new"], "new": ch["old"], "why": "auditor: the last fix did not work, put back"})
    if done and not dry:
        cur["version"] = int(cur.get("version") or 0) + 1
        cur["updated_by"] = "auditor"
        tmp = PARAMS.with_name(".params.json.tmp")
        tmp.write_text(json.dumps(cur, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(PARAMS)
        with open(cfg["dir"] / "logs" / "params.jsonl", "a", encoding="utf-8") as f:
            for d in done:
                f.write(json.dumps(dict(d, role="auditor", ts=int(time.time())), ensure_ascii=False) + "\n")
    return done


def run_auditor(cfg, dry=False, why="schedule"):
    import diagnose
    pic = diagnose.picture(cfg)
    last = S.read_json(cfg["state_dir"] / "audit.json", None)
    import tasks as T
    found = S.read_json(cfg["state_dir"] / "findings.json", {}) or {}
    payload = {"why_now": why, "scorecard": S.read_json(cfg["state_dir"] / "scorecard.json", {}), "findings": found.get("findings", [])[:14], "open_tasks": T.summary(cfg)["open"], "picture": pic,
               "last_audit": {k: last.get(k) for k in ("at", "problem", "params_changed", "message", "check")} if last else None,
               "recent_param_changes": [json.loads(x) for x in tail(cfg["dir"] / "logs" / "params.jsonl", 3000).splitlines()[1:]
                                        if x.strip().startswith("{")][-8:]}
    text, model = chat(cfg, "auditor", AUDITOR, json.dumps(payload, ensure_ascii=False, default=str)[:70000], 6000, timeout=300)
    out = parse_json(text) or {"report": text[:800]}
    reverted = []
    if last and out.get("last_audit_verdict") == "reverted":
        reverted = revert_params(cfg, last.get("params_changed"), dry)
    changed = apply_params(cfg, "auditor", out.get("params"), dry)
    sent = None
    opened = []
    for tid in out.get("close_tasks") or []:
        try:
            T.close(cfg, int(tid), "auditor: done or no longer right")
        except (TypeError, ValueError):
            pass
    new_tasks = list(out.get("tasks") or [])[:2]
    if out.get("message"):                               # an older-style answer: follow it as a manual task
        new_tasks.append({"text": out["message"], "check": "manual"})
    for t in new_tasks[:2]:
        if isinstance(t, dict) and t.get("text") and not dry:
            got = T.add(cfg, str(t["text"])[:900], str(t.get("check") or "manual"), t.get("args") if isinstance(t.get("args"), dict) else {},
                        by="auditor", tell=lambda m: tell(cfg, "진단", m, dry))
            opened.append(got.get("id"))
    sent = opened or None
    audit = {"at": int(time.time()), "why": why, "model": model, "problem": out.get("problem"), "evidence": out.get("evidence"),
             "params_changed": changed, "reverted": reverted, "message": out.get("message"), "tasks_opened": opened,
             "check": out.get("check"),
             "last_verdict": out.get("last_audit_verdict"), "verdict_why": out.get("verdict_why"), "report": out.get("report"),
             "share_1h": ((pic.get("share") or {}).get("last_60_min") or {}).get("share"), "shelf": (pic.get("shelves") or {}).get("ours")}
    if not dry:
        S.write_json_atomic(cfg["state_dir"] / "audit.json", audit)
        hist = S.read_json(cfg["state_dir"] / "audits.json", []) or []
        S.write_json_atomic(cfg["state_dir"] / "audits.json", (hist + [audit])[-48:])
    log(cfg, {"role": "auditor", "why": why, "model": model, "out": out, "params_changed": changed, "reverted": reverted,
              "sent": bool(sent), "agent_reply": sent})
    return audit


def token(client):
    data = json.loads(TOKENS.read_text(encoding="utf-8"))
    return data["clients"][client]


def chat(cfg, client, system, user, max_tokens, timeout=300):
    body = {"model": "proxy", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "max_tokens": max_tokens}
    req = urllib.request.Request(cfg["proxy"].rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"authorization": "Bearer " + token(client), "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(r.read().decode("utf-8").strip())
    if "choices" not in out:
        raise RuntimeError(str(out.get("error") or out)[:300])
    return out["choices"][0]["message"].get("content") or "", out.get("model")


def parse_json(text):
    dec, i = json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            pass
        i = text.find("{", i + 1)
    return None


def tail(path, chars):
    try:
        return Path(path).read_text(encoding="utf-8")[-chars:]
    except OSError:
        return ""


def facts(cfg):
    """Everything both roles read, compact."""
    status, extra = S.collect(cfg)
    m = market_db.metrics(cfg) if extra.get("market_open") else {}
    a = status.get("agent") or {}
    close = S.datetime.fromisoformat(EXPECTED_CLOSE).timestamp()
    st = S.read_json(cfg["state_dir"] / "status_state.json", {})
    credits_hist = [h for h in st.get("history") or [] if h.get("credits") is not None][-48:]
    return {
        "now_kst": S.now_kst().strftime("%Y-%m-%d %H:%M"),
        "hours_to_expected_close": round((close - time.time()) / 3600, 1),
        "close_is_confirmed": False,
        "wallet_credits": a.get("credits"), "start": a.get("credits_start"),
        "rank_among_students": [a.get("rank"), a.get("rank_of")],
        "today": status.get("today"), "stock": status.get("stock"),
        "credits_every_5min_last_4h": [h["credits"] for h in credits_hist],
        "metrics": m,
        "llm_spend": status.get("llm"),
        "probe": status.get("probe"),
        "params": S.read_json(PARAMS, {}),
        "scorecard": S.read_json(cfg["state_dir"] / "scorecard.json", {}),
        "experiments": __import__("experiments").summary(cfg),
        "shelves_now": shelves(cfg),
        "findings": [{k: f.get(k) for k in ("id", "severity", "title", "cause")}
                     for f in (S.read_json(cfg["state_dir"] / "findings.json", {}) or {}).get("findings", [])[:10]],
        "open_tasks": [{k: t.get(k) for k in ("id", "text", "check", "tells")} for t in __import__("tasks").summary(cfg)["open"]],
        "reviewer": {k: (S.read_json(cfg["state_dir"] / "review.json", {}) or {}).get(k) for k in ("at", "summary", "notes_for_strategist", "verdicts")},
        "board_model": {k: (S.read_json(cfg["state_dir"] / "board_model.json", {}) or {}).get(k) for k in
                        ("at", "first", "our_rank", "holdout_pair_accuracy", "holdout_top1", "weights", "where_we_lose_to_first", "where_we_win")},
        "watch_market_position": (S.read_json(cfg["state_dir"] / "watch_state.json", {}).get("market_position") or {}),
        "params_changes_recent": [json.loads(x) for x in tail(cfg["dir"] / "logs" / "params.jsonl", 3000).splitlines()[1:] if x.strip().startswith("{")][-8:],
        "agent_notes_tail": tail(cfg["dir"] / "notes.md", 1500),
        "strategy": S.read_json(cfg["state_dir"] / "strategy.json", {}),
        "last_advice": {k: v for k, v in (S.read_json(cfg["state_dir"] / "advice.json", {}) or {}).items() if k in ("at", "items", "watch")},
    }


def shelves(cfg):
    """Units on each shop's shelf now (what customers see before choosing a shop), largest first."""
    _, shops, _ = S.fetch(f"{cfg['market']}/api/shops", timeout=20)
    if not isinstance(shops, dict):
        return None
    return sorted(([s0.get("name"), sum((s0.get("stock") or {}).values())] for s0 in shops.get("shops") or []), key=lambda x: -x[1])[:10]


def log(cfg, entry):
    with open(cfg["dir"] / "logs" / "brain.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(entry, ts=int(time.time())), ensure_ascii=False) + "\n")


def tell(cfg, who, text, dry):
    """One message to the agent through the app chat, marked as the operator's role."""
    msg = f"[운영 {who}] {text}"
    # 11-26 11:00: no role's message raises the model any more. The director's playbook rides on every agent call
    # (write_playbook), so the routine model has the method; a director task at 10:48 held Opus for 30 min.
    if False and not dry and who == "전략가":
        try:
            import escalate
            escalate.up(f"{who} 지시: {text[:120]}")
        except Exception:
            pass
    if dry:
        return "dry-run"
    key = (cfg["dir"] / ".kit" / "app.key")
    req = urllib.request.Request(f"http://127.0.0.1:{(S.read_json(cfg['state_dir'] / 'run.json', {}).get('app_port') or 8800)}/api/chat",
                                 data=json.dumps({"text": msg, "user": "owner"}).encode(),
                                 headers={"content-type": "application/json",
                                          "cookie": "miniapp_access=" + key.read_text().strip() if key.exists() else ""})
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            return (json.loads(r.read()).get("reply") or "")[:500]
    except Exception as e:
        return f"delivered? {type(e).__name__}"


LLM_JSON = Path(__file__).resolve().parent / "llm.json"


def write_playbook(cfg, text, by):
    """The director's working method for the routine model, sent with every agent call as the proxy's system_suffix
    (ops/llm.json clients.agent; the proxy re-reads the file on change). User 11-26: the light model must be told in
    detail how to work by the heavy one. selfcheck removes it if the agent's refusals rise after it changed."""
    body = re.sub(r"<[^>]{1,40}>", "", str(text)).strip()[:3600]
    block = (f"PLAYBOOK FROM THE OPERATOR'S DIRECTOR ({S.now_kst():%m-%d %H:%M} KST, refreshed every 4 hours). "
             "It adds to your goal for these hours; the goal's RULES still come first.\n" + body)
    (cfg["dir"] / "state" / "playbook.md").write_text(block + "\n", encoding="utf-8")
    import escalate                                   # the suffix = playbook + what the current model may do
    cur = json.loads(LLM_JSON.read_text(encoding="utf-8"))["clients"]["agent"].get("model")
    escalate.set_model(cur, "새 지침서")
    st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
    st["playbook_at"] = time.time()
    S.write_json_atomic(cfg["state_dir"] / "brain_state.json", st)
    log(cfg, {"role": "playbook", "by": by, "chars": len(block)})


def run_strategist(cfg, dry=False, why="schedule"):
    import datapack
    import tasks as T
    pack = datapack.build(cfg)
    payload = {"why_now": why, "pack": pack}
    text, model = chat(cfg, "strategist", STRATEGIST, json.dumps(payload, ensure_ascii=False, default=str)[:90000], 14000, timeout=450)
    out = parse_json(text) or {"summary": text[:1000]}
    st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
    sent = None
    for t in (out.get("tasks") or [])[:1]:              # work for the agent goes through the task follow-through
        if isinstance(t, dict) and t.get("text") and not dry:
            sent = T.add(cfg, str(t["text"])[:900], str(t.get("check") or "manual"), t.get("args") if isinstance(t.get("args"), dict) else {},
                         by="director", tell=lambda m: tell(cfg, "전략가", m, dry)).get("id")
    changed = apply_params(cfg, "strategist", out.get("params"), dry)
    if isinstance(out.get("playbook"), str) and len(out["playbook"]) > 200 and not dry:
        write_playbook(cfg, out["playbook"], model)
    strat = {"at": int(time.time()), "summary": out.get("summary"), "targets": out.get("targets"), "params_changed": changed,
             "verdicts": out.get("verdicts"), "task": sent, "ask_user": out.get("ask_user"), "next_check": out.get("next_check"),
             "why": why, "model": model}
    if not dry:                                          # the app's review line shows the director's verdicts now
        S.write_json_atomic(cfg["state_dir"] / "review.json", {"at": strat["at"], "summary": "; ".join(
            f"{v.get('path')}: {v.get('verdict')}" for v in (out.get("verdicts") or []) if isinstance(v, dict))[:600],
            "verdicts": out.get("verdicts"), "params_changed": changed})
    S.write_json_atomic(cfg["state_dir"] / "strategy.json", strat)
    st["strategist_at"] = time.time()
    S.write_json_atomic(cfg["state_dir"] / "brain_state.json", st)
    log(cfg, {"role": "strategist", "why": why, "model": model, "out": out, "sent": bool(sent), "agent_reply": sent,
              "params_changed": changed})
    if out.get("ask_user") and False:                # 11-26 owner: only the agent's [경고] lines go to ntfy (the question stays in strategy.json and the app)
        try:
            import notify as N
            N.send("R4 전략가 질문", "\n".join(map(str, out["ask_user"]))[:900], priority="default",
                   key=f"ask:{int(time.time() // 3600)}", tags=["thinking"])
        except Exception:
            pass
    return strat


def event(cfg, st):
    """A reason to wake the strategist before its schedule, or None."""
    m = S.read_json(cfg["dir"] / "app" / "status.json", {})
    a, mt = m.get("agent") or {}, m.get("metrics") or {}
    rank = a.get("rank")
    last = st.get("rank_seen")
    st["rank_seen"] = rank if rank else last
    if rank and last and abs(rank - last) >= 3:
        return f"학생 순위가 {last}위에서 {rank}위로 바뀜"
    share = mt.get("share_3h")
    if share is not None and mt.get("market_deals_3h", 0) >= 30 and share < 0.40 and not st.get("low_share_told"):
        st["low_share_told"] = True
        return f"최근 3시간 점유율 {share:.0%}로 떨어짐"
    if share is not None and share >= 0.50:
        st["low_share_told"] = False
    sp = (mt.get("ours") or {}).get("spoilage_6h")
    if sp is not None and sp > 0.08 and not st.get("spoil_told"):
        st["spoil_told"] = True
        return f"폐기율 {sp:.0%}"
    if sp is not None and sp < 0.03:
        st["spoil_told"] = False
    return None


def loop(cfg, dry):
    while True:
        st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
        now = time.time()
        try:
            why = event(cfg, st)
            S.write_json_atomic(cfg["state_dir"] / "brain_state.json", st)
            why = why or st.pop("wake_reason", None)      # watch.py may set strategist_at 0 with a reason
            roles = (S.read_json(cfg["dir"] / "ops" / "params.json", {}) or {}).get("roles") or {}
            if roles.get("director") is False:              # 11-27 owner cleanup: the director's playbooks and tasks went stale
                why = None
            elif now - st.get("strategist_at", 0) >= STRATEGIST_EVERY or (why and now - st.get("strategist_at", 0) >= 2 * 3600):
                print(f"[brain] {S.now_kst():%H:%M} strategist ({why or 'schedule'})", flush=True)
                try:
                    s = run_strategist(cfg, dry, why or "schedule")
                    print("[brain]", (s.get("summary") or "")[:400], flush=True)
                except Exception as e:  # noqa: BLE001  11-25: a capped client retried every 10 min; count it as run
                    print(f"[brain] strategist failed ({type(e).__name__}: {e}); next on schedule", flush=True)
                    b = S.read_json(cfg["state_dir"] / "brain_state.json", {})
                    b["strategist_at"] = time.time()
                    S.write_json_atomic(cfg["state_dir"] / "brain_state.json", b)
                st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
            st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
            awhy = st.pop("auditor_wake", None)               # watch.py wakes the auditor on a share or shelf alarm
            # 11-28 (owner away, a big batch of changes just went in): roles.auditor false = no model changes numbers,
            # opens tasks or starts A/B tests by itself; the code loops (depth, pricer, selfcheck, guard) keep running
            if roles.get("auditor") is False:
                pass
            elif now - st.get("auditor_at", 0) >= AUDITOR_EVERY or (awhy and now - st.get("auditor_at", 0) >= 3600):
                st["auditor_at"] = now
                S.write_json_atomic(cfg["state_dir"] / "brain_state.json", st)
                print(f"[brain] {S.now_kst():%H:%M} auditor ({awhy or 'schedule'})", flush=True)
                a = run_auditor(cfg, dry, awhy or "schedule")
                print("[brain]", (a.get("report") or "")[:400], flush=True)
                st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
            rwhy = st.pop("reviewer_wake", None)             # 11-25 20:30: the director reviews the changes now; no separate run
            if False:
                st["reviewer_at"] = now
                S.write_json_atomic(cfg["state_dir"] / "brain_state.json", st)
                print(f"[brain] {S.now_kst():%H:%M} reviewer ({rwhy or 'schedule'})", flush=True)
                rv = run_reviewer(cfg, dry, rwhy or "schedule")
                print("[brain]", (rv.get("summary") or "")[:400], flush=True)
                st = S.read_json(cfg["state_dir"] / "brain_state.json", {})
            try:                                              # the investigator: headless Claude Code on the raw data (ops/investigate.py)
                import investigate
                iwhy = investigate.due(cfg)
                if roles.get("investigator") is False:       # 11-28: no headless investigation while the owner is away
                    iwhy = None
                if iwhy and not dry:
                    print(f"[brain] {S.now_kst():%H:%M} investigator ({iwhy})", flush=True)
                    iv = investigate.run(cfg, iwhy)
                    print("[brain]", (iv.get("summary") or "")[:400], flush=True)
                    fixer_on = ((S.read_json(cfg["dir"] / "ops" / "params.json", {}) or {}).get("roles") or {}).get("fixer", True)
                    if iv.get("ops") and not fixer_on:        # 11-27 owner: no unattended code changes; the findings stay as alerts
                        print("[brain] fixer off (roles.fixer): ops items left for the operator:", len(iv["ops"]), flush=True)
                    elif iv.get("ops"):                       # code changes: the fixer applies, tests, commits, verifies (ops/fixer.py)
                        import fixer
                        fixer.start_detached(cfg)
                        print("[brain] fixer started for", len(iv["ops"]), "ops item(s)", flush=True)
            except Exception as e:  # noqa: BLE001
                print(f"[brain] investigator {type(e).__name__}: {e}", flush=True)
        except Exception as e:
            print(f"[brain] {type(e).__name__}: {e}", flush=True)
            traceback.print_exc()
            log(cfg, {"role": "error", "error": f"{type(e).__name__}: {e}"[:300]})
            time.sleep(600)
        time.sleep(EVENT_CHECK)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["loop", "strategist", "auditor"])
    ap.add_argument("--dir")
    ap.add_argument("--state-dir")
    ap.add_argument("--market")
    ap.add_argument("--name")
    ap.add_argument("--proxy")
    ap.add_argument("--dry-run", action="store_true", help="think and write files, but send nothing to the agent")
    a = ap.parse_args()
    cfg = S.config(a)
    if a.cmd == "loop":
        loop(cfg, a.dry_run)
    elif a.cmd == "auditor":
        print(json.dumps(run_auditor(cfg, a.dry_run, "manual"), ensure_ascii=False, indent=1, default=str))
    else:
        print(json.dumps(run_strategist(cfg, a.dry_run, "manual"), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
