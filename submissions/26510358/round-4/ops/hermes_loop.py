#!/usr/bin/env python3
"""Hermes-style loop control for the kit's ReAct loop, applied in ops/llm_shim.py (the kit itself is read-only).

Benchmarked from NousResearch/hermes-agent (v0.23.5, a428f5344f, 2026-11-27), read in ~/.hermes/hermes-agent:
  - agent/tool_guardrails.py  ToolCallGuardrailController: per-signature failure counts, warn -> block -> halt,
    a successful mutation resets the streak ("progress"), rate-limited calls are not replays, guidance is appended
    to the tool result, a blocked call gets a synthetic result instead of running.
  - tools/todo_tool.py  TodoStore: one ordered list, position = priority, exactly one in_progress, only
    pending/in_progress items are injected, injected once per session (frozen) instead of on every step.
  - agent/background_review.py  memory rules: never persist negative claims about tools ("X cannot be done"); they
    harden into refusals the agent cites against itself after the cause is gone.

Why here (12-01 20:xx diagnosis): in 12 h the agent forged card_writer 40 times (two harness asks contradict each
other), never forged pay_guard although the harness asked since 12:11, and repeated pay_guard buys that failed
with restock_verdict at every supply window. Hermes turns repeats like these into a warning, then a block.

Differences from Hermes, because the kit's loop runs in short runs (8 min, 15 steps):
  - counts span runs: logs/react.jsonl and logs/forge.jsonl, not one turn; a forge of tool X resets X's counts
  - volatile args (price_caps, why, seconds) are left out of the signature so a retry with a nudged cap is a replay
  - forge churn (the same tool forged again and again) is its own detector: Hermes' same_tool_failure for forge_tool
"""
import hashlib
import json
import re
import time
from pathlib import Path

# Hermes ToolCallGuardrailConfig defaults
EXACT_WARN, EXACT_BLOCK = 2, 5
SAME_WARN = 3
NO_PROGRESS_WARN, NO_PROGRESS_BLOCK = 2, 5
# forge churn (ours): forges of one tool in FORGE_WINDOW
FORGE_WARN, FORGE_BLOCK, FORGE_WINDOW = 4, 6, 3 * 3600
HISTORY_WINDOW = 6 * 3600
VOLATILE = {"price_caps", "why", "seconds", "thought"}
IDEMPOTENT = {"recall", "status", "review_slice", "read_tool", "settle_trace", "handler_recovery_scan"}
NEVER_GUARD = {"sleep", "reply", "write_note"}

# task priority (lower first), by the tool the problem asks to forge or run (its first tool name): money that cannot
# move > checkouts that fail > prices > card/forum > the rest. An owner's "최우선" mark goes first of all.
TOOL_RANK = {"pay_guard": (1, "money"), "warranty_refund": (1, "money"), "a2a_handler": (2, "checkout"),
             "stock_and_price": (3, "price"), "card_writer": (4, "card"), "wholesale_card": (4, "card"),
             "memory": (5, "memory"), "market_call": (5, "other")}
OWNER_FIRST = re.compile(r"주인 최우선|owner first")
RESOLVED = re.compile(r"마지막 forge 이후 0건")      # the harness says the fix already holds
HEADER = "[TASK LIST - Hermes todo: position is priority, only open items; the harness problems ranked]"
# 12-01 23:50: MEMORY_RULE was only a prompt line. After it went in (21:06) the agent still wrote '고객 자동통지 미구현,
# 보증 비활성 유지' to FAILED at 22:23 and 23:31 - a condition nobody asked for - then cited it against itself for 2.7 h
# (no forge since 21:00, read_tool warranty_refund 15 times). Hermes' background_review enforces the rule where memory
# is written, so here too: a note write with a negative claim and no next step is blocked, and FAILED lines that
# already hold one are put back in front of the agent to rewrite.
NEGATIVE = re.compile(r"미구현|비활성 ?유지|불가능|할 수 없|안 ?됨|미검증|cannot|can't|does not work|not possible|unsafe")
NEXT_STEP = re.compile(r"다음[:=]| next[:=]|→|->|forge할|forge 할|하면 풀림|unblock")
REREAD_WARN, REREAD_BLOCK = 4, 8
MEMORY_RULE = ("Memory rule (Hermes): do not write negative claims about a tool ('cannot be implemented safely', "
               "'does not work') to notes or memory; write the concrete blocker and the next step instead.")


def now():
    return time.time()


# ---------------------------------------------------------------- signatures and results

def signature(action, args):
    a = {k: v for k, v in (args or {}).items() if k not in VOLATILE}
    return action + " " + json.dumps(a, ensure_ascii=False, sort_keys=True, default=str)


def classify(obs):
    """(failed, error_code, throttled) of a kit observation string."""
    s = str(obs or "")
    if re.search(r'"status":\s*429\b|\bHTTP(?: Error)?\s+429\b', s, re.I):
        return True, "429", True
    if s.startswith("error:") or '"test": "failed"' in s:
        return True, s[:60], False
    m = re.search(r'"ok":\s*false[^}]*?"error":\s*"([^"]{1,60})"', s)
    if m:
        return True, m.group(1), False
    return False, "", False


def tool_of(action, args):
    """The tool a step works on: forge_tool/read_tool name their tool in args."""
    return str((args or {}).get("name")) if action in ("forge_tool", "read_tool") else action


# ---------------------------------------------------------------- history (across runs)

def tail_jsonl(path, since, limit_bytes=3_000_000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - limit_bytes))
            raw = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in raw:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r, dict) and type(r.get("ts")) in (int, float) and r["ts"] >= since:
            out.append(r)
    return out


FORUM_GAP_S = 305


def forum_history(root, now):
    """Return the next posting time and accepted posts (host time, post id, parent id)."""
    next_at, posts = 0, []
    for step in tail_jsonl(root / "logs/react.jsonl", now - 3600):
        action, ts = step.get("action"), step["ts"]
        if action not in ("card_writer", "forum_reply") or ts > now:
            continue
        raw = step.get("observation")
        try:
            envelope = json.loads(raw) if isinstance(raw, str) else raw
        except ValueError:
            envelope = {"error": raw}
        if not isinstance(envelope, dict):
            continue
        result = envelope.get("result", envelope)
        if not isinstance(result, dict):
            continue
        error = str(result.get("error") or envelope.get("error") or "")
        if re.search(r"\b429\b", error) or result.get("status") == 429:
            wait = re.search(r'wait"?\s*:\s*(\d+(?:\.\d+)?)', error)
            delay = float(wait[1]) + 5 if wait else FORUM_GAP_S
            next_at = max(next_at, ts + delay)
            continue
        if error or envelope.get("ok") is False or result.get("ok") is False:
            continue
        data = result.get("data")
        post = data.get("post") if isinstance(data, dict) else None
        if action == "card_writer":
            if result.get("forum") != "posted":
                continue
            thread = None
        else:
            if not post:
                continue
            args = step.get("args")
            thread = args.get("thread") if isinstance(args, dict) else None
        posts.append((ts, post, thread))
        next_at = max(next_at, ts + FORUM_GAP_S)
    return next_at, posts


def last_forge(forges):
    """{tool: ts of its last passing forge}."""
    out = {}
    for f in forges:
        if f.get("passed"):
            out[f["tool"]] = max(out.get(f["tool"], 0), f.get("ts", 0))
    return out


def history(root, t=None):
    t = t or now()
    steps = tail_jsonl(root / "logs" / "react.jsonl", t - HISTORY_WINDOW)
    forges = tail_jsonl(root / "logs" / "forge.jsonl", t - 7 * 86400, 600_000)
    return steps, forges


LOT_REFUSALS = {"lot_margin", "below_unit_floor", "quote_unavailable"}


def supply_start(clock, t):
    if "opens_at_ts" in clock:
        if clock["opens_at_ts"] <= t < clock["closes_at_ts"]:
            return clock["opens_at_ts"]
        return None
    starts = clock.get("starts_market") or []
    if not starts or not 0 <= t - clock.get("at", 0) <= 180:
        return None
    return starts[-1] + clock.get("skew_s", 0)


def verified_supply_result(obs):
    """Return a known outcome only. A failed kit call can have sent money (agent_kit.py, Toolbox.run)."""
    try:
        envelope = json.loads(obs) if isinstance(obs, str) else obs
    except ValueError:
        return None
    if not isinstance(envelope, dict) or "payments_sent" in envelope:
        return None
    wrapped = "result" in envelope
    if wrapped and (envelope.get("ok") is not True or envelope.keys() - {"ok", "result", "printed"}):
        return None
    result = envelope.get("result", envelope)
    if not isinstance(result, dict) or "payments_sent" in result:
        return None
    if result.get("ok") is True:
        # The tool returns this compact receipt only after matching all supplied units to the order.
        if (result.keys() != {"ok", "quote", "tx_hash", "credits", "units"}
                or not all(isinstance(result[k], str) and result[k].strip() for k in ("quote", "tx_hash"))
                or type(result["credits"]) is not int or result["credits"] <= 0
                or not isinstance(result["units"], list) or not result["units"]):
            return None
        sku = None
        seen = set()
        for unit in result["units"]:
            if not isinstance(unit, dict) or not isinstance(unit.get("sku"), str) or not unit["sku"].strip():
                return None
            sku = sku or unit["sku"]
            uid = unit.get("unit")
            if unit["sku"] != sku or not isinstance(uid, str) or not uid.strip() or uid in seen:
                return None
            seen.add(uid)
        return result
    # A clean pay_guard refusal has no transfer, quote, state or units. A raw kit error
    # without a result is ambiguous except for recognized older unwrapped refusals.
    if result.get("ok") is not False or result.keys() - {"ok", "error", "margin", "status"}:
        return None
    code = result.get("error")
    if result.get("status") == 429 and code in (None, "quote_unavailable"):
        return result
    if code not in ("below_unit_floor", "lot_margin", "restock_verdict", "quote_unavailable",
                    "no_verified_grade_price", "unverified_or_high_ticket_units", "call_limit",
                    "invalid_quote", "quote_cost_mismatch", "final_48h_cost_limit"):
        return None
    if code == "below_unit_floor" and "status" in result:
        return None
    return result


def verified_buy_result(obs, sku, qty):
    result = verified_supply_result(obs)
    if result and result["ok"] and (type(qty) is not int or len(result["units"]) != qty
                                    or result["units"][0]["sku"] != sku):
        return None
    return result


def window_buy_results(steps, start):
    """One attempt per SKU, including a 429. Only a single clean lot refusal can merit reconsideration."""
    tried, throttles, single = set(), {}, set()
    unresolved = False
    for step in steps:
        args = step.get("args") or {}
        if step.get("ts", 0) < start or step.get("action") != "pay_guard" or not isinstance(args, dict):
            continue
        obs = step.get("observation")
        if args.get("mode") == "confirm":
            # A prior transfer is looked up by quote alone. The tool checks its saved SKU and quantity.
            # A confirmation never counts as a new quote or a second purchase attempt.
            result = verified_supply_result(obs)
            if not result or not result["ok"] or result["quote"] != args.get("quote"):
                unresolved = True
            continue
        if args.get("mode") != "buy":
            continue
        sku = args.get("sku") or args.get("item")
        if not isinstance(sku, str) or not sku:
            unresolved = True
            continue
        first = sku not in tried
        tried.add(sku)
        single.discard(sku)
        throttled = classify(json.dumps(obs) if isinstance(obs, dict) else obs)[2]
        if throttled:
            throttles[sku] = throttles.get(sku, 0) + 1
        qty = args.get("qty")
        result = verified_buy_result(obs, sku, qty)
        if result is None:
            unresolved = True
            continue
        if (first and not throttled and type(qty) is int and qty in (2, 3)
                and result.get("ok") is False and result.get("error") == "below_unit_floor"):
            single.add(sku)
    return tried, throttles, set() if unresolved else single, unresolved


def tried_in_window(steps, start):
    return window_buy_results(steps, start)[:2]


def single_retry(steps, start):
    """History alone never proves that a single unit is profitable. Check the current restock row too."""
    return window_buy_results(steps, start)[2]


def buy_history_preferences(steps, at, period_s=1200):
    """SKU -> (active margin deferral in openings, received stock in the past six hours)."""
    period_s = period_s if isinstance(period_s, (int, float)) and period_s > 0 else 1200
    last_loss, streak, received = {}, {}, set()
    for step in sorted(steps, key=lambda row: row.get("ts", 0)):
        ts, args = step.get("ts", 0), step.get("args") or {}
        sku = args.get("sku")
        if not at - HISTORY_WINDOW <= ts < at or not sku or step.get("action") != "pay_guard" or args.get("mode") != "buy":
            continue
        result = verified_buy_result(step.get("observation"), sku, args.get("qty"))
        if result is None:
            continue
        if result.get("ok") is True:
            received.add(sku)
            streak.pop(sku, None)
            last_loss.pop(sku, None)
        elif result.get("error") in ("below_unit_floor", "lot_margin") and result.get("ok") is False:
            # Calls seconds apart buy from the same lot. Separate openings are roughly one period apart.
            if sku not in last_loss or ts - last_loss[sku] >= period_s / 2:
                streak[sku] = min(3, streak.get(sku, 0) + 1)
            last_loss[sku] = ts
    return {sku: (streak[sku] if sku in last_loss and at - last_loss[sku] <= streak[sku] * period_s + 180 else 0,
                  sku in received) for sku in received | last_loss.keys()}


def counts(steps, forges, t=None, supply_since=None):
    """Failure counts per signature and per (tool, error) since that tool's last passing forge, and forges per tool
    in FORGE_WINDOW. A forge is the 'progress' that restarts a tool's streak (Hermes PROGRESS_RESET)."""
    t = t or now()
    reset = last_forge(forges)
    exact, same = {}, {}
    for s in steps:
        act = s.get("action")
        if not act or act in NEVER_GUARD or act == "forge_tool":
            continue
        if s.get("ts", 0) <= reset.get(act, 0):
            continue
        failed, code, throttled = classify(s.get("observation"))
        sig = signature(act, s.get("args"))
        if act == "pay_guard" and (s.get("args") or {}).get("mode") == "buy":
            if not failed and '"tx_hash"' in str(s.get("observation")):
                exact.pop(sig, None)
            if code in LOT_REFUSALS and supply_since and s["ts"] < supply_since:
                continue  # a new market lot gets evaluated once on its own costs
        if not failed or throttled:
            continue
        exact[sig] = exact.get(sig, 0) + 1
        same[(act, code)] = same.get((act, code), 0) + 1
    churn = {}
    for f in forges:
        if t - f.get("ts", 0) <= FORGE_WINDOW:
            churn[f["tool"]] = churn.get(f["tool"], 0) + 1
    return exact, same, churn, reset


# ---------------------------------------------------------------- task list (Hermes TodoStore)

def task_id(text):
    scenario = re.match(r"^\[S\d+ (\w+)\] (?:\(forge 잠금[^)]*\) )?(forge 뒤 시나리오 )?([A-I]|P)-(\d+)\b", text)
    key = "|".join(part or "" for part in scenario.groups()) if scenario else re.sub(r"[\d.,:~/%()+-]+", "", text[:48])
    return "t" + hashlib.sha1(key.encode()).hexdigest()[:6]


def rank(text, overrides=()):
    """overrides: ops/task_priority.json rows {match, rank, label}; the owner's order beats everything else."""
    for o in overrides or ():
        if isinstance(o, dict) and o.get("match") and o["match"] in text:
            return int(o.get("rank", 0)), str(o.get("label") or "owner")
    if OWNER_FIRST.search(text[:80]):
        return 0, "owner"
    hits = [(m.start(), name) for name in TOOL_RANK for m in [re.search(rf"(?<![A-Za-z0-9_]){name}(?![A-Za-z0-9_])", text)] if m]
    return TOOL_RANK[min(hits)[1]] if hits else (5, "other")


def update_tasks(problems, state, t=None, overrides=(), retry_at=None, supply_opens_at=None):
    """state: {id: {text, rank, label, first_seen, last_seen, status, done_at}}. Open = still in the harness and not
    marked resolved by it. Order = (rank, first_seen); the first open item is in_progress, the rest pending."""
    t = t or now()
    seen = set()
    for p in problems:
        p = str(p)
        i = task_id(p)
        seen.add(i)
        r, label = rank(p, overrides)
        it = state.setdefault(i, {"first_seen": t, "status": "pending"})
        it.update(text=p, rank=r, label=label, last_seen=t)
        it.pop("retry_at", None)
        it.pop("wait_for", None)
        headline = p.split(" :: ")[0]
        buy_at_window = "공급창" in headline and "pay_guard" in headline and ("매입" in headline or "mode:buy" in headline)
        if supply_opens_at and supply_opens_at > t and buy_at_window:
            it.update(retry_at=supply_opens_at, wait_for="supply window")
        for tool, until in (retry_at or {}).items():
            group = re.match(r"^\[S\d+ (\w+)\]", p)
            if (group and group[1] == tool and tool == "a2a_handler" or
                    re.search(re.escape(tool) + r"(?:를|을)? (?:다시 )?forge", headline)):
                if until > t:
                    it.update(retry_at=until, wait_for="forge cooldown")
                break
        if RESOLVED.search(p):
            if it["status"] != "completed":
                it.update(status="completed", done_at=t)
        elif it["status"] == "completed":
            it.update(status="pending", done_at=None)           # it came back
    for i, it in state.items():
        if i not in seen and it["status"] in ("pending", "in_progress"):
            it.update(status="completed", done_at=t)
    for it in state.values():
        if it.get("retry_at", 0) > t and it["status"] == "in_progress":
            it["status"] = "pending"
    open_ = sorted((i for i, it in state.items() if it["status"] in ("pending", "in_progress") and it.get("retry_at", 0) <= t),
                   key=lambda i: (state[i]["rank"], state[i]["first_seen"]))
    for n, i in enumerate(open_):
        state[i]["status"] = "in_progress" if n == 0 else "pending"
    for i in [i for i, it in state.items() if it["status"] == "completed" and t - (it.get("done_at") or t) > 86400]:
        del state[i]                                             # finished a day ago: gone
    return open_


def format_tasks(state, open_, t=None, limit=6, chars=260):
    t = t or now()
    deferred = [it for it in state.values() if it["status"] == "pending" and it.get("retry_at", 0) > t]
    if not open_ and not deferred:
        return None
    lines = [HEADER]
    for i in open_[:limit]:
        it = state[i]
        mark = "[>]" if it["status"] == "in_progress" else "[ ]"
        age = (t - it["first_seen"]) / 3600
        text = re.sub(r"\s+", " ", it["text"])[:chars]
        lines.append(f"- {mark} {i} ({it['label']}, open {age:.1f} h) {text}")
    if len(open_) > limit:
        lines.append(f"- ... {len(open_) - limit} more open items wait below these")
    if deferred:
        it = min(deferred, key=lambda item: item["retry_at"])
        lines.append(f"Waiting ({len(deferred)} pending). Earliest retry ({it.get('wait_for')}) "
                     f"{time.strftime('%m-%d %H:%M', time.localtime(it['retry_at']))}: {it['text'][:90]}.")
    lines.append("This order is the owner's latest order: it overrides '최우선' / '먼저' / 'first' wording inside the items.")
    lines.append("Rule: work the [>] item first. A lower item waits until [>] is done or truly blocked; when blocked, "
                 "write the concrete blocker (tool, error, what would unblock it) and take the next item.")
    lines.append(MEMORY_RULE)
    return "\n".join(lines)


# ---------------------------------------------------------------- in-run steps (the request the kit sent)

def run_steps(messages):
    """[(action, args, observation)] of this run from the kit transcript: an assistant move, then 'Observation: ...'."""
    out = []
    msgs = messages or []
    for k, m in enumerate(msgs):
        if m.get("role") != "assistant":
            continue
        mv = first_move(m.get("content") or "")
        if not mv:
            continue
        nxt = msgs[k + 1].get("content", "") if k + 1 < len(msgs) else ""
        obs = nxt[len("Observation: "):] if isinstance(nxt, str) and nxt.startswith("Observation: ") else None
        out.append((str(mv.get("action")), mv.get("args") if isinstance(mv.get("args"), dict) else {}, obs))
    return out


def first_move(text):
    dec, i = json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
            if isinstance(obj, dict) and "action" in obj:
                return obj
        except ValueError:
            pass
        i = text.find("{", i + 1)
    return None


def no_progress(steps):
    """{signature: n} of consecutive identical (call, result) pairs at the end of this run, idempotent tools only."""
    out = {}
    prev, n = None, 0
    for act, args, obs in steps:
        if obs is None or act not in IDEMPOTENT:
            prev, n = None, 0
            continue
        key = (signature(act, args), hashlib.sha1(str(obs).encode()).hexdigest())
        n = n + 1 if key == prev else 1
        prev = key
        out[key[0]] = n
    return out


# ---------------------------------------------------------------- decisions

def warnings(exact, same, churn, reset, top_task=""):
    """Run-start guidance lines (Hermes 'Tool loop warning' appended to context)."""
    out = []
    for (tool, code), n in sorted(same.items(), key=lambda x: -x[1]):
        if n >= SAME_WARN and tool not in top_task:
            if tool == "pay_guard":
                out.append(f"[Tool loop warning: same_tool_failure; pay_guard {code}: {n} refusals. Use current verified grade prices and stock targets; "
                           "skip refused lots and continue with eligible stock or a customer task.]")
                continue
            since = time.strftime("%m-%d %H:%M", time.localtime(reset[tool])) if tool in reset else "a while"
            out.append(f"[Tool loop warning: same_tool_failure; {tool} failed with '{code}' {n} times since its last "
                       f"forge ({since}). Retrying with other arguments will not help: the tool's own rule is the "
                       f"blocker. Re-forge {tool} (the [>] task says what to change) or take the next task.]")
    for tool, n in sorted(churn.items(), key=lambda x: -x[1]):
        if n >= FORGE_WARN and tool not in top_task:
            out.append(f"[Tool loop warning: forge_churn; {tool} was forged {n} times in "
                       f"{FORGE_WINDOW // 3600} h. Another forge is not progress unless it changes what the harness "
                       f"still flags; if two harness asks about {tool} contradict each other, write that conflict "
                       f"down once and move to the next task.]")
    return out[:4]


def check_move(move, exact, same, churn, run_np, top_task="", reread=None, run_reads=frozenset()):
    """Hermes before_call for the move the model just chose: None (allow) or a block message."""
    act = str(move.get("action"))
    args = move.get("args") if isinstance(move.get("args"), dict) else {}
    if act in ("memory", "write_note"):
        bad = memory_claim(args)
        if bad:
            return (f"Blocked {act}: the note line '{bad[:90]}' states a negative claim about a tool without the next "
                    "step (Hermes memory rule). Such lines harden into refusals. Write it as: blocker = <tool, error or "
                    "missing check>, 다음: <the forge or call that clears it>. If nobody asked for the condition, drop it.")
        return None
    if act in NEVER_GUARD:
        return None
    if act == "forge_tool":
        tool = str(args.get("name"))
        n = churn.get(tool, 0)
        if n >= FORGE_BLOCK and tool not in top_task:
            return (f"Blocked forge_tool {tool}: it was forged {n} times in {FORGE_WINDOW // 3600} h and the harness "
                    f"still flags it. Stop re-forging it unchanged; work the [>] task instead.")
        return None
    sig = signature(act, args)
    # 12-06 23:20: each run starts with an empty context, so a tool the [>] task says to re-forge must be readable once
    # per run. Blocking it deadlocked warranty_refund (harness: "다시 forge", guard: "read 8 times") for 7 h.
    first_read_for_forge = (act == "read_tool" and str(args.get("name")) in top_task[:60] and sig not in run_reads)
    if reread and reread.get(sig, 0) >= REREAD_BLOCK and not first_read_for_forge:
        return (f"Blocked {act}: you read this {reread[sig]} times across runs since that tool was last forged and "
                "nothing changed. Reading it again is not progress: forge it, or take the next task.")
    n = exact.get(sig, 0)
    if n >= EXACT_BLOCK:
        return (f"Blocked {act}: the same call failed {n} times with identical arguments since the tool's last forge. "
                "Stop retrying it unchanged; change strategy (re-forge the tool or take the next task).")
    m = run_np.get(sig, 0)
    if act in IDEMPOTENT and m >= NO_PROGRESS_BLOCK:
        return (f"Blocked {act}: this read-only call returned the same result {m} times. Use the result already "
                "provided or try a different query.")
    return None


# ---------------------------------------------------------------- memory (Hermes background_review rules)

def memory_claim(args):
    """The first note line in a memory/write_note call that makes a negative claim with no next step, else None."""
    texts = [str(v) for k, v in (args or {}).items() if isinstance(v, str) and k not in ("mode", "section", "prefix")]
    for line in "\n".join(texts).splitlines():
        if NEGATIVE.search(line) and not NEXT_STEP.search(line):
            return line.strip()
    return None


def stale_failed(root):
    """FAILED lines in notes.md that hold a negative claim without a next step."""
    try:
        s = (root / "notes.md").read_text(encoding="utf-8")
    except OSError:
        return []
    sec = re.split(r"(?m)^FAILED\s*$", s)
    if len(sec) < 2:
        return []
    body = re.split(r"(?m)^(RULES|NOW)\s*$", sec[1])[0]
    return [l.strip() for l in body.splitlines() if NEGATIVE.search(l) and not NEXT_STEP.search(l)]


def memory_review(root, limit=3):
    bad = stale_failed(root)
    if not bad:
        return None
    lines = [f"[Memory review (Hermes): {len(bad)} FAILED line(s) state a negative claim with no next step. They are "
             "your own past words, not the owner's or the harness' rules; a condition that no harness problem asks for "
             "is not a blocker. This run, rewrite each with memory {mode:patch, section:FAILED, prefix:<line start>, "
             "line:'<MM-DD> blocker=<tool, error> 다음: <forge or call>'} or remove it if the cause is gone:]"]
    lines += [f"- {l[:160]}" for l in bad[:limit]]
    return "\n".join(lines)


def rereads(steps, forges):
    """{signature: n} of read_tool calls across runs since the read tool's last passing forge."""
    reset = last_forge(forges)
    out = {}
    for s in steps:
        act, args = s.get("action"), s.get("args") or {}
        if act != "read_tool" or s.get("ts", 0) <= reset.get(str(args.get("name")), 0):
            continue                      # recall reads of harness_check.json are fine: that file changes every run
        sig = signature(act, args)
        out[sig] = out.get(sig, 0) + 1
    return out


def reread_warnings(rr):
    out = []
    for sig, n in sorted(rr.items(), key=lambda x: -x[1]):
        if n >= REREAD_WARN:
            out.append(f"[Tool loop warning: reread; {sig[:80]} was read {n} times in {HISTORY_WINDOW // 3600} h with no "
                       f"forge in between. You already have what it says; forge it or move on (blocked at {REREAD_BLOCK}).]")
    return out[:2]


# ---------------------------------------------------------------- shim entry points

SHORT_FORGE_STREAK, SHORT_FORGE_WINDOW, SHORT_FORGE_PAUSE = 3, 1800, 3600


def short_forge_pauses(root, t):
    """12-09 12:37-12:45: 7 short a2a_handler drafts in a row (the forge model answers 413 on the 45 KB file), each
    one a lost step. Those blocks never reach logs/forge.jsonl, so change control never paused the task. After
    SHORT_FORGE_STREAK blocks in SHORT_FORGE_WINDOW, the tool's tasks wait SHORT_FORGE_PAUSE from the last block."""
    rows = [r for r in tail_jsonl(root / "logs/hermes-loop.jsonl", t - SHORT_FORGE_WINDOW)
            if r.get("kind") == "short_forge_blocked" and r.get("name")]
    out = {}
    for name in {r["name"] for r in rows}:
        stamps = sorted(r.get("ts", 0) for r in rows if r["name"] == name)
        if len(stamps) >= SHORT_FORGE_STREAK:
            out[name] = stamps[-1] + SHORT_FORGE_PAUSE
    return out


def ready_tasks(root, problems, items, forges, t):
    import change_control
    try:
        scenarios = json.loads((root / "ops/scenario_check.json").read_text())["results"]
    except (OSError, ValueError, KeyError):
        scenarios = []
    retry = change_control.forge_retry_times(forges, scenarios, t)
    for tool, until in short_forge_pauses(root, t).items():
        retry[tool] = max(retry.get(tool, 0), until)
    clock = load_clock(root)
    next_supply = None
    if not clock.get("open_now") and 0 <= t - clock.get("at", 0) <= 180:
        next_supply = clock.get("next_open_ts")
    return update_tasks(problems, items, t, load_overrides(root), retry, next_supply)


REPAIR_NOTE = "[Checkout repair after status]"
REPAIR_INTERVAL = 15 * 60


def repair_window(clock, t):
    """The latest supply observation must leave time for the kit's 180-second forge call."""
    return (clock.get("open_now") is False and 0 <= t - clock.get("at", 0) <= 180
            and clock.get("next_open_ts", 0) > t + 180)


def checkout_repair_note(root, messages, run, t):
    if not run or run[-1][0] != "status" or not run[-1][2] or not repair_window(load_clock(root), t):
        return None
    waiting = r"(?m)^(?:New messages waiting for you|Messages waiting for you) \(answer with reply\):|^This run is almost over:"
    if any(m.get("role") == "user" and re.search(waiting, str(m.get("content", ""))) for m in messages):
        return None
    try:
        result = json.JSONDecoder().raw_decode(run[-1][2])[0]["result"]
        report = json.loads((root / "ops/scenario_check.json").read_text())
        measured = time.mktime(time.strptime(report["at"], "%Y-%m-%d %H:%M"))
    except (OSError, ValueError, TypeError, KeyError):
        return None
    if (not isinstance(result, dict) or result.get("ok") is not True or (result.get("supply") or {}).get("open") is not False
            or not 0 <= t - measured <= REPAIR_INTERVAL):
        return None
    active = next((r.get("text", "") for r in load_state(root)["items"].values()
                   if r.get("status") == "in_progress" and r.get("retry_at", 0) <= t), "")
    for row in report.get("results", []):
        sid, tool = row["id"], row["tool"]
        marker = f"[S1 {tool}] {sid} "
        if (not active.startswith(marker) or not any(str(p).startswith(marker) for p in result.get("problems", []))
                or row.get("sev") != 1 or row.get("kind") != "conversation"
                or row.get("status") != "fail" or tool != "a2a_handler"
                or (row.get("metrics") or {}).get("payable_selected_units") != 0):
            continue
        forges = [r for r in tail_jsonl(root / "logs/forge.jsonl", t - REPAIR_INTERVAL) if r.get("tool") == tool]
        if any(r.get("passed") and r["ts"] >= measured for r in forges):
            return None  # Wait for a replay of the installed version.
        events = tail_jsonl(root / "logs/hermes-loop.jsonl", t - REPAIR_INTERVAL)
        offers = [r for r in events if r.get("kind") == "checkout_repair_turn" and r.get("scenario") == sid]
        errors = [r for r in events if r.get("name") == tool and r.get("kind") in
                  ("forge_edit_rejected", "buyer_candidate_rejected")]
        failures = [r for r in forges if not r.get("passed")] + errors
        if len(offers) >= 2 or len(failures) >= 2:
            return None  # Release the next decisions to ordinary work; the failed evidence stays visible.
        log(root, {"kind": "checkout_repair_turn", "scenario": sid, "name": tool}, t)
        note = (f"{REPAIR_NOTE} {sid} 실제 구매 가능한 선택 결제서 0장. {row.get('detail', '')[:320]}\n"
                f"공급창이 닫힌 이번 status 다음 행동은 forge_tool(name={tool})입니다. "
                "이 사례부터 고치고 정상 구매를 보존하는 테스트를 기존 forge 절차로 실행하세요.")
        if failures:
            last = max(failures, key=lambda r: r["ts"])
            reason = last.get("why") or last.get("error") or f"{last.get('file')} edit #{last.get('edit')} old 일치 {last.get('count')}곳"
            note += f" 직전 후보 거절 근거: {str(reason)[:240]}. 현재 파일에서 일치하는 문맥을 사용하세요."
        return note
    return None


def status_funnel_view(body, root, t, record=False):
    """Show the most recent status with the desk's paged ledger and checkout counts at each model decision."""
    import change_control
    messages = body.get("messages") or []
    for i in range(len(messages) - 1, 1, -1):
        prev, msg = messages[i-1:i+1]
        if prev.get("role") != "assistant" or msg.get("role") != "user":
            continue
        move = first_move(prev.get("content") or "")
        prefix = "Observation: "
        if not move or move.get("action") != "status" or not str(msg.get("content", "")).startswith(prefix):
            continue
        raw = msg["content"][len(prefix):]
        try:
            envelope, end = json.JSONDecoder().raw_decode(raw)
            result = envelope["result"]
            if not isinstance(result, dict) or not any(k in result for k in change_control.FUNNEL_FIELDS):
                return body
        except (ValueError, TypeError, KeyError):
            return body
        try:
            snapshot = json.loads((root / "ops/funnel.json").read_text())
        except (OSError, ValueError):
            snapshot = {}
        fields = change_control.FUNNEL_FIELDS
        original = result.get("status_reported", {k: result.get(k) for k in fields})
        if change_control.fresh_funnel(snapshot, t):
            if (record and i == len(messages) - 1 and "status_reported" not in result
                    and any(original.get(k) != snapshot[k] for k in fields)):
                log(root, {"kind": "status_funnel_view", "source": "ops/funnel.json", "observed_at": snapshot["observed_at"],
                           "reported": original, "model_view": {k: snapshot[k] for k in fields}}, t)
            result.update({k: snapshot[k] for k in fields}, status_reported=original,
                          funnel_basis={"source": "ops/funnel.json", "observed_at": snapshot["observed_at"],
                                       "as_of_kst": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(snapshot["observed_at"] + 9*3600)),
                                       "window": "최근 60분, today는 한국 시각 자정부터", "verified": True})
        else:
            result.update(original, funnel_basis={"source": "status", "verified": False,
                          "reason": "최근 하네스 집계 미확인. status 조회 범위의 수치입니다."})
        updated = prefix + json.dumps(envelope, ensure_ascii=False) + raw[end:]
        return dict(body, messages=messages[:i] + [dict(msg, content=updated)] + messages[i+1:])
    return body


def prepare(body, root, t=None):
    """At the first step of a run (system + context only): inject the task list and loop warnings into the context,
    once (Hermes: frozen at session start). Later steps: append in-run no-progress warnings to the last observation."""
    t = t or now()
    body = status_funnel_view(body, root, t, record=True)
    msgs = body.get("messages") or []
    if len(msgs) == 2 and isinstance(msgs[1].get("content"), str):
        steps, forges = history(root, t)
        exact, same, churn, reset = counts(steps, forges, t)
        state = load_state(root)
        try:
            report = json.loads((root / "harness_check.json").read_text(encoding="utf-8"))
            problems = report.get("problems") or []
        except (OSError, ValueError):
            report = {}
            problems = None
        if problems is not None:
            open_ = ready_tasks(root, problems, state["items"], forges, t)
            save_state(root, state)
        else:
            open_ = [i for i, it in state["items"].items() if it["status"] in ("pending", "in_progress")]
        top = state["items"][open_[0]]["text"] if open_ else ""
        block = [x for x in [format_tasks(state["items"], open_, t)] + warnings(exact, same, churn, reset, top)
                 + reread_warnings(rereads(steps, forges)) + [memory_review(root)] if x]
        funnel = report.get("funnel") or {}
        if funnel.get("trace_summary") and 0 <= t - funnel.get("observed_at", 0) <= 900:
            trace = funnel["checkout_trace"]
            block.append(f"{funnel['trace_summary']}. 등록 지갑 서명·조건 일치 {trace['verified']}장, "
                         f"검증 실패 {trace['invalid']}장, 조건 불일치 {trace['field_mismatch']}장, "
                         f"미검증 {trace['unchecked']}장. 정산 0건의 원인은 손님 답장·시장 원장으로 확인하세요.")
        review = report.get("rank_review") or {}
        rank_context = (review.get("status") in ("open", "recovered") and
                        0 <= t - review.get("observed_at", 0) <= 900 and bool(review.get("guidance")))
        if rank_context:
            block.insert(0, " ".join(x for x in (review["guidance"], review.get("action")) if x))
        if block:
            body = dict(body)
            body["messages"] = [msgs[0], dict(msgs[1], content=msgs[1]["content"] + "\n\n" + "\n".join(block))] + msgs[2:]
            evidence = {"rank": review["rank"], "rank_observed_at": review["observed_at"]} if rank_context else {}
            log(root, {"kind": "inject", "open": len(open_), "top": open_[0] if open_ else None,
                       "warnings": len(block) - (1 if open_ else 0), **evidence})
        return body
    run = run_steps(msgs)
    repair = checkout_repair_note(root, msgs, run, t)
    if repair:
        return dict(body, messages=msgs[:-1] + [dict(msgs[-1], content=msgs[-1]["content"] + "\n\n" + repair)])
    np_ = no_progress(run)
    hot = [(s, n) for s, n in np_.items() if n >= NO_PROGRESS_WARN]
    if hot and msgs and msgs[-1].get("role") == "user" and isinstance(msgs[-1].get("content"), str):
        s, n = max(hot, key=lambda x: x[1])
        tool = s.split(" ", 1)[0]
        body = dict(body)
        body["messages"] = msgs[:-1] + [dict(msgs[-1], content=msgs[-1]["content"] + (
            f"\n\n[Tool loop warning: idempotent_no_progress; count={n}; {tool} returned the same result {n} times. "
            "Use the result already provided or change the query instead of repeating it unchanged.]"))]
    return body


def guard(body, move, root, t=None):
    """None, or the block message for this move (Hermes toolguard_synthetic_result)."""
    if not isinstance(move, dict) or not move.get("action"):
        return None
    t = t or now()
    steps, forges = history(root, t)
    clock = load_clock(root)
    start = supply_start(clock, t)
    exact, same, churn, _ = counts(steps, forges, t, start)
    run = run_steps(body.get("messages"))
    state = load_state(root)
    top = next((it["text"] for it in state["items"].values() if it.get("status") == "in_progress"), "")
    msg = None
    try:     # 12-02 16:50 change control (ops/change_control.py): forge only for a failed scenario, 2 per tool per 6 h;
             # notes.md writes only when state changes, at most 2 an hour, FUNNEL/WANTED computed by the harness
        import importlib
        import sys as _sys
        _sys.path.insert(0, str(root / "ops"))
        import change_control
        importlib.reload(change_control)
        msg = change_control.gate(move, top, t)
    except Exception as e:
        log(root, {"kind": "change_control_error", "why": f"{type(e).__name__}: {e}"[:200]})
    run_reads = {signature(a, g) for a, g, _ in run if a == "read_tool"}
    msg = msg or check_move(move, exact, same, churn, no_progress(run), top, rereads(steps, forges), run_reads)
    args = move.get("args") or {}
    # Only routine work competes for this decision. Incoming messages, settlement, cancellation
    # and refund operations continue through their existing checks.
    routine = (move["action"] in {"card_writer", "stock_and_price", "market_call", "sleep", "status", "recall", "read_tool"}
               or (move["action"] == "pay_guard" and args.get("mode") == "buy")
               or (move["action"] == "forge_tool" and args.get("name") != "a2a_handler"))
    if not msg and routine and repair_window(clock, t):
        for action, _, observation in reversed(run):
            if action == "status" and observation and "\n\n" + REPAIR_NOTE in observation:
                reminder = observation.split("\n\n" + REPAIR_NOTE, 1)[1].strip()
                if top.startswith("[S1 a2a_handler] " + reminder.split(" ", 1)[0] + " "):
                    msg = reminder
            if action == "status" or not observation or '"guardrail": "hermes_loop"' not in observation:
                break
    if (not msg and start and move["action"] == "pay_guard" and args.get("mode") == "buy"
            and args.get("sku") in tried_in_window(steps, start)[1]):
        msg = f"이번 공급창에서 {args['sku']}에 429가 발생했습니다. 이 품목은 다음 공급창까지 보류하세요."
    if msg and move["action"] in ("read_tool", "forge_tool") and top and str(args.get("name")) not in top[:60]:
        # 12-04: 82 halts in 3 h came from re-asking the same blocked read; name the executable [>] task instead
        msg += " 지금 [>] 할 일: " + re.sub(r"\s+", " ", top)[:160]
    if msg:
        log(root, {"kind": "block", "action": move.get("action"), "name": (move.get("args") or {}).get("name")
                   if isinstance(move.get("args"), dict) else None, "why": msg[:200]})
    return msg


def reprompt(body, answer_text, msg):
    """The request again with the blocked move and a synthetic observation (the call did not run)."""
    b = dict(body)
    b["messages"] = list(body.get("messages") or []) + [
        {"role": "assistant", "content": answer_text},
        {"role": "user", "content": "Observation: " + json.dumps({"error": msg, "guardrail": "hermes_loop", "executed": False},
                                                                  ensure_ascii=False)}]
    return b


def load_clock(root):
    try:
        return json.loads((root / "ops/market_clock.json").read_text())
    except (OSError, ValueError):
        return {}


def load_overrides(root):
    try:
        o = json.loads((root / "ops" / "task_priority.json").read_text(encoding="utf-8"))
        return o if isinstance(o, list) else []
    except (OSError, ValueError):
        return []


def load_state(root):
    try:
        s = json.loads((root / "ops" / "task_list.json").read_text(encoding="utf-8"))
        if isinstance(s.get("items"), dict):
            return s
    except (OSError, ValueError, AttributeError):
        pass
    return {"items": {}}


def save_state(root, state):
    state["at"] = time.strftime("%F %H:%M")
    p = root / "ops" / "task_list.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def log(root, row, t=None):
    try:
        with open(root / "logs" / "hermes-loop.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(row, ts=int(now() if t is None else t)), ensure_ascii=False) + "\n")
    except OSError:
        pass


if __name__ == "__main__":                  # dry run on the live files: what the next run would be told
    R = Path(__file__).resolve().parent.parent
    st, fg = history(R)
    ex, sm, ch, rs = counts(st, fg)
    state = load_state(R)
    probs = json.loads((R / "harness_check.json").read_text(encoding="utf-8")).get("problems") or []
    items = json.loads(json.dumps(state["items"]))        # a copy: the dry run does not save
    op = ready_tasks(R, probs, items, fg, now())
    print(format_tasks(items, op) or "(no open tasks)")
    print("\n".join(warnings(ex, sm, ch, rs, items[op[0]]["text"] if op else "")) or "(no warnings)")
    print("\n".join(reread_warnings(rereads(st, fg))) or "(no reread warnings)")
    print(memory_review(R) or "(memory review: clean)")
