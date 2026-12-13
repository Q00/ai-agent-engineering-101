#!/usr/bin/env python3
"""Local OpenAI-compatible shim between the Round 4 kit and the OpenAI API.

Why: the kit (scripts/round4/agent_kit.py, read-only) sends `max_tokens`, which OpenAI's reasoning models
(gpt-5.4 and later, including gpt-6.1-sol) reject with 400 "use max_completion_tokens instead". The kit lets
agent.json point llm.base anywhere, so this shim sits on 127.0.0.1 and:
  - renames max_tokens to max_completion_tokens, raised to SHIM_MAX_COMPLETION (reasoning tokens count against it;
    the kit's 4000 would often leave no room for the answer),
  - adds reasoning_effort from AGENT_REASONING_EFFORT when set,
  - forwards to OPENAI_BASE_URL with OPENAI_API_KEY,
  - appends token usage (never message content) to logs/llm-shim.jsonl,
  - stops spending at the owner's daily_tokens (owner_limits.json, set in the app) or SHIM_DAILY_TOKENS total tokens per local day (default 15,000,000, a safety net above the ~6-8M a day expected after the 11-26 sleep rules; 0 = no cap): past the cap it
    answers the kit itself with a sleep move (no API call), so the agent rests until the next day instead of
    retrying. Customers are still answered by the a2a_handler tool, which needs no model.
  - FORGE ESCALATION (11-27): when the answer's move is forge_tool (the agent writing a tool's code and test, ~3% of
    steps but the ones that break sales when wrong), the same request goes again to SHIM_FORGE_MODEL (default
    gpt-6.1-terra since 11-30 09:50 (was gpt-6.2-sol), reasoning SHIM_FORGE_EFFORT, default medium) and that answer is returned instead. The kit gives up on
    a socket silent for 60 s, so the shim answers 200 at once and sends a space every 15 s while it waits (11-28); the second call gets what is left of SHIM_FORGE_DEADLINE (165 s, under the kit's own 180 s cap); if it fails or runs
    out, the first answer stands. SHIM_FORGE_MODEL= (empty) turns this off.
  - DECISIONS (11-27): POST /v1/decisions is passed to OpenAI's Decisions API with the key added here, so a forged
    tool can ask typed questions (choice/predicate/score) on 127.0.0.1:18790 without ever holding the key. The model
    defaults to SHIM_DECISIONS_MODEL (gpt-6-luna). Usage is logged like the rest and counts toward the daily cap.

SHIM_BACKEND=claude (run_server.sh LLM=claude) answers with Claude Code's CLI instead: `claude -p --model
$CLAUDE_MODEL --effort $CLAUDE_EFFORT` (default claude-opus-5-5, medium) on the server's claude.ai login, no
tools, no MCP, no settings, no CLAUDE.md. The kit only sends system/user/assistant text and parses one JSON
action from the answer, so the transcript goes in as tagged turns. If the CLI fails or runs past
CLAUDE_TIMEOUT (110 s), the same request goes to OpenAI as above, so the shop keeps moving.

    set -a; . submissions/26510358/.env; set +a
    python submissions/26510358/round-4/ops/llm_shim.py --port 18790

Stdlib only. Listens on 127.0.0.1 only.
"""
import argparse
import difflib
import json
import os
import shutil
import re
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hermes_loop  # noqa: E402  (12-01: Hermes Agent loop control, ops/hermes_loop.py)

ROOT = Path(__file__).resolve().parent.parent
KIT_DIR = ROOT.parent.parent.parent / "scripts" / "round4"     # forge_runner.parse_permission (read-only)
USAGE_LOG = ROOT / "logs" / "llm-shim.jsonl"


# 12-09 13:40 owner: "rule-based인 것들은 전부 없애고 React-loop에서만 돌도록". With REACT_ONLY the shim only carries
# the agent's model calls: no move is rewritten, redirected or replaced (forum slot/ad cadence, buy/limit clamps,
# refund seq fill, thread int, note heads, restock/loop guards and re-asks, forge push/stub guard/rollback, sleep
# bending, supply-window dictation, task-list injection, local rule-based decisions). What stays: transport, the
# token budget, goal_patch (the owner's goal text), and tool-quality help for a forge the agent chose (full source for
# the forge model, edits expanded into whole files). SHIM_REACT_ONLY=0 restores the old harness.
# 12-12: pace transport of an already chosen buy, with no change to the model's response or repeat submission.
REACT_ONLY = os.environ.get("SHIM_REACT_ONLY", "1") == "1"


def compact_large_forge_history(body):
    """12-11: expand_edits returns full logic+test (~89 KB for a2a_handler) to agent_kit, which appends that
    assistant message verbatim to its ReAct history. On the very next turn, sending that 89 KB assistant blob
    back to market desk triggers HTTP 413 Payload Too Large and locks the agent out of retrying test failures.
    Strip large logic/test strings (>1000 chars) from past assistant forge_tool turns while keeping thought,
    action, tool name, permission, and every user observation intact."""
    msgs = body.get("messages")
    if not isinstance(msgs, list):
        return body
    out_msgs = []
    changed = False
    for m in msgs:
        if isinstance(m, dict) and m.get("role") == "assistant" and isinstance(m.get("content"), str) and len(m["content"]) > 4000:
            try:
                mv = json.loads(m["content"])
            except ValueError:
                mv = None
            if isinstance(mv, dict) and mv.get("action") == "forge_tool" and isinstance(mv.get("args"), dict):
                args = dict(mv["args"])
                name = args.get("name") or "tool"
                trimmed = False
                for field in ("logic", "test"):
                    val = args.get(field)
                    if isinstance(val, str) and len(val) > 1000:
                        args[field] = f"<omitted {len(val)} chars of {name}/{field} already submitted to forge_runner>"
                        trimmed = True
                if trimmed:
                    mv = dict(mv, args=args)
                    m = dict(m, content=json.dumps(mv, ensure_ascii=False))
                    changed = True
        out_msgs.append(m)
    return dict(body, messages=out_msgs) if changed else body


def rewrite(body):
    """The request the kit sent, made acceptable to a reasoning model."""
    body = compact_large_forge_history(dict(body))
    asked = body.pop("max_tokens", None)
    floor = int(os.environ.get("SHIM_MAX_COMPLETION", "16000"))
    body["max_completion_tokens"] = max(int(asked or 0), floor)
    effort = os.environ.get("AGENT_REASONING_EFFORT")
    if effort and "reasoning_effort" not in body:
        body["reasoning_effort"] = effort
    return body


def goal_patch(body):
    """GOAL SYNC (11-30 22:40, owner): the kit reads agent.json's goal once at start, so a goal edit waits for a kit
    restart (~3.5 min down, new tunnel URL). ops/goal_patches.json holds {old, new} sentences already changed in
    agent.json; every request gets the new sentence in place of the old. 22:33 the agent refused the harness's
    ask_demand fix because the goal's NO EXPIRY sentence still said 'only up to one day of our own sales'."""
    try:
        pats = json.loads((ROOT / "ops" / "goal_patches.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return body
    pats = pats if isinstance(pats, list) else [pats]
    for m in body.get("messages") or []:
        c = m.get("content")
        if isinstance(c, str):
            for pt in pats:
                if pt.get("old") and pt["old"] in c and pt.get("new", "") not in c:   # 12-01: new may contain old
                    c = c.replace(pt["old"], pt.get("new", ""))
            m["content"] = c
    first = next((m for m in body.get("messages") or [] if m.get("role") == "user"), None)
    if first and isinstance(first.get("content"), str):
        from supply_review import owner_goal
        first["content"] = owner_goal(first["content"], ROOT, time.time())
    return body


def market_clock(fresh=30):
    """ops/market_clock.json, refreshed here when older than `fresh` s (the desk refreshes it every 60 s)."""
    try:
        sys.path.insert(0, str(ROOT / "ops"))
        import market_clock as mc
        c = mc._load()
        now = time.time()
        if "opens_at_ts" not in c or now >= c["closes_at_ts"] or now - c.get("at", 0) > fresh:
            try:
                c = mc.pulse()
            except (OSError, ValueError, KeyError, TypeError):
                if "opens_at_ts" not in c or now >= c["closes_at_ts"]:
                    return mc, {}
        c = dict(c, open_now=c["opens_at_ts"] <= time.time() < c["closes_at_ts"])
        return mc, c
    except Exception:
        return None, {}


def restock_row(rows, sku):
    """The harness restock row pay_guard reads first for this SKU (by sku, else by item == sku)."""
    hits = [r for r in rows if r.get("sku") == sku or r.get("item") == sku]
    return hits[0] if len(hits) == 1 else None


def per_call_cap(root=None):
    """pay_guard refuses a lot over min(owner, agent) max_pay_per_call with call_limit (12-07 17:47: rice B 3 x ~10.6k
    > agent cap 30,000, so the best-margin staple was never bought)."""
    caps = []
    for f in ("owner_limits.json", "agent_limits.json"):
        try:
            v = json.loads(((root or ROOT) / f).read_text(encoding="utf-8")).get("max_pay_per_call")
        except (OSError, ValueError, AttributeError):
            continue
        if type(v) in (int, float) and v > 0:
            caps.append(v)
    return min(caps) if caps else None


def buy_args(row, sku, single=False, cap=None):
    """The exact pay_guard arguments the harness row allows: qty = target - held (max 3), no price_caps (pay_guard
    then uses the row's verified caps). 12-04: 48 of 89 buys in 24 h asked qty 2 for a target of 1 (restock_verdict)
    and 10 more passed partial caps the agent made up (no_verified_grade_price / lot_margin)."""
    qty = max(0, min(3, row["target_held"] - row["held_now"]))
    caps = row.get("price_caps") or {}
    unit = caps.get("B") if type(caps.get("B")) is int and caps["B"] > 1 else max(
        (v for v in caps.values() if type(v) is int and v > 1), default=0)
    if cap and unit and qty > 1:      # B cap bounds a B unit's cost (pay_guard: receive >= cost); B is 71 % of supply
        qty = max(1, min(qty, int(cap // unit)))
    return {"mode": "buy", "sku": sku, "item": sku, "qty": min(qty, 1) if single else qty}


def profitable_single(row):
    margin = (row or {}).get("estimated_single_margin")
    return type(margin) in (int, float) and 0 < margin < float("inf")


def window_order_state(root, clock, start):
    try:
        rows = json.loads((root / "harness_check.json").read_text())["restock"]
    except (KeyError, OSError, ValueError):
        rows = []
    recent = hermes_loop.tail_jsonl(root / "logs/react.jsonl", start - hermes_loop.HISTORY_WINDOW)
    tried, throttles, refused, unresolved = hermes_loop.window_buy_results(recent, start)
    if unresolved:
        rows = []
    prefs = hermes_loop.buy_history_preferences(recent, start, clock.get("period_s", 1200))
    single = {sku for sku in refused if profitable_single(restock_row(rows, sku))}
    return rows, tried - single, throttles, prefs, single


def ranked_orders(rows, tried, throttles, prefs, single=frozenset()):
    picks = []
    seen = set(tried) | set(throttles)
    for row in rows:
        sku = row.get("sku") or (row.get("item") if str(row.get("item", "")).startswith("G") else None)
        target, held = row.get("target_held"), row.get("held_now")
        if not sku or sku in seen or type(target) != int or type(held) != int or target <= held:
            continue
        if "중지" in str(row.get("verdict")) or not (row.get("median_b") or row.get("price_caps")):
            continue
        args = buy_args(row, sku, sku in single, per_call_cap())
        if args["qty"] == 1 and (sku in single or "estimated_single_margin" in row) and not profitable_single(row):
            continue
        demand = row.get("missed_buyers_24h", 0)
        delay, received = prefs.get(sku, (0, False))
        priority = (delay, -demand, not received)
        suggestion = f"{str(row.get('name') or '')[:16]} → pay_guard {json.dumps(args, ensure_ascii=False)}"
        picks.append((priority, sku, suggestion))
        seen.add(sku)
    picks.sort(key=lambda entry: entry[0])  # keep the harness order when priorities match
    return [(sku, suggestion) for _, sku, suggestion in picks]


def window_candidates(root, clock, now):
    """Suggest only shortages with grade-price evidence, excluding lots already tried in this window."""
    start = hermes_loop.supply_start(clock, now)
    deadline = clock.get("closes_at_ts", (start or 0) + WINDOW_LATE)
    if not start or now >= deadline - 5 or now < start:
        return []
    picks = ranked_orders(*window_order_state(root, clock, start))
    return [suggestion for _, suggestion in picks[:3]]


def reply_pending(root, now, window=900):
    """12-07 owner: card_writer's forum ad and forum_reply share the market's forum post limit. A buyer reply that got
    429 in the last 15 min and has not been posted since waits for its slot; the ad goes after it (10:13 ad, 10:27
    reply to 이옥영 thread 127192 → 429 wait 162 s; 37 of 38 replies failed in 12 h)."""
    last = None
    for s in hermes_loop.tail_jsonl(root / "logs/react.jsonl", now - window):
        if s.get("action") != "forum_reply":
            continue
        obs = str(s.get("observation"))
        if '"post"' in obs:
            last = None
        elif "HTTP 429" in obs:
            m = re.search(r'wait\\?"?:\s*([\d.]+)', obs)
            last = (s.get("args") or {}).get("thread"), s.get("ts", now) + (float(m.group(1)) if m else 60)
    if not last:
        return None
    thread, until = last
    wait = max(0, int(until - now))
    return (f"포럼 답글이 먼저입니다: thread {thread} 손님 답글이 429로 대기 중. "
            + (f"{wait}초 뒤 " if wait else "지금 ") + f"같은 forum_reply {{thread:{thread}, text}}를 1번 보내고, "
            "게시된 뒤에 card_writer를 부르세요(광고가 포럼 한도를 먼저 쓰면 답글이 또 429).")


REFUND_FIX = ("warranty_refund를 다시 forge: ① 손님 주소는 kit.pay 전에 체크섬 형식으로(eth_utils.to_checksum_address 또는 "
              "Web3.to_checksum_address; 소문자 주소는 'Transaction had invalid fields: to'로 송금 실패) ② pay_log.json에 쓰는 행은 "
              "pay_guard가 읽는 ts·credits·to·data_hex·state를 모두 넣을 것(refund_pending 행에 ts가 없어 pay_guard가 KeyError 'ts'로 "
              "모든 매입 실패, 12-07 10:44) ③ 송금이 예외로 끝나면 pending 행을 지울 것(남으면 재시도가 already_refunded_or_pending)")


def refund_unsafe(root):
    """12-07 10:37 owner: warranty_refund v20 passed the lower-case buyer address to kit.pay (TypeError, nothing sent) after
    writing a refund_pending row without ts to pay_log.json; pay_guard then failed every buy with KeyError 'ts'. Until
    the tool checksums the address and writes complete rows, a refund call would break buying again."""
    try:
        src = (root / "tools/warranty_refund/logic.py").read_text(encoding="utf-8")
    except OSError:
        return None
    if "checksum" in src.lower():
        return None
    return "환불 호출 보류(송금이 다시 실패하고 매입이 막힘). " + REFUND_FIX + ". forge 잠금 중이면 다른 할 일 먼저."


def card_fresh(root, now, window=300):
    """12-07 13:20 owner: from 12:39 to 13:16 the agent called card_writer 11 times with the same 17 products and the
    same description; nothing on the card changed and the turns went to no inquiries. Once a card has been written,
    another write waits 30 min unless a price run or a buy since then could have changed what the card shows.
    12-07 20:10 owner: 30 min was wrong. card_writer also posts the forum ad (its own 300 s interval) and the ad is where
    inquiries come from: 12-06 04:00-12-07 10:00 5-8 ads/h gave 2-3 inquiries/h; 11:00-17:00 0-4 ads/h gave 0-1. The
    hold is now the ad interval, 300 s."""
    last = None
    for s in hermes_loop.tail_jsonl(root / "logs/react.jsonl", now - window):
        action, obs = s.get("action"), str(s.get("observation"))
        ok = '"result": {"ok": true' in obs
        if action == "card_writer" and ok:
            last = s.get("ts", now)
        elif ok and (action == "stock_and_price"
                     or (action == "pay_guard" and (s.get("args") or {}).get("mode") == "buy")):
            last = None
    if last is None:
        return None
    wait = max(0, int(last + window - now))
    return (f"카드는 {int(now - last)}초 전에 이미 갱신됐고 그 뒤 가격·재고 변화가 없습니다(같은 카드 재작성은 문의를 늘리지 "
            f"않음). {wait}초 뒤 또는 stock_and_price/매입 성공 뒤에 다시 부르세요. 지금은 답 안 한 손님 포럼 글에 "
            "forum_reply를 하거나 다음 공급창 매입을 준비하세요.")


def thread_answered(root, now, thread, window=21600):
    """12-07 20:10 owner: forum replies and the card_writer ad share one forum post limit. 12:00-17:00 the agent posted
    32 replies, often 2-3 corrections to the same thread, with 0-1 inquiries/h, while the ad (5-8/h before, 2-3 inquiries/h)
    got 429. One reply per thread per 6 h; the rest of the post budget goes to the ad."""
    if thread is None:
        return None
    for s in hermes_loop.tail_jsonl(root / "logs/react.jsonl", now - window):
        if (s.get("action") == "forum_reply" and str((s.get("args") or {}).get("thread")) == str(thread)
                and '"post"' in str(s.get("observation"))):
            return (f"thread {thread}에는 이미 답글을 올렸습니다(같은 글에 정정·재안내 금지: 포럼 게시 한도를 광고와 같이 씀). "
                    "손님이 다시 쓰면 그때 답하고, 지금은 card_writer로 진열 광고를 올리거나 다음 공급창 매입을 준비하세요.")
    return None


def restock_guard(body, move, root, now):
    """Give routine scan/sleep turns back to the model with the next eligible order."""
    if not move:
        return None
    action, args = move.get("action"), move.get("args") or {}
    if action == "card_writer":
        held = card_fresh(root, now)      # 12-07 20:10: no longer waits behind a 429 forum reply (ads bring inquiries)
        if held:
            return held
    if action == "forum_reply":
        held = thread_answered(root, now, args.get("thread"))
        if held:
            return held
    if action == "warranty_refund" and args.get("mode") == "refund":
        held = refund_unsafe(root)
        if held:
            return held
    buying = action == "pay_guard" and args.get("mode") == "buy"
    routine = action in ("sleep", "status") or (action == "market_call" and args.get("mode") in ("scan", "top15", "inventory"))
    if not buying and not routine:
        return None
    clock = hermes_loop.load_clock(root)
    if "closes_at_ts" not in clock or not 0 <= now - clock.get("at", 0) <= 180:
        return None
    start, close = clock["opens_at_ts"], clock["closes_at_ts"]
    if not start <= now < close - 5:
        if buying:
            return "도매 주문 시간이 아닙니다. 다음 공식 공급창까지 고객 응대나 진열 작업을 진행하세요."
        return None
    if buying:
        rows, tried, throttles, prefs, single = window_order_state(root, clock, start)
        sku = args.get("sku") or args.get("item")
        if sku in throttles:
            return f"이번 공급창에서 {sku}에 429가 발생했습니다. 이 품목은 다음 공급창까지 보류하세요."
        if sku in single and (type(args.get("qty")) is not int or args["qty"] != 1):
            return "결제 전 묶음 원가 거절 뒤에는 흑자로 검증한 1개만 한 번 재검토하세요."
        if sku in tried:
            alternatives = ranked_orders(rows, tried, throttles, prefs, single)
            return ("이번 창에서 이미 처리한 상품입니다. 다음 부족분을 주문하세요. " + alternatives[0][1] if alternatives
                    else "이번 창에서 이미 처리한 상품입니다. 다음 고객·진열 작업을 진행하세요.")
        row = restock_row(rows, sku)
        if row and type(row.get("target_held")) is int and type(row.get("held_now")) is int and row["target_held"] <= row["held_now"]:
            return "이미 목표 재고를 채웠습니다. 다른 부족 상품을 확인하세요."
        if row and not tried and not throttles and prefs.get(sku, (0, False))[0] >= 2:
            for other, suggestion in ranked_orders(rows, tried, throttles, prefs, single):
                if prefs.get(other) == (0, True):
                    return ("여러 공급창에서 이 상품의 마진이 부족했습니다. 최근 입고에 성공한 다른 부족 상품의 견적을 먼저 "
                            f"확인하세요. {suggestion} 그 뒤 원래 요청 규격도 다시 견적을 받을 수 있습니다.")
        return None
    if any("messages waiting for you (answer with reply):" in str(m.get("content", "")).lower()
           or "This run is almost over:" in str(m.get("content", ""))
           for m in body.get("messages", []) if m.get("role") == "user"):
        return None
    candidates = window_candidates(root, clock, now)
    if candidates:
        return f"도매 마감까지 {int(close - now)}초입니다. 다음 검증된 부족분을 먼저 주문하세요: {candidates[0]}"
    return None


def await_imminent_opening(body, move, root):
    """An already proposed buy can reach the official opening without another inference."""
    if not move or move.get("action") != "pay_guard" or (move.get("args") or {}).get("mode") != "buy":
        return
    if any("messages waiting for you (answer with reply):" in str(m.get("content", "")).lower()
           for m in body.get("messages", []) if m.get("role") == "user"):
        return
    clock = hermes_loop.load_clock(root)
    now = time.time()
    delay = clock.get("opens_at_ts", 0) - now
    if 0 < delay <= 12 and now - 180 <= clock.get("at", 0) <= now and clock.get("closes_at_ts", 0) > now + delay + 5:
        time.sleep(delay + 0.05)


def reply_pending_in_run(messages):
    """The kit keeps both new-message notices and completed replies in its transcript."""
    pending = set()
    for m in messages:
        if m.get("role") != "user":
            continue
        text = str(m.get("content", ""))
        marker = re.search(r"(?im)^(?:new )?messages waiting for you \(answer with reply\):", text)
        if not marker:
            continue
        try:
            events, _ = json.JSONDecoder().raw_decode(text[marker.end():].lstrip())
            if not isinstance(events, list):
                return True
            pending.update(event["id"] for event in events)
        except (ValueError, TypeError, KeyError):
            return True  # a cut-off list might still contain a waiting customer
    if pending:
        for action, args, observation in hermes_loop.run_steps(messages):
            if action == "reply" and observation and observation.splitlines()[0] == "sent":
                pending.discard(str(args.get("to")))
    return bool(pending)


def pace_buy(body, move, root, deadline):
    """Delay only delivery of a buy chosen by the sequential kit loop. Never call a tool or refresh the clock."""
    if (not move or move.get("action") != "pay_guard" or not isinstance(move.get("args"), dict)
            or move["args"].get("mode") != "buy" or reply_pending_in_run(body.get("messages") or [])):
        return
    clock = hermes_loop.load_clock(root)
    if not isinstance(clock, dict):
        return
    at, start, close = (clock.get(k) for k in ("at", "opens_at_ts", "closes_at_ts"))
    now = time.time()
    if (not all(type(t) is int and t > 0 for t in (at, start, close))
            or not 0 <= now - at <= 180 or close - start != 180 or not start - 11 <= now < close):
        return
    # The kit logs int(time.time()) after a buy finishes. One extra second covers truncation
    # and a rounded local opening. Even an uncertain result counts, across all SKUs.
    recent = hermes_loop.tail_jsonl(root / "logs/react.jsonl", now - 11, limit_bytes=256_000)
    last = max((s["ts"] for s in recent if type(s["ts"]) is int and s["ts"] <= now
                and s.get("action") == "pay_guard" and isinstance(s.get("args"), dict)
                and s["args"].get("mode") == "buy"), default=0)
    ready = max(start + 1, last + 11)
    delay = ready - time.time()
    if 0 < delay <= 12 and ready <= close - 5 and time.monotonic() + delay < deadline:
        time.sleep(delay)


def clock_note(body):
    """Keep the kit's two-message run opening and tool observations intact during a supply window."""
    mc, c = market_clock()
    messages = body.get("messages") or []
    if not c.get("open_now") or not messages or messages[0].get("role") != "system":
        return body
    now = time.time()
    picks = window_candidates(ROOT, c, now)
    start = hermes_loop.supply_start(c, now) or now
    note = (f"공급창 열린 지 {int(now - start)}초, 약 {max(0, int(c.get('closes_at_ts', start + WINDOW_LATE) - now))}초 뒤 닫힘. 지금 바로 이 순서로 "
            "인자 그대로(price_caps 넣지 말 것) " + " / ".join(picks) +
            ". 최신 재고와 공식 개장 여부를 확인하세요. 전 품목 견적 간격은 10초 이상이며 429를 받은 품목은 다음 공급창까지 보류하세요."
            if picks else "이번 공급창에 새로 검토할 검증된 부족분이 없습니다. 매입 호출을 반복하지 말고 다음 고객·진열 작업을 진행하세요.")
    first = dict(messages[0], content=messages[0]["content"] + "\n\nMARKET CLOCK: " + note)
    return dict(body, messages=[first, *messages[1:]])


WINDOW_LATE = 170       # 12-04: the window stays open ~180 s; all 22 of our 429s in 24 h came 182-257 s after it opened


NOTE_HEAD = re.compile(r"(?m)^[ \t]*(RULES|NOW|FAILED|LEARNED)[ \t]*\r?\n")


def strip_note_heads(out):
    """12-07 owner (app checks p9/p10/p12): the kit's write_note appends text to notes.md as is. The agent wrote
    'NOW\n…', 'FAILED\n…', 'LEARNED\n…' notes, so the file held NOW x2 and FAILED x3 header lines and the memory
    tool refused every patch ('invalid notes sections') for 1,100 minutes. Header-only lines are dropped; the note
    text itself (e.g. 'FAILED 12-07 … 다음: …' on one line) is kept."""
    mv = move_of(out)
    args = (mv or {}).get("args") or {}
    text = args.get("text")
    if not mv or mv.get("action") != "write_note" or not isinstance(text, str) or not NOTE_HEAD.search(text + "\n"):
        return out
    new = NOTE_HEAD.sub("", text + "\n").strip()
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(dict(mv, args=dict(args, text=new)), ensure_ascii=False)
    return json.dumps(body).encode()


FORUM_BACKOFF_S = 600   # 12-09 owner: 26 of 75 card_writer calls in 6 h hit forum 429; 0 = off (slot + ad cadence below)


STRING_SKILLS = re.compile(r"skills\s*=\s*\[\s*['\"]")   # 12-09 12:10 card_writer: ['실재고 확인 ...', ...]


AD_EVERY_S = 330         # the top 5 post an ad every 5-6 min (12:27-12:56: 6 each); we went 11:10 -> 13:00 without one


def forum_slot(now):
    """(next second a forum post can go out, last ad ts) from logs/react.jsonl: our last accepted post (card_writer
    'posted' or a forum_reply post) + FORUM_GAP_S, or a 429's own wait. card_writer and forum_reply share the slot."""
    nxt, posts = hermes_loop.forum_history(ROOT, now)
    return nxt, max((ts for ts, _, thread in posts if not thread), default=0)


def _as_move(out, move):
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(move, ensure_ascii=False)
    return json.dumps(body).encode()


def forum_backoff(out, now=None):
    """12-09: forum posts share one ~300 s slot per shop. (1) card_writer before the slot opens becomes a short sleep
    naming the time (it used to 429 and cost a step). (2) 12-09 13:10 owner (rank 19 -> 24): the leaders post an ad every
    5-6 min, we had none for 2 h while the agent re-forged; when the agent picks sleep, the slot is open and our last ad is
    AD_EVERY_S old, the sleep becomes card_writer {}. forum_reply (a buyer waiting) is never held back."""
    mv = move_of(out)
    if not FORUM_BACKOFF_S or not mv or mv.get("action") not in ("card_writer", "sleep"):
        return out
    now = now or time.time()
    try:
        card_logic = (ROOT / "tools/card_writer/logic.py").read_text(encoding="utf-8")
    except OSError:
        card_logic = ""
    held = bool(STRING_SKILLS.search(card_logic))
    nxt, last_ad = forum_slot(now)
    if mv["action"] == "sleep":
        if held or not card_logic or now < nxt or now - last_ad < AD_EVERY_S:
            return out
        hermes_loop.log(ROOT, {"kind": "ad_cadence", "last_ad": int(last_ad), "slot": int(nxt)})
        why = (f"forum slot open and our last ad was {int((now - last_ad) // 60)} min ago (leaders post every 5-6 min): "
               "the harness runs card_writer instead of sleeping.")
        return _as_move(out, {"thought": why, "action": "card_writer", "args": {}})
    if held:
        why = ("card_writer run held by the harness (G-13): its logic.py writes skills as plain strings, and an A2A "
               "client cannot parse such a card (protobuf AgentSkill has no field '실'), so buyers would lose our card. "
               "forge card_writer first: each skill a dict {\"id\", \"name\", \"description\", \"tags\": []}.")
        hermes_loop.log(ROOT, {"kind": "card_writer_held", "why": "string skills"})
        return _as_move(out, {"thought": why, "action": "sleep", "args": {"seconds": 20, "why": why}})
    if now >= nxt:
        return out
    at = time.strftime("%H:%M:%S", time.localtime(nxt))
    why = (f"card_writer held by the harness: the forum takes one post per ~5 min and the next slot is {at}. "
           f"Meanwhile do another task (pricing, buys, customers); the harness posts the ad when the slot opens.")
    hermes_loop.log(ROOT, {"kind": "forum_backoff", "next": at})
    return _as_move(out, {"thought": why, "action": "sleep", "args": {"seconds": int(min(60, max(10, nxt - now))), "why": why}})


def int_forum_thread(out):
    """12-07 owner: the market answers 400 'thread must be the id of an existing post' when thread is a string.
    Same post 126502: '126502' refused at 09:03, 126502 posted at 09:05; 37 of 38 replies in 12 h failed (400 or 429)."""
    mv = move_of(out)
    args = (mv or {}).get("args") or {}
    th = args.get("thread")
    if not mv or mv.get("action") != "forum_reply" or not isinstance(th, str) or not th.strip().isdigit():
        return out
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(dict(mv, args=dict(args, thread=int(th.strip()))), ensure_ascii=False)
    return json.dumps(body).encode()


def fill_refund_seqs(out):
    """12-07 owner: warranty_refund reads a settle and a broken entry by ledger seq (one 500-entry page cannot find a
    day-old order). ops/order_seqs.json holds the harness-verified seqs; the agent sent settle_seq null (01:51-02:22)
    and then the refund amount 8150 as settle_seq (08:57), so every call failed with ledger_not_unique. Fill the
    verified seqs for a known order; the tool's own checks (warranty window, refunded once) still decide."""
    mv = move_of(out)
    args = (mv or {}).get("args") or {}
    if not mv or mv.get("action") != "warranty_refund" or not isinstance(args.get("order"), str):
        return out
    try:
        seqs = json.loads((ROOT / "ops" / "order_seqs.json").read_text(encoding="utf-8")).get(args["order"]) or {}
    except (OSError, ValueError, AttributeError):
        return out
    if type(seqs.get("settle")) is not int or type(seqs.get("broken")) is not int:
        return out
    new = dict(args, settle_seq=seqs["settle"], broken_seq=seqs["broken"])
    if new == args:
        return out
    hermes_loop.log(ROOT, {"kind": "refund_seqs", "order": args["order"],
                           "from": [args.get("settle_seq"), args.get("broken_seq")], "to": [seqs["settle"], seqs["broken"]]})
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(dict(mv, args=new), ensure_ascii=False)
    return json.dumps(body).encode()


def limits_floor(rows):
    """Highest per-unit B cap (else any grade) among harness restock rows, at least 10,000 (rice B ~10.6k): the unit
    cost memory limits must cover."""
    best = 0
    for r in rows or []:
        caps = r.get("price_caps") or {}
        vals = [caps["B"]] if type(caps.get("B")) is int and caps["B"] > 1 else [v for v in caps.values() if type(v) is int and v > 1]
        best = max([best] + vals)
    return max(best, 10000)


def clamp_limits(out):
    """12-08 00:46: the agent ran memory {mode:limits, restock_unit_cost:402} (one cheap SKU), which set
    max_pay_per_call = 1,206 and made pay_guard refuse every rice/egg B lot with call_limit. Raise the unit cost to
    the dearest restock row's cap; only widens toward what the harness already asks to buy (owner cap still applies)."""
    mv = move_of(out)
    args = (mv or {}).get("args") or {}
    if not mv or mv.get("action") != "memory" or args.get("mode") != "limits" or args.get("stop_reason"):
        return out
    try:
        rows = json.loads((ROOT / "harness_check.json").read_text(encoding="utf-8"))["restock"]
    except (KeyError, OSError, ValueError):
        rows = []
    floor = limits_floor(rows)
    cost = args.get("restock_unit_cost")
    if type(cost) in (int, float) and cost >= floor:
        return out
    new = dict(args, restock_unit_cost=floor)
    hermes_loop.log(ROOT, {"kind": "limits_clamp", "from": cost, "to": floor})
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(dict(mv, args=new), ensure_ascii=False)
    return json.dumps(body).encode()


def clamp_buy(out):
    """12-04 10:40 owner: a pay_guard buy goes out with the quantity the harness row allows and without agent-made
    price caps. Only narrows the call (qty down, caps removed); the tool's own checks still decide."""
    mv = move_of(out)
    args = (mv or {}).get("args") or {}
    if not mv or mv.get("action") != "pay_guard" or args.get("mode") != "buy" or not isinstance(args.get("sku"), str):
        return out
    try:
        rows = json.loads((ROOT / "harness_check.json").read_text(encoding="utf-8"))["restock"]
    except (KeyError, OSError, ValueError):
        return out
    row = restock_row(rows, args["sku"])
    if not row or type(row.get("target_held")) is not int or type(row.get("held_now")) is not int:
        return out
    allowed = buy_args(row, args["sku"], cap=per_call_cap())["qty"]
    new = dict(args)
    if allowed >= 1 and type(args.get("qty")) is int and args["qty"] > allowed:
        new["qty"] = allowed
    if "price_caps" in new and row.get("price_caps"):
        new.pop("price_caps")
        new.pop("price", None)
    if new == args:
        return out
    hermes_loop.log(ROOT, {"kind": "buy_clamp", "sku": args["sku"], "from": {k: args.get(k) for k in ("qty", "price_caps")},
                           "to": {k: new.get(k) for k in ("qty", "price_caps")}})
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(dict(mv, args=new), ensure_ascii=False)
    return json.dumps(body).encode()


def bend_sleep(out):
    """Align the agent's sleep with the market's supply windows (see ops/market_clock.py bend)."""
    mv = move_of(out)
    if not mv or mv.get("action") != "sleep":
        return out
    try:
        secs = int(float((mv.get("args") or {}).get("seconds") or 0))
    except (TypeError, ValueError):
        return out
    mc, c = market_clock()
    if not mc:
        return out
    try:
        probs = json.loads((ROOT / "harness_check.json").read_text(encoding="utf-8")).get("problems") or []
    except (OSError, ValueError):
        probs = []
    new, why = mc.bend(secs, clock=c, forge_pending=any("다시 forge" in str(p) for p in probs))
    if not why or new == secs:
        return out
    args = dict(mv.get("args") or {}, seconds=new)
    args["why"] = f"{args.get('why', '')} | 시장 시계: {why} ({secs}→{new}s)"[-300:]
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(dict(mv, args=args), ensure_ascii=False)
    return json.dumps(body).encode()


CLAUDE_CWD = Path(tempfile.gettempdir()) / "round4-claude-shim"   # empty: no CLAUDE.md or project settings
LAST_CLAUDE_ERROR = {"why": ""}                                       # logged with the fallback answer


def claude_complete(body):
    """(status, OpenAI-shaped bytes, usage) from one `claude -p` call, or None to fall back to OpenAI."""
    exe = os.environ.get("CLAUDE_BIN") or shutil.which("claude") or str(Path.home() / ".local/bin/claude")
    system = "\n\n".join(m.get("content") or "" for m in body.get("messages", []) if m.get("role") == "system")
    turns = [m for m in body.get("messages", []) if m.get("role") != "system"]
    prompt = "\n\n".join(f'<turn role="{m.get("role")}">\n{m.get("content") or ""}\n</turn>' for m in turns)
    prompt += "\n\nWrite the next assistant turn only (no <turn> tag)."
    CLAUDE_CWD.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", dir=CLAUDE_CWD, delete=False, encoding="utf-8") as f:
        f.write(system or "You are a helpful agent.")
        sysfile = f.name
    cmd = [exe, "-p", "--model", os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"),
           "--effort", os.environ.get("CLAUDE_EFFORT", "medium"), "--output-format", "json",
           "--no-session-persistence", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
           "--disable-slash-commands", "--system-prompt-file", sysfile]
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDECODE", "CLAUDE_CODE_", "ANTHROPIC_"))}
    try:
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, cwd=CLAUDE_CWD, env=env,
                           timeout=float(os.environ.get("CLAUDE_TIMEOUT", "110")))
        d = json.loads(r.stdout)
    except (subprocess.TimeoutExpired, ValueError, OSError) as e:
        LAST_CLAUDE_ERROR["why"] = (f"{type(e).__name__}: {e}"[:120] + " | " + (locals().get("r") and r.stderr or "")[-200:]).strip()
        return None
    finally:
        os.unlink(sysfile)
    if d.get("is_error") or not d.get("result"):
        LAST_CLAUDE_ERROR["why"] = f"is_error {d.get('subtype', '')}: {str(d.get('result', ''))[:200]}"
        return None
    u = d.get("usage") or {}
    usage = {"prompt_tokens": (u.get("input_tokens") or 0) + (u.get("cache_read_input_tokens") or 0)
             + (u.get("cache_creation_input_tokens") or 0), "completion_tokens": u.get("output_tokens") or 0,
             "cache_read": u.get("cache_read_input_tokens") or 0, "cost_usd": d.get("total_cost_usd")}
    out = {"object": "chat.completion", "model": cmd[3], "usage": usage,
           "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": d["result"]}}]}
    return 200, json.dumps(out).encode(), usage


def tokens_today():
    """Total tokens logged today (local date), read once at start; do_POST keeps it current."""
    day, n = time.strftime("%F"), 0
    try:
        for line in open(USAGE_LOG, encoding="utf-8"):
            try:
                r = json.loads(line)
            except ValueError:
                continue
            if time.strftime("%F", time.localtime(r.get("ts", 0))) == day:
                n += (r.get("usage") or {}).get("total_tokens") or 0
    except OSError:
        pass
    return {"day": day, "tokens": n}


SPENT = tokens_today()


def daily_cap():
    """The owner's cap from the app (owner_limits.json, written by ops/owner_desk.py), read on every call so a change
    needs no restart; SHIM_DAILY_TOKENS when the owner has not set one."""
    try:
        return int(json.loads((ROOT / "owner_limits.json").read_text(encoding="utf-8"))["daily_tokens"])
    except (OSError, ValueError, KeyError, TypeError):
        return int(os.environ.get("SHIM_DAILY_TOKENS", "15000000"))


def over_budget():
    cap = daily_cap()
    if SPENT["day"] != time.strftime("%F"):
        SPENT.update(day=time.strftime("%F"), tokens=0)
    return cap > 0 and SPENT["tokens"] >= cap


def budget_sleep():
    """An OpenAI-shaped answer holding the kit's sleep move, used past the daily cap."""
    move = {"thought": "The owner's daily model budget is used up; customers are still served by a2a_handler.",
            "action": "sleep", "args": {"seconds": 3600, "why": "daily model budget reached (SHIM_DAILY_TOKENS)"}}
    out = {"object": "chat.completion", "model": "shim-budget", "usage": None,
           "choices": [{"index": 0, "finish_reason": "stop",
                        "message": {"role": "assistant", "content": json.dumps(move, ensure_ascii=False)}}]}
    return json.dumps(out).encode()


def openai_post(path, body, timeout):
    """(status, bytes) from OPENAI_BASE_URL + path with the key; never raises."""
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    req = urllib.request.Request(base + path, data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                                 headers={"authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
                                          "content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=max(1.0, timeout)) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:  # network trouble or our own deadline
        return 502, json.dumps({"error": {"message": f"{type(e).__name__}: {e}"}}).encode()


MARKET_UPSTREAM = os.environ.get("SHIM_MARKET_UPSTREAM", "https://market.ourolabs.ai").rstrip("/")
DESK = threading.local()        # per request: the kit's Authorization header when it called /llm/v1 (the market's model desk)


def desk_body(body):
    """The desk is OpenAI-compatible and picks its own model: send max_tokens (raised like max_completion_tokens) and
    no reasoning_effort, model 'market'."""
    b = dict(body)
    n = b.pop("max_completion_tokens", None)
    b.pop("reasoning_effort", None)
    b["max_tokens"] = int(n or b.get("max_tokens") or 4000)
    b["model"] = "market"
    return b


_TOKEN = {"shop": None}


def shop_token(fresh=False):
    """SHIM_BACKEND=desk (12-01): the shop's own market token, from the same join the kit makes (same key, name, URL and
    claim code; the market returns the same token, checked 14:59, so the kit's session is untouched)."""
    if _TOKEN["shop"] and not fresh:
        return _TOKEN["shop"]
    sys.path.insert(0, str(KIT_DIR))
    import market_kit as mk
    m = mk.Market(MARKET_UPSTREAM, os.environ.get("MARKET_OWNER"))
    m.join("shop", os.environ.get("NAME", "Hermes Shop"), mk.load_key(ROOT / "shop_wallet.key"),
           os.environ.get("SHOP_PUBLIC_URL", "https://shop.hermes-market.shop"))
    _TOKEN["shop"] = m.token["shop"]
    return _TOKEN["shop"]


def upstream_post(path, body, timeout):
    """openai_post, or the market's model desk with the kit's own token when this request came in on /llm/v1."""
    auth = getattr(DESK, "auth", None)
    if not auth:
        return openai_post(path, body, timeout)
    req = urllib.request.Request(MARKET_UPSTREAM + "/llm/v1" + path, data=json.dumps(desk_body(body), ensure_ascii=False).encode("utf-8"),
                                 headers={"authorization": auth, "content-type": "application/json",
                                          "user-agent": DESK.ua or "hermes-shim"})
    try:
        with urllib.request.urlopen(req, timeout=max(1.0, timeout)) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        if e.code == 401 and os.environ.get("SHIM_BACKEND") == "desk" and not getattr(DESK, "retried", False):
            DESK.retried, DESK.auth = True, "Bearer " + shop_token(fresh=True)     # the market forgot us (reset)
            return upstream_post(path, body, timeout)
        return e.code, e.read()
    except Exception as e:
        return 502, json.dumps({"error": {"message": f"{type(e).__name__}: {e}"}}).encode()


def _bigrams(t):
    t = "".join(str(t).lower().split())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def local_decisions(body):
    """Decisions API answers ({"answers":[{"name","choice","probability"}]}) without a model: for each choice question,
    the choice whose product name (description before the first comma) shares the most character bigrams with the
    buyer's text; its value's SKU written in the text counts as a full match. 'none' unless the best is clear."""
    text = str(body.get("input") or "")
    tb, low = _bigrams(text), text.lower()
    answers = []
    for q in body.get("questions") or []:
        best, p, second = "none", 0.0, 0.0
        for c in (q.get("choices") or []) if q.get("type", "choice") == "choice" else []:
            v = str(c.get("value"))
            if v == "none":
                continue
            nb = _bigrams(str(c.get("description") or "").split(",")[0])
            sc = 1.0 if v.split(":")[0].lower() in low else (len(nb & tb) / len(nb) if nb else 0.0)
            if sc > p:
                best, p, second = v, sc, p
            elif sc > second:
                second = sc
        if p < 0.6 or p - second < 0.15:
            best, p = "none", 1 - p
        answers.append({"name": q.get("name"), "choice": best, "probability": round(min(p, 0.95), 2)})
    return {"answers": answers, "model": "local-fallback"}


def move_of(out):
    """The first JSON move object in a chat completion's answer, or None."""
    try:
        text = json.loads(out)["choices"][0]["message"].get("content") or ""
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    if not isinstance(text, str):
        return None
    dec, i = json.JSONDecoder(), text.find("{")
    while i >= 0:
        try:
            obj, _ = dec.raw_decode(text, i)
            if isinstance(obj, dict) and isinstance(obj.get("action"), str):
                return obj
        except ValueError:
            pass
        i = text.find("{", i + 1)
    return None


def current_tool_files(name):
    """FORGE CONTEXT (11-29 22:40): the kit shows the model at most 6,000 characters of an observation, so read_tool of
    a2a_handler (logic.py 18,640 chars) arrives cut, and the agent refused to re-forge it for an hour ("원본 출력 절단으로
    발급·정산 보존 검증 불가") while 9 of 10 buyers got no checkout. On a forge escalation for an existing tool, the forge
    model gets that tool's full current files, like a coding agent that opens the file it edits."""
    d = ROOT / "tools" / str(name or "")
    if not name or not (d / "logic.py").exists() or "/" in str(name) or ".." in str(name):
        return None
    return {f: (d / f).read_text(encoding="utf-8") for f in ("permission.yml", "logic.py", "test.py") if (d / f).exists()}


def active_handler_repair():
    for item in hermes_loop.load_state(ROOT)["items"].values():
        if item.get("status") == "in_progress":
            title = item.get("text", "")
            if title.startswith("[S1 a2a_handler] B-19 "):
                return "B-19"
            if title.startswith("[S2 a2a_handler] A-31 ") and "A-29·A-30·A-31" in title:
                return "A-31"
    return None


def customer_repair_context(name, files=None):
    """Give the shop its reproducible buyer journeys when it is already repairing the sales tool."""
    try:
        from sales_scenarios import REPAIRS
        rows = json.loads((ROOT / "ops/scenario_check.json").read_text())["results"]
    except (ImportError, OSError, KeyError, ValueError):
        return ""
    repairs = []
    for row in rows:
        sid = row.get("id")
        if (row.get("kind") == "replay" and row.get("status") == "fail" and sid in REPAIRS
                and row.get("tool") == name == REPAIRS[sid][0]):
            cases = ", ".join((row.get("metrics") or {}).get("failed") or {})
            repairs.append(f"{sid} 모의 재생 실패 {cases}. {REPAIRS[sid][2]}")
    if name != "a2a_handler":
        return "\n" + "\n".join(repairs) if repairs else ""
    import followup_scenarios
    import pack_scenarios
    from customer_scenarios import GOODS
    failures = {r["id"] for r in rows if r.get("kind") == "conversation" and r.get("status") == "fail"}
    audit_failures = {r["id"] for r in rows if r.get("kind") == "audit" and r.get("status") == "fail"}
    target = active_handler_repair()
    urgent = target == "B-19" and any(r.get("id") == "B-19" and r.get("sev") == 1 and r.get("status") == "fail"
                                         and (r.get("metrics") or {}).get("payable_selected_units") == 0 for r in rows)
    lines = repairs
    if target == "A-31" and any(r.get("id") == "B-19" and r.get("status") == "pass" for r in rows):
        lines.append("This ordinary S2 repair must pass all three customer follow-ups. Handle every question in the "
                     "newest message and require current consent before reusing a held checkout.")
        for sid, facts in followup_scenarios.FOLLOWUP_FACTS.items():
            row = next((r for r in rows if r.get("id") == sid and r.get("kind") == "conversation"), {})
            sentence, expected, _ = followup_scenarios.CASES[sid][2][1]
            lines.append(f"{sid} ({row.get('src', '')}): {sentence} → checkouts {len(expected)}; {facts}.")
            if row.get("status") == "fail":
                observed = row.get("detail", "").split(". a2a_handler를 다시 forge", 1)[0]
                lines.append("Live replay: " + observed.rsplit("': ", 1)[-1][-120:])
        lines.append("Controls: A-32 fish unavailable then in-stock gondre selected → one gondre; "
                     "F-2/A-26 (12-02 13:15 and 17:35) explicit same-item reissue → same unit and price; "
                     "B-18/B-19 two requested quotes then only eggs selected → one usable egg checkout.")
        recent = hermes_loop.tail_jsonl(ROOT / "logs/hermes-loop.jsonl", time.time() - 24 * 3600)
        rejected = next((r for r in reversed(recent) if r.get("kind") == "buyer_candidate_rejected"
                         and r.get("name") == name and r.get("scenario") == target), None)
        if rejected:
            lines.append("Previous candidate's failing turns: " + rejected["why"])
        return "\n" + "\n".join(lines)
    if urgent:
        lines.append("Fix B-19 first: the first turn asks for both rice and eggs, the last turn "
                     "explicitly chooses eggs. Reissue only the named selection. Keep F-2 and A-26 where the "
                     "buyer explicitly wants the same item. Add a regression assertion for the signed egg. "
                     "Package sizes, fees and unrelated parsing expressions are outside this repair.")
        for sid, facts in followup_scenarios.FOLLOWUP_FACTS.items():
            sentence, expected, _ = followup_scenarios.CASES[sid][2][1]
            lines.append(f"Related current-turn control {sid}: {sentence} → checkouts {len(expected)}; {facts}.")
        if files:
            src = files.get("logic.py", "").splitlines()
            anchor = next((i for i, line in enumerate(src) if "reissue=bool(" in line), None)
            if anchor is not None:
                lines.append("Current selection branch:\n" + "\n".join(src[max(0, anchor - 2):anchor + 8]))
    elif failures.intersection(pack_scenarios.CASES):
        lines.append("Buyer changed their mind about one package. Keep the previous item identity, apply the newest "
                     "size and consent, then decide from available inventory. Scope this to the buyer and conversation.")
        lines.append("The 21:55 candidate treated '두부랑 계란은 찾는 게 아니라서 안 살게요. 시금치 주세요.' "
                     "as a complete cancellation. Keep the accepted spinach request. Use the existing mixed-item "
                     "test as a positive control alongside C-12 (explicitly cancels all).")
    if not urgent and failures.intersection(followup_scenarios.CASES):
        lines.append("On a follow-up, handle each still-open question in the newest message. "
                     "Acknowledge the named unavailable item and a missing package weight honestly. "
                     "A price inquiry before deciding issues zero checkouts, even with an existing hold. "
                     "Preserve explicit same-item reissues (F-2, A-26), and honor a subsequent purchase of the new item.")
    if failures.intersection({"B-18", "B-19"}):
        lines.append("The official household buy({agent}) selects a top-level data.checkout_jwt; it never searches "
                     "checkouts[]. Keep both expressly requested quotes, explain how to pick the first purchase, "
                     "and do not promote an arbitrary quote. When the buyer chooses just the eggs, issue exactly "
                     "one egg checkout and expose that identical signed string in data.checkout_jwt.")
    if "B-19" in failures:
        recent = hermes_loop.tail_jsonl(ROOT / "logs/hermes-loop.jsonl", time.time() - 6 * 3600)
        rejected = next((event for event in reversed(recent) if event.get("kind") == "buyer_candidate_rejected"
                         and event.get("name") == name and event.get("scenario") == "B-19"), None)
        if rejected:
            lines.append("The last candidate failed its buyer replay before installation: " + rejected["why"])
    for group in (pack_scenarios.CASES, followup_scenarios.CASES):
        if failures.intersection(group):
            for sid, (stock, _, steps) in group.items():
                if urgent and sid != "B-19":
                    continue
                items = ", ".join(GOODS[key][1] for key in stock)
                turns = [f"{q} → checkouts {', '.join(expected) or '0'}" for q, expected, _ in steps]
                lines.append(f"{sid} inventory {items}: " + " / ".join(turns))
    if not urgent and "B-8" in failures:
        lines.append("Buyer fee formula is ALWAYS `fee = price // 100 + 210` (for price=9000, fee=300, total=9300; for price=6875, fee=278; for price=14259, fee=352). "
                     "Never hardcode 300. Compute from the issued price after discount and label 상품가 / 구매자 수수료 / 최종 총액.")
    if not urgent and (failures | audit_failures).intersection({"F-12", "F-13", "B-15", "A-16", "G-6"}):
        lines.append(
            "GOODWILL & TRUST RULES (12-11 owner, F-12/F-13/B-15/A-16/G-6): "
            "(1) Greet buyer by short name ('{이름}님'); for returning/regular buyers in buyer_profiles.json say '{이름}님, 다시 찾아주셔서 감사합니다!' and state exact 5% savings ('단골 5% 할인(-{saved}원)'), NEVER print '(하한 적용 시 조정)'. "
            "(2) NEVER prepend '결제할 때 buy에는 가게 이름(Hermes Shop)만 넣으면... 서명은 유효합니다.' unless the buyer explicitly asked about signature/buy errors. "
            "(3) Compute buyer fee as `price // 100 + 210` (never hardcoded 300). "
            "(4) Replace '결제서 180초 보류' with '5분간 따로 빼두겠습니다', remove '포장 중량 미확인' and '인증서에는 등급이 없으며'. "
            "(5) For rice (새청무 쌀), reassure '상품명의 상등급은 품종 표기이며 시장 공식 등급·결제서 모두 해당 등급과 동일합니다'. "
            "(6) On out-of-stock/unstocked items, replace cold '(입고 미확정)' with '현재 품절이라 다음 공급창에 A·B등급 우선 입고 예정이며, 지금 바로 가능한 주력 상품: <top 3 stocked A/B items with grade & price>' (never issue unrequested substitute checkouts). "
            "(7) IMPORTANT for test.py: whenever you remove old boilerplate ('서명은 유효합니다', '포장 중량 미확인', '인증서에는 등급이 없으며') or change multi-grade SKU selection in logic.py, update any existing assertions in test.py that hardcoded the old text/SKU so test.py passes! "
            "(8) Detergent filter: when a buyer asks for '세제' or '세탁세제', NEVER match breath candy containing '입냄세제거' (e.g. 이클립스)."
        )
    return ("\nCurrent customer scenario fixtures (illustrative inventory and utterances):\n" +
            "\n".join(lines)) if lines else ""


def forge_cooldown_block(name, now=None):
    """12-11: prevent runaway forge thrashing even when REACT_ONLY=1 (e.g. a2a_handler v179->v196: 17 forges in 90m).
    Allows up to 3 passing forges per tool in 3h (5 if [S1 <name>] is open) and up to 4 failed test retries in 30m.
    Returns a plain-text cooldown reason string when blocked, or None when allowed."""
    if not name:
        return None
    now = float(now or time.time())
    passed_3h, failed_30m = 0, 0
    try:
        rows = hermes_loop.tail_jsonl(ROOT / "logs/forge.jsonl", now - 3 * 3600, 600_000)
    except Exception:
        rows = []
    for r in rows:
        if r.get("tool") != name:
            continue
        ts = float(r.get("ts") or 0)
        if r.get("passed"):
            if now - ts <= 3 * 3600:
                passed_3h += 1
        elif now - ts <= 1800:
            failed_30m += 1
    sev1 = False
    try:
        probs = json.loads((ROOT / "harness_check.json").read_text(encoding="utf-8")).get("problems") or []
        sev1 = any(f"[S1 {name}]" in str(p) for p in probs)
    except (OSError, ValueError):
        pass
    pass_cap = 5 if sev1 else 3
    if passed_3h >= pass_cap:
        return (f"forge cooldown: {name} already passed {passed_3h} forges in the last 3h (cap {pass_cap}); "
                "pause forging and focus on restock, pricing, and forum ads")
    if failed_30m >= 4:
        return (f"forge cooldown: {name} failed {failed_30m} test runs in 30m; "
                "pause forging briefly and handle restock/forum first")
    return None


def overdue_forge(name):
    """True when harness_check.json asks "<name>를 다시 forge할 것" (any age since 11-30 08:55)."""
    try:
        probs = json.loads((ROOT / "harness_check.json").read_text(encoding="utf-8")).get("problems") or []
    except (OSError, ValueError):
        return False
    return bool(name) and any(f"{name}를 다시 forge" in str(p) for p in probs)   # 11-30: a fresh problem too (08:52 gave up on a truncated read)


EDIT_OVER = 12000   # logic.py chars above which the forge model sends edits, not the whole file (11-30 09:20)


def closest_source(source, old):
    """Locate a diagnostic excerpt only. This never selects a replacement or modifies source."""
    needle = next((line.strip()[:220] for line in old.splitlines() if line.strip()), "")
    if not needle or not source:
        return "(no source anchor)"
    best = None
    for i, line in enumerate(source.splitlines(), 1):
        match = difflib.SequenceMatcher(None, needle, line, autojunk=False).find_longest_match()
        if best is None or match.size > best[0]:
            best = (match.size, i, line, match.b)
    _, i, line, pos = best
    return f"L{i}\n" + line[max(0, pos - 100):pos + len(needle) + 100]


def margin_repair_pending():
    try:
        cases = json.loads((ROOT / "ops/scenario_check.json").read_text())["results"]
        return any(r.get("id") == "E-13" and r.get("status") == "fail" for r in cases)
    except (OSError, KeyError, ValueError):
        return False


def quote_only_change(source):
    """Compare the executed payment logic with its two optional diagnostic dictionaries and lot_margin guard normalized."""
    import ast
    tree = ast.parse(source)
    fields = {"expected_net", "goods_cost", "storage", "network_fee", "shortfall"}
    covered = set()

    def _safe_expr(node):
        for n in ast.walk(node):
            if isinstance(n, (ast.Name, ast.Load, ast.Constant, ast.Subscript, ast.BinOp, ast.Add, ast.Sub)):
                continue
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "int" and len(n.args) == 1 and not n.keywords:
                continue
            return False
        return True

    def _is_lot_margin_if(stmt):
        if not isinstance(stmt, ast.If) or stmt.orelse or len(stmt.body) != 1:
            return False
        ret = stmt.body[0]
        return (isinstance(ret, ast.Return) and isinstance(ret.value, ast.Call)
                and isinstance(ret.value.func, ast.Name) and ret.value.func.id == "fail"
                and ret.value.args and isinstance(ret.value.args[0], ast.Constant)
                and ret.value.args[0].value == "lot_margin")

    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "fail"
                and call.args and isinstance(call.args[0], ast.Constant) and call.args[0].value in ("lot_margin", "below_unit_floor")):
            continue
        code = call.args[0].value
        for kw in list(call.keywords):
            if kw.arg != "margin" or not isinstance(kw.value, ast.Dict):
                continue
            keys = kw.value.keys
            if not all(isinstance(k, ast.Constant) and isinstance(k.value, str) for k in keys):
                continue
            values = {k.value: v for k, v in zip(keys, kw.value.values)}
            if len(values) != len(keys) or set(values) not in (fields, fields | {"grades"}):
                continue
            if not all(_safe_expr(values[key]) for key in fields):
                continue
            grade = values.get("grades")
            if grade is not None:
                expected = "[u['grade']]"
                if code == "lot_margin":
                    if not isinstance(grade, ast.ListComp) or len(grade.generators) != 1 or not isinstance(grade.generators[0].target, ast.Name):
                        continue
                    name = grade.generators[0].target.id
                    expected = f"[{name}['grade'] for {name} in us]"
                if ast.dump(grade) != ast.dump(ast.parse(expected, mode="eval").body):
                    continue
                covered.add(code)
            call.keywords.remove(kw)
    # 12-10 owner (E-13 v2): allow restoring/updating the single lot_margin check to `if net < goods + fee:`
    # (excluding sunk storage) while still proving every other payment guard in logic.py is untouched.
    for node in ast.walk(tree):
        for attr in ("body", "orelse"):
            stmts = getattr(node, attr, None)
            if isinstance(stmts, list):
                stmts[:] = [s for s in stmts if not _is_lot_margin_if(s)]
    return ast.dump(tree), covered


def build_forge_messages(body, first, fname, files, push=False):
    """12-11: build the secondary forge call's messages. ALWAYS keep body['messages'][0] (the kit's system
    prompt) verbatim because market desk rejects replaced system prompts with HTTP 403. Keep only the last
    two turns (trimming any oversized run-start user prompt >4,000 chars to its tail so test errors stay
    intact) plus the full raw tool files; combined with UTF-8 ensure_ascii=False in upstream_post, a2a_handler
    stays ~142 KB on the wire (safely below market desk's 413 limit, with zero 403s)."""
    prompt_tail = (
        f"HARNESS: the full current files of tool {fname} (the kit cut your read_tool view at 6,000 chars). "
        + ("Answer with forge_tool for this tool with args {name, edits}: edits = {\"logic.py\": [{\"old\": exact "
           "current text (copy from the raw file below, occurring exactly once), \"new\": replacement}] "
           "(add \"all\": true to an edit to replace every occurrence of its old text), "
           "\"test.py\": [...]}. Do NOT send whole files (they are too long to write within the time limit): "
           "the harness applies edits in order, in memory, then submits the complete files. The file blocks "
           "below are literal source. Encode backslashes, quotes and newlines only once to produce the JSON response. "
           if fname == "pay_guard" or len(files.get("logic.py", "")) > EDIT_OVER else
           "Answer with forge_tool for this tool whose logic and test are COMPLETE files: start from this code, ")
        + "keep every behavior that works (signing, 180 s holds, settle forwarding, ledger checks), and change "
        "only what your draft's thought and the harness_check problems ask for. Add a test case for each fix."
        + (" You asked to read this tool because harness_check has asked for its re-forge for over an hour: "
           "answer forge_tool now, with the fixes the goal lists for it." if push else "") + "\n\n"
        + forge_source_context(fname, files, body) + customer_repair_context(fname, files)
    )
    msgs = list(body.get("messages") or [])
    sys_head = [m for m in msgs[:1] if m.get("role") == "system"]
    rest = msgs[1:] if sys_head else msgs
    tail = rest[-2:] if len(rest) > 2 else rest
    if sum(len(v) for v in files.values()) > 40000:
        trimmed_tail = []
        for m in tail:
            c = m.get("content")
            if isinstance(c, str) and len(c) > 4000:
                m = dict(m, content=c[-3500:])
            trimmed_tail.append(m)
        tail = trimmed_tail
    return sys_head + tail + [{"role": "user", "content": prompt_tail}]


def forge_source_context(name, files, body=None):
    blocks = [f"--- BEGIN CURRENT FILE {f} ---\n{source}\n--- END CURRENT FILE {f} ---" for f, source in files.items()]
    if name == "pay_guard" and margin_repair_pending():
        blocks.append("E-13 v2 (12-10 owner): Use args.edits on logic.py to enforce `if net < goods + fee: return fail('lot_margin', margin=...)` "
                      "(excluding sunk storage from lot_margin, while keeping `below_unit_floor` and all wallet safety checks untouched). "
                      "Both fail returns must include an inline margin dict with expected_net, goods_cost, storage, network_fee, shortfall "
                      "(integers or int(...)) and grades ([u['grade']] for below_unit_floor; [unit['grade'] for unit in us] for lot_margin). "
                      "For lot_margin, shortfall = goods + fee - net (storage is logged in margin['storage'] but NOT added to shortfall). "
                      "Keep the rest of logic.py identical and append assertions to existing test.py. "
                      "Test qty=1 held=0 target=1 B cap=1500 (no median_b), 100bps, fee=100, storage=30: "
                      "goods=1280 => below_unit_floor shortfall 5; goods=1250 => lot_margin shortfall 75 (expected_net=1275); "
                      "goods=1000, storage=5000 => allowed (not lot_margin). Set quote total=goods+storage and pay.wei=total*credit_wei.")
    recent = hermes_loop.tail_jsonl(ROOT / "logs/hermes-loop.jsonl", time.time() - 6 * 3600)
    event = next((row for row in reversed(recent) if row.get("kind") == "forge_edit_rejected"
                  and row.get("name") == name and row.get("file") in files), None)
    if event:
        f, old = event["file"], event["old"]
        blocks.append(f"Previous candidate was discarded before installing any edit. First mismatch at {f} #{event['edit']}, "
                      f"{event['count']} exact matches. Requested old excerpt:\n{old}\n"
                      "Closest excerpt in the CURRENT installed file (location hint only):\n" + closest_source(files[f], old))
        if event.get("draft_excerpt"):
            blocks.append("Closest excerpt in the rejected intermediate draft, AFTER its earlier edits:\n" + event["draft_excerpt"])
    if name == "pay_guard":
        from supply_review import repair_context
        if evidence := repair_context(ROOT, time.time(), files.get("logic.py", ""), body):
            blocks.append(evidence)
    return "\n\n".join(blocks)


def expand_edits(out, name, files):
    """EDIT FORGE (11-30 09:20): re-writing a2a_handler whole is ~14,000 output tokens, 155-161 s at the forge model's
    speed, against the kit's 180 s cap; 09:13 hit the shim's 165 s deadline and the fix was lost. For a large tool the
    forge model answers forge_tool with args.edits {"logic.py": [{"old": exact text, "new": text}], "test.py": [...]};
    the shim applies them to the current files and hands the kit an ordinary forge_tool with COMPLETE logic and test,
    plus the current permission and description when the answer leaves them out. Every edit is the forge model's own;
    an edit whose old text is not found exactly once turns the move into a short sleep that says which one."""
    mv = move_of(out)
    if not files or not mv or mv.get("action") != "forge_tool" or not isinstance((mv.get("args") or {}).get("edits"), dict):
        return out
    args = dict(mv["args"])
    edits = args.pop("edits")
    why = None
    if not (edits.get("logic.py") or edits.get("test.py")):
        why = f"forge edits empty for {name} (secondary forge call failed or produced no edits); skipped no-op forge"
    for f in ("logic.py", "test.py"):
        if why:
            break
        text = files.get(f, "")
        for i, e in enumerate(edits.get(f) or []):
            old, new = str((e or {}).get("old", "")), str((e or {}).get("new", ""))
            n = text.count(old) if old else 0
            if n >= 1 and (e or {}).get("all") is True:      # 12-02: the edit asks for every occurrence
                text = text.replace(old, new)
                continue
            if n != 1:
                # 12-02 11:58: the bare count made the forge model resend the same edit 6 times (stock_and_price 24 h
                # warranty, 11:18-11:57). Name the lines so it can widen the old text, and offer "all".
                lines, k = [], text.find(old) if old else -1
                while k >= 0 and len(lines) < 5:
                    lines.append(text.count("\n", 0, k) + 1)
                    k = text.find(old, k + 1)
                event = {"kind": "forge_edit_rejected", "name": name, "file": f, "edit": i + 1,
                         "count": n, "old": old[:350]}
                if text != files.get(f, ""):
                    event["draft_excerpt"] = closest_source(text, old)
                hermes_loop.log(ROOT, event)
                where = "intermediate draft" if "draft_excerpt" in event else "current file"
                why = (f"forge edit {f}#{i + 1} not applied: its old text {old[:60]!r} occurs {n} times in the {where}"
                       + (f" (lines {', '.join(map(str, lines))})" if lines else "")
                       + ". The whole candidate was discarded. Closest installed source excerpt:\n" + closest_source(files.get(f, ""), old)
                       + "\nCopy the raw source exactly. Use all:true only when every exact occurrence should change.")
                break
            text = text.replace(old, new, 1)
        if why:
            break
        args["logic" if f == "logic.py" else "test"] = text
    if not why:
        try:
            sys.path.insert(0, str(KIT_DIR))
            import forge_runner
            meta = forge_runner.parse_permission(files.get("permission.yml", ""))
            args.setdefault("permission", meta.get("permission") or {})
            args.setdefault("description", meta.get("description") or "")
        except Exception as e:
            why = f"forge edits: could not read the current permission.yml ({type(e).__name__}); forge again"
    body = json.loads(out)
    mv2 = {"thought": mv.get("thought", ""), "action": "forge_tool", "args": args} if not why else \
        {"thought": why, "action": "sleep", "args": {"seconds": 30, "why": why}}
    body["choices"][0]["message"]["content"] = json.dumps(mv2, ensure_ascii=False)
    return json.dumps(body).encode()


def rollback_forge(out, name, mv, now=None):
    """12-08: the harness orders 'roll back to ops/tool_snapshots/<tool>/<ts>' when a forge broke a scenario, but the
    forge model cannot re-emit a 45 KB logic.py, so the agent looped 40 times on 'did not return the full file' and
    bought nothing for 2 h. When a short forge targets a tool with a pending regression, install the snapshot files
    verbatim (logic, test, permission) and log a 'rollback_forge' event. Returns new output bytes or None."""
    try:
        sys.path.insert(0, str(ROOT / "ops"))
        import change_control
        rows = json.loads((ROOT / "ops/scenario_check.json").read_text(encoding="utf-8"))
        rows = rows if isinstance(rows, list) else rows.get("results") or rows.get("rows") or []
        hit = next((r for r in change_control.regressions(rows, now) if r["tool"] == name), None)
        if not hit:
            return None
        snap = ROOT / hit["snapshot"]
        logic, test = (snap / "logic.py").read_text(encoding="utf-8"), (snap / "test.py").read_text(encoding="utf-8")
        sys.path.insert(0, str(KIT_DIR))
        import forge_runner
        meta = forge_runner.parse_permission((snap / "permission.yml").read_text(encoding="utf-8"))
    except Exception:
        return None
    args = dict(mv.get("args") or {}, name=name, logic=logic, test=test,
                permission=meta.get("permission") or {}, description=meta.get("description") or "")
    hermes_loop.log(ROOT, {"kind": "rollback_forge", "name": name, "snapshot": hit["snapshot"], "broke": hit["broke"]})
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(
        {"thought": f"rollback {name} to {hit['snapshot']} (broke {', '.join(hit['broke'])})", "action": "forge_tool",
         "args": args}, ensure_ascii=False)
    return json.dumps(body).encode()


RESTORE = {"a2a_handler": "tools/.deprecated/a2a_handler@141"}   # 12-09 13:52: with REACT_ONLY's stub guard off, an
# 899-char draft replaced the 51,883-char handler (v141, 05:50) and 22 short re-forges followed; buyers got no checkout.


def keep_tool(out, name, files):
    """The one rail REACT_ONLY keeps: a forge may not replace a working tool with a much shorter file (a draft written
    without the full source). (1) While RESTORE names a fuller earlier version of this tool than the installed one, the
    forge installs that version's own files (it still has to pass its own test in the kit). (2) Otherwise a logic.py under
    60 % of the installed one becomes a short sleep that says so. Every other forge goes through untouched."""
    mv = move_of(out)
    if not mv or mv.get("action") != "forge_tool" or not files:
        return out
    cur = len(files.get("logic.py", ""))
    src = ROOT / RESTORE.get(name, "-")
    try:
        old = {f: (src / f).read_text(encoding="utf-8") for f in ("logic.py", "test.py", "permission.yml")}
    except OSError:
        old = None
    if old and cur < 0.6 * len(old["logic.py"]):
        sys.path.insert(0, str(KIT_DIR))
        import forge_runner
        meta = forge_runner.parse_permission(old["permission.yml"])
        args = dict(mv.get("args") or {}, name=name, logic=old["logic.py"], test=old["test.py"],
                    permission=meta.get("permission") or {}, description=meta.get("description") or "")
        args.pop("edits", None)
        hermes_loop.log(ROOT, {"kind": "restore_forge", "name": name, "from": RESTORE[name], "installed_chars": cur})
        return _as_move(out, {"thought": f"restore {name} from {RESTORE[name]} ({len(old['logic.py'])} chars; the installed "
                                         f"one is a {cur}-char draft)", "action": "forge_tool", "args": args})
    logic = str((mv.get("args") or {}).get("logic") or "")
    if cur and len(logic) < 0.6 * cur:
        why = (f"forge of {name} not applied: new logic.py {len(logic)} chars vs installed {cur}; a short draft would "
               f"replace the working tool. Send edits instead: forge_tool {{name: {name}, edits: {{\"logic.py\": "
               f"[{{\"old\": <exact current text>, \"new\": <replacement>}}]}}}}.")
        hermes_loop.log(ROOT, {"kind": "short_forge_blocked", "name": name, "chars": len(logic)})
        return _as_move(out, {"thought": why, "action": "sleep", "args": {"seconds": 10, "why": why}})
    return out


def forge_target(move):
    """The kit strips tool names before lookup. Keep the model's actual arguments intact."""
    args = (move or {}).get("args")
    name = args.get("name") if isinstance(args, dict) else None
    return name.strip() if isinstance(name, str) else None


def supply_preflight(out, body):
    """Only reject unsafe pay_guard proposals while reviewing this one incident. No substitute move."""
    move = move_of(out)
    args = (move or {}).get("args")
    if not move or move.get("action") != "forge_tool" or forge_target(move) != "pay_guard":
        return out
    from supply_review import candidate_problem, repair_evidence, review
    phase = review(ROOT, time.time()).phase
    if phase == "review":
        try:
            if str(KIT_DIR) not in sys.path:
                sys.path.insert(0, str(KIT_DIR))
            import forge_runner
            files = current_tool_files("pay_guard")
            why = "eligibility requires the current owner goal and fresh, reproducible, unlocked S2 failure"
            if files and repair_evidence(ROOT, time.time(), files["logic.py"], body):
                why = candidate_problem(args, files, forge_runner.parse_permission)
                if not why:
                    if (current_tool_files("pay_guard") == files
                            and repair_evidence(ROOT, time.time(), files["logic.py"], body)):
                        return out
                    why = "eligibility changed during draft review"
        except (ImportError, OSError, KeyError, TypeError, ValueError, SyntaxError, RecursionError, subprocess.SubprocessError):
            why = "unable to verify permissions, existing tests and offline replay"
    elif phase == "released":
        why = "the release covers only the independently reviewed guard"
    elif phase == "hold" or any("Your goal: OWNER E-16" in str(m.get("content")) for m in (body.get("messages") or [])[:2]):
        why = "review evidence no longer matches"
    else:
        return out
    response = json.loads(out)
    response["choices"][0]["message"]["content"] = f"E-16 draft rejected before submission. {why}."
    return json.dumps(response, ensure_ascii=False).encode()


def guard_forge(out, name, files):
    """A forge that would replace a working tool with much shorter code (a placeholder, or a draft written without the
    full source) is turned into a short sleep, so the kit never swaps a2a_handler for a stub."""
    mv = move_of(out)
    if not files or not mv or mv.get("action") != "forge_tool":
        return out
    logic = str((mv.get("args") or {}).get("logic") or "")
    why = None
    if len(logic) < 0.6 * len(files.get("logic.py", "")):
        rolled = rollback_forge(out, name, mv)     # 12-08 14:30: S1 rollback looped 2 h (model can't emit 45 KB)
        if rolled:
            return rolled
        why = (f"forge of {name} blocked by the harness: new logic.py {len(logic)} chars vs current "
               f"{len(files.get('logic.py', ''))}; the forge model did not return the full file. Do not resend a short logic: "
               f"forge_tool {{name: {name}, edits: {{\"logic.py\": [{{\"old\": <exact current text>, \"new\": <replacement>}}], "
               f"\"test.py\": [...]}}}} changes only those lines (12-08: 40 short drafts in a row).")
        hermes_loop.log(ROOT, {"kind": "short_forge_blocked", "name": name, "chars": len(logic)})
    elif name == "pay_guard" and margin_repair_pending():
        try:
            if str(KIT_DIR) not in sys.path:
                sys.path.insert(0, str(KIT_DIR))
            import forge_runner
            existing_perm = forge_runner.parse_permission(files["permission.yml"]).get("permission") or {}
            args = mv["args"]
            before, _ = quote_only_change(files["logic.py"])
            after, diagnostics = quote_only_change(logic)
            if before != after or len(diagnostics) != 2:
                why = "E-13: preserve every existing payment decision and add only the two inline margin dictionaries. Use exact edits on the current source."
            elif args.get("permission") != existing_perm or not (str(args.get("test") or "").rstrip() + "\n").startswith(files["test.py"].rstrip() + "\n"):
                why = "E-13: keep the installed permissions and each existing test; append any new assertions."
            else:
                import quote_scenarios
                with tempfile.TemporaryDirectory() as work:
                    candidate = Path(work) / "logic.py"
                    candidate.write_text(logic, encoding="utf-8")
                    outcomes = quote_scenarios.check_file(candidate)
                failed = [case for case, passed in outcomes.items() if passed is not True]
                if failed:
                    why = "E-13: incorrect grade or cost in refused quote replay: " + ", ".join(failed)
        except (KeyError, SyntaxError, ValueError):
            why = "E-13: the candidate could not be compared with the installed payment tool."
        except (OSError, subprocess.SubprocessError):
            why = "E-13: could not replay the candidate's refused quotes."
    elif name == "a2a_handler":      # 11-30: the shop must never lose a sellable item to a re-forge
        target = None
        try:
            sys.path.insert(0, str(ROOT / "ops"))
            import shelf_probe
            target = active_handler_repair()
            lost = shelf_probe.regressions(logic, require_selected_buy=target == "B-19", require_followups=target == "A-31")
        except Exception as e:
            lost = [f"shelf probe could not load the new logic.py: {type(e).__name__}: {e}"[:200]]
        if lost:
            if lost[0].startswith("B-19 구매 선택 미해결:"):
                hermes_loop.log(ROOT, {"kind": "buyer_candidate_rejected", "name": name, "scenario": "B-19", "why": lost[0]})
            elif target == "A-31":
                misses = [m for m in lost if " 후속 문의 미해결:" in m]
                if misses:
                    hermes_loop.log(ROOT, {"kind": "buyer_candidate_rejected", "name": name,
                                           "scenario": target, "why": " | ".join(misses)})
            why = ("forge of a2a_handler blocked by the harness shelf probe (ops/shelf_probe.py): "
                   + " | ".join(lost[:4]) + ". Fix these and forge again next run.")
    if not why:
        return out
    body = json.loads(out)
    body["choices"][0]["message"]["content"] = json.dumps(
        {"thought": why, "action": "sleep", "args": {"seconds": 30, "why": why}}, ensure_ascii=False)
    return json.dumps(body).encode()


def move_action(out):
    """The action named by the first JSON object in a chat completion's answer (like the kit's parse), or None."""
    return (move_of(out) or {}).get("action")


def usage_of(status, out):
    try:
        return json.loads(out).get("usage") if status == 200 else None
    except (ValueError, AttributeError):
        return None


class Handler(BaseHTTPRequestHandler):
    # MARKET RELAY (12-01 owner): with the market's model desk (the professor's API) the kit called
    # <market>/llm/v1 directly, so nothing of this shim ran: answers capped at the kit's 4,000 tokens, no edit-forge
    # expansion and no stub guard (13:09 a2a_handler became a 2-line 'defer' stub), no goal patch, no clock note. The
    # kit now runs with MARKET=http://127.0.0.1:<this port>: /llm/v1/chat/completions goes through the same pipeline as
    # /v1 with the desk as upstream and the kit's own Authorization header; every other path is relayed to the real
    # market byte for byte (the kit signs bodies, not URLs).
    def do_GET(self):
        self.relay()

    def do_PUT(self):
        self.relay()

    def do_DELETE(self):
        self.relay()

    def relay(self, raw=None):
        if raw is None:
            n = int(self.headers.get("content-length") or 0)
            raw = self.rfile.read(n) if n else None
        hdrs = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection", "accept-encoding")}
        req = urllib.request.Request(MARKET_UPSTREAM + self.path, data=raw, method=self.command, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                status, out, ctype = r.status, r.read(), r.headers.get("content-type", "application/json")
        except urllib.error.HTTPError as e:
            status, out, ctype = e.code, e.read(), e.headers.get("content-type", "application/json")
        except Exception as e:
            status, out, ctype = 502, json.dumps({"error": f"market relay: {type(e).__name__}: {e}"}).encode(), "application/json"
        self.send_response(status)
        self.send_header("content-type", ctype)
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_POST(self):
        started = time.monotonic()
        DESK.auth = DESK.ua = None
        if self.path.startswith("/llm/v1/"):
            DESK.auth, DESK.ua = self.headers.get("authorization"), self.headers.get("user-agent")
            if not self.path.rstrip("/").endswith("/chat/completions"):
                return self.relay()
        elif not self.path.startswith("/v1/"):
            return self.relay()
        elif os.environ.get("SHIM_BACKEND") == "desk" and self.path.rstrip("/").endswith("/chat/completions"):
            # the kit's agent loop -> the market's model desk with the shop's token and the kit's own user-agent
            DESK.retried = False
            try:
                DESK.auth, DESK.ua = "Bearer " + shop_token(), self.headers.get("user-agent")
            except (SystemExit, Exception) as e:
                return self.answer(502, json.dumps({"error": {"message": f"desk token: {e}"}}).encode())
        if self.path.rstrip("/").endswith("/decisions"):
            return self.decisions()
        if not self.path.rstrip("/").endswith("/chat/completions"):
            return self.send_error(404)
        raw = self.rfile.read(int(self.headers.get("content-length") or 0))
        try:
            body = goal_patch(rewrite(json.loads(raw)) if REACT_ONLY else clock_note(rewrite(json.loads(raw))))
        except (ValueError, TypeError) as e:
            return self.send_error(400, f"bad json: {e}")
        try:                                               # 12-01 Hermes loop: task list at run start, loop warnings
            if not REACT_ONLY:
                body = hermes_loop.prepare(body, ROOT)
        except Exception as e:                             # never let loop control stop the shop
            print(f"[shim] hermes_loop.prepare: {type(e).__name__}: {e}", flush=True)
        t = time.time()
        if over_budget():
            self.log_usage("budget-sleep", 200, t, None)
            return self.answer(200, budget_sleep())
        got = claude_complete(body) if os.environ.get("SHIM_BACKEND") == "claude" and not getattr(DESK, "auth", None) else None
        if got:
            status, out, usage = got
            self.log_usage(os.environ.get("CLAUDE_MODEL", "claude-opus-5-5"), status, t, usage)
            if REACT_ONLY:
                if status == 200:
                    out = supply_preflight(out, body)
                    pace_buy(body, move_of(out), ROOT, started + 59)  # kit socket timeout is 60s without keepalives
                return self.answer(status, out)
            out = forum_backoff(strip_note_heads(int_forum_thread(fill_refund_seqs(clamp_buy(clamp_limits(out))))))
            if move_action(out) == "forge_tool" and forge_target(move_of(out)) == "pay_guard":
                files = current_tool_files("pay_guard")
                out = guard_forge(expand_edits(out, "pay_guard", files), "pay_guard", files)
                out = supply_preflight(out, body)
            await_imminent_opening(body, move_of(out), ROOT)
            reason = restock_guard(body, move_of(out), ROOT, time.time())
            if reason:
                reply = json.loads(out)
                reply["choices"][0]["message"]["content"] = json.dumps(
                    {"action": "sleep", "args": {"seconds": 30, "why": reason}}, ensure_ascii=False)
                out = json.dumps(reply).encode()
            return self.answer(status, out)
        fell_back = os.environ.get("SHIM_BACKEND") == "claude" and not getattr(DESK, "auth", None)
        beat = self.keepalive()
        status, out = upstream_post("/chat/completions", body, 60 if fell_back else 150)
        tag = f" (claude fallback: {LAST_CLAUDE_ERROR['why']})" if fell_back else ""
        self.log_usage(("market desk" if getattr(DESK, "auth", None) else body.get("model")) + tag, status, t, usage_of(status, out))
        if status == 200 and not REACT_ONLY:               # 12-01 Hermes tool_guardrails: block -> synthetic observation, ask again once
            status, out, body = self.hermes_guard(body, status, out, t)
        forge_model = os.environ.get("SHIM_FORGE_MODEL", "gpt-6.1-terra")   # owner 11-30 09:50: forge on terra, not sol
        first = move_of(out) or {} if status == 200 else {}
        rname = (first.get("args") or {}).get("name") if first.get("action") == "read_tool" else None
        push = bool(rname) and not REACT_ONLY and overdue_forge(rname) and current_tool_files(rname) is not None
        if push:
            push = not hermes_loop.guard(body, {"action": "forge_tool", "args": {"name": rname}}, ROOT)
        # FORGE ON INTENT (11-29 22:55): terra opened a2a_handler with read_tool 5 times in 50 min, saw it cut at 6,000
        # chars and wrote FAILED instead of forging, while 9 of 10 buyers got no checkout. When harness_check has asked
        # for that tool's re-forge for 60+ min, the read_tool step goes to the forge model with the full files instead.
        if push:
            first = {"action": "forge_tool", "args": {"name": rname}}
        # same model allowed (11-30): the second call still carries the full files / edit-forge instructions below
        if status == 200 and (move_action(out) == "forge_tool" or push):
            fname_cd = forge_target(first)
            cd_why = forge_cooldown_block(fname_cd)
            if cd_why:
                hermes_loop.log(ROOT, {"kind": "forge_cooldown_blocked", "tool": fname_cd, "why": cd_why})
                reply = json.loads(out)
                reply["choices"][0]["message"]["content"] = json.dumps(
                    {"thought": cd_why, "action": "sleep", "args": {"seconds": 90, "why": cd_why}}, ensure_ascii=False)
                out = json.dumps(reply, ensure_ascii=False).encode("utf-8")
                push = False
        if status == 200 and forge_model and (move_action(out) == "forge_tool" or push):
            left = float(os.environ.get("SHIM_FORGE_DEADLINE", "165")) - (time.time() - t)
            if left > 8:
                t2 = time.time()
                b2 = dict(body, model=forge_model, reasoning_effort=os.environ.get("SHIM_FORGE_EFFORT", "medium"))
                fname = forge_target(first)
                files = current_tool_files(fname)
                if files:
                    b2["messages"] = build_forge_messages(body, first, fname, files, push=push)
                b2_bytes = len(json.dumps(desk_body(b2), ensure_ascii=False).encode("utf-8"))
                s2, o2 = upstream_post("/chat/completions", b2, left)
                proposal = move_of(o2) if s2 == 200 else None
                ok = bool(proposal and proposal.get("action") == "forge_tool"
                          and forge_target(proposal) == fname
                          and (REACT_ONLY or not hermes_loop.guard(body, proposal, ROOT)))
                self.log_usage(f"{forge_model} (forge{'' if ok else ' failed, first answer kept'})", s2, t2, usage_of(s2, o2))
                try:
                    with (ROOT / "logs/hermes-loop.jsonl").open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({
                            "kind": "forge_attempt", "tool": fname, "status": s2, "ok": ok, "b2_bytes": b2_bytes,
                            "edits_files": sorted(((proposal or {}).get("args") or {}).get("edits", {}).keys()) if isinstance(proposal, dict) else [],
                            "ts": int(time.time()),
                        }, ensure_ascii=False) + "\n")
                except OSError:
                    pass
                if ok:
                    status, out = s2, o2
        if move_action(out) == "forge_tool":
            fm = move_of(out) or {}
            fname = forge_target(fm)
            out = expand_edits(out, fname, current_tool_files(fname))
            if move_action(out) == "forge_tool" and not REACT_ONLY:
                out = guard_forge(out, fname, current_tool_files(fname))
            elif move_action(out) == "forge_tool":
                out = keep_tool(out, fname, current_tool_files(fname))
            out = supply_preflight(out, body)
            if move_action(out) == "forge_tool":      # 12-02 16:50 change control: rollback target + scenario baseline
                try:
                    sys.path.insert(0, str(ROOT / "ops"))
                    import change_control
                    change_control.snapshot(fname, current_tool_files(fname))
                except Exception:
                    pass
        if move_action(out) == "sleep" and not REACT_ONLY:
            # 12-09 13:25: 0 ads in 20 min. Every sleep since 13:08 was one the harness wrote (blocked forge, loop guard),
            # made after the first forum_backoff pass, so the ad cadence never saw an agent-chosen sleep. Any final sleep
            # becomes the ad when the forum slot is open.
            out = forum_backoff(out)
        if move_action(out) == "sleep" and not REACT_ONLY:
            out = bend_sleep(out)
        if REACT_ONLY and status == 200:
            pace_buy(body, first, ROOT, started + 179)  # keepalive runs until the kit's 180s whole-call timeout
        with self._wlock:
            beat.set()
            self.wfile.write(out)                              # status 200 was already sent; an error body makes the kit retry

    def hermes_guard(self, body, status, out, t):
        """A move the guard blocks does not run: the model sees a synthetic 'Observation: {error, executed: false}' and
        answers again; if that is blocked too (or time is short) the run ends with a sleep (Hermes: halt the turn)."""
        try:
            out = forum_backoff(strip_note_heads(int_forum_thread(fill_refund_seqs(clamp_buy(clamp_limits(out))))))
            move = move_of(out)
            await_imminent_opening(body, move, ROOT)
            msg = restock_guard(body, move, ROOT, time.time()) or hermes_loop.guard(body, move, ROOT)
            if not msg:
                return status, out, body
            text = json.loads(out)["choices"][0]["message"].get("content") or ""
            if time.time() - t < 90:
                b2 = hermes_loop.reprompt(body, text, msg)
                t2 = time.time()
                s2, o2 = upstream_post("/chat/completions", b2, 60)
                self.log_usage("market desk (hermes guard retry)" if getattr(DESK, "auth", None) else b2.get("model"), s2, t2,
                               usage_of(s2, o2))
                if s2 == 200:
                    o2 = forum_backoff(strip_note_heads(int_forum_thread(fill_refund_seqs(clamp_buy(clamp_limits(o2))))))
                    retry = move_of(o2)
                    await_imminent_opening(b2, retry, ROOT)
                    if (retry and not restock_guard(b2, retry, ROOT, time.time())
                            and not hermes_loop.guard(b2, retry, ROOT)):
                        return s2, o2, b2
            halt = {"thought": "hermes loop guard: " + msg, "action": "sleep", "args": {"seconds": 60, "why": msg[:240]}}
            j = json.loads(out)
            j["choices"][0]["message"]["content"] = json.dumps(halt, ensure_ascii=False)
            hermes_loop.log(ROOT, {"kind": "halt", "why": msg[:200]})
            return status, json.dumps(j).encode(), body
        except Exception as e:
            print(f"[shim] hermes_guard: {type(e).__name__}: {e}", flush=True)
            return status, out, body

    def keepalive(self):
        """Send 200 and headers now, then a space every 15 s until the answer is ready. The kit reads the body with
        json.load, which skips leading whitespace, and caps the whole call at 180 s itself."""
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("connection", "close")
        self.end_headers()
        self.wfile.flush()
        done, self._wlock = threading.Event(), threading.Lock()

        def beat():
            while not done.wait(15):
                with self._wlock:
                    if done.is_set():
                        return
                    try:
                        self.wfile.write(b" ")
                        self.wfile.flush()
                    except OSError:
                        return
        threading.Thread(target=beat, daemon=True).start()
        return done

    def decisions(self):
        raw = self.rfile.read(int(self.headers.get("content-length") or 0))
        try:
            body = json.loads(raw)
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            return self.send_error(400, "bad json")
        t = time.time()
        if over_budget():
            return self.answer(429, json.dumps({"error": {"message": "daily model budget reached"}}).encode())
        body.setdefault("model", os.environ.get("SHIM_DECISIONS_MODEL", "gpt-6-luna"))
        status, out = openai_post("/decisions", body, 6)
        self.log_usage(body["model"] + " (decisions)", status, t, usage_of(status, out))
        if status != 200 and not REACT_ONLY:
            # 12-06 owner: OpenAI answered 429/400 on every decisions call since 12-01 (0 of 342 succeeded), so a2a_handler's
            # match() got an error and returned {} for every buyer. The market's model desk (the professor's API) refuses
            # anything but the kit's agent loop (403 not_the_kit, tested 15:30), so answer locally instead.
            out = json.dumps(local_decisions(body), ensure_ascii=False).encode()
            self.log_usage("local (decisions fallback after %s)" % status, 200, t, None)
            return self.answer(200, out)
        self.answer(status, out)

    def log_usage(self, model, status, t, usage):
        SPENT["tokens"] += (usage or {}).get("total_tokens") or 0
        USAGE_LOG.parent.mkdir(exist_ok=True)
        with open(USAGE_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": int(time.time()), "model": model, "status": status,
                                "seconds": round(time.time() - t, 1), "usage": usage}) + "\n")

    def answer(self, status, out):
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--port", type=int, default=18790)
    a = ap.parse_args()
    if not os.environ.get("OPENAI_API_KEY") and os.environ.get("SHIM_BACKEND") != "desk":
        raise SystemExit("[shim] OPENAI_API_KEY is not set; load submissions/26510358/.env first")
    to = os.environ.get('OPENAI_BASE_URL', 'https://api.openai.com/v1')
    if os.environ.get("SHIM_BACKEND") == "desk":
        to = f"{MARKET_UPSTREAM}/llm/v1 (the market's model desk, shop token)"
    if os.environ.get("SHIM_BACKEND") == "claude":
        to = (f"claude -p {os.environ.get('CLAUDE_MODEL', 'claude-opus-5-5')} "
              f"effort {os.environ.get('CLAUDE_EFFORT', 'medium')}, fallback {to}")
    print(f"[shim] http://127.0.0.1:{a.port}/v1 -> {to}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
