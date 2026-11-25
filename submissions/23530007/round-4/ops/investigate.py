#!/usr/bin/env python3
"""The investigator: a headless Claude Code session that does what the operator did by hand on 11-25, when the goals
stay missed although the roles acted.

    .venv/bin/python ops/investigate.py            run one investigation now (prints the result)
    .venv/bin/python ops/investigate.py --dry-run  print the prompt only

Why: the LLM roles (ops/brain.py) see summaries. On 11-25 they treated symptoms (raised the fast-line budget while cash
fell; reversed the owner's checkout design) and missed causes only the raw data showed (the agent called restock twice
per window, so the per-call budget doubled; replies pasted 855-character checkouts). The investigator reads the raw
data with read-only tools (ops/query.py SQL on the market database, logs, state files, the agent's tool source,
ops/detect.py, ops/scorecard.py), finds the cause of each goal that stays missed, and answers in JSON:
  params  bounded numbers (applied through brain.apply_params as role "investigator")
  tasks   instructions for the shop agent with a code check (ops/tasks.py follows them)
  ops     changes only code in ops/ can make (alerted to the owner and kept in investigation.json for the next
          person or Claude Code session; the investigator cannot edit files)
When: ops/brain.py runs it when a goal has been missed for INVESTIGATE_AFTER and the last investigation is older than
INVESTIGATE_GAP, or every 8 hours. Cost goes to the operator's Claude Code account; each run is logged with its cost
in logs/investigations.jsonl and counted by the self-check's spend pace.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

INVESTIGATE_AFTER = 90 * 60
INVESTIGATE_GAP = 2 * 3600
SCHEDULE = 8 * 3600
MODEL = "sonnet"
TOOLS = ["Read", "Grep", "Glob", "Bash(.venv/bin/python ops/query.py:*)", "Bash(.venv/bin/python ops/detect.py)",
         "Bash(.venv/bin/python ops/scorecard.py)", "Bash(.venv/bin/python ops/diagnose.py)", "Bash(.venv/bin/python ops/tasks.py)",
         "Bash(.venv/bin/python ops/selfcheck.py)", "Bash(tail:*)", "Bash(head:*)", "Bash(grep:*)", "Bash(wc:*)", "Bash(date:*)"]

PROMPT = """You are the INVESTIGATOR for the shop "yms979" in Agent Market Round 4 (the course's final exam). The grade
is the shop wallet's cash at the close, ranked among students. The owner's goals, the rules every role follows and the
decisions you must not reopen are in ops/brain.py (COMMON). Read them first: grep -n "THE GOALS" -A 12 ops/brain.py and
grep -n "DECIDED BY THE OWNER" -A 10 ops/brain.py.

These goals have been missed for a while although the roles acted:
{missed}

Find the ROOT CAUSE of each, with numbers from the raw data, not from the summaries. You may only read:
- .venv/bin/python ops/query.py "<SQL>" (read-only; --schema for tables; ledger.data is JSON text, use json_extract)
- logs/react.jsonl (the agent's every move with args and observation; restock results are in observation),
  logs/agent-kit.log, logs/params.jsonl (every setting change with role and reason), logs/brain.jsonl
- state/offers.jsonl (every offer: who, sku, unit, price, cost, list), state/requests.jsonl (what customers asked
  that we lacked, with their words), state/plan.json, state/cap.json, state/a2a_inv.json (stock units)
- tools/<name>/logic.py (the agent's tools, read-only), ops/*.py, ops/params.json
- .venv/bin/python ops/detect.py / ops/scorecard.py / ops/selfcheck.py / ops/tasks.py (print the current state)
Typical causes found by hand on 11-25: a tool called twice per window so a per-call budget doubled; a role moving a
number in the direction that worsens a missed goal; the agent's reply text breaking the payment flow; a formula
constant far from the data; our own check reading the agent's record instead of the market. Look for causes like
these, and for new ones. Check each cause against the data before you name it.

BUDGET: at most 25 tool calls, then answer. A run that hits the turn limit before the JSON changes nothing (11-26 02:08 and
04:13 both ended at 41 turns with no answer while the share fell to 18-29%).
Answer with ONE JSON object and nothing after it:
{{"summary": "<3-5 short Korean lines for the owner: what is wrong, the cause, what you changed>",
 "causes": [{{"goal": "<key>", "cause": "<Korean>", "evidence": "<the numbers and where you found them>"}}],
 "params": [{{"path": "<a path from brain.BOUNDS>", "value": <number>, "why": "<Korean>"}}],
 "tasks": [{{"text": "<Korean instruction for the shop agent>", "check": "<fast_restock|price_gap_clear|complaints_drop|orders_pass|probe_holds_zero|forum_recent|forged|offer_field|pay_retry|manual>", "args": {{}}}}],
 "ops": [{{"what": "<a change only code in ops/ can make>", "why": "<Korean>"}}]}}
At most 3 params and 2 tasks. Do not repeat an open task (ops/tasks.py lists them). Never propose anything against the
owner's decisions."""


def missed_goals(cfg, now=None):
    now = now or time.time()
    sc = S.read_json(cfg["state_dir"] / "scorecard.json", {}) or {}
    return [i for i in sc.get("items", []) if not i.get("ok") and i.get("missed_since") and now - i["missed_since"] >= INVESTIGATE_AFTER
            and i.get("owner") != "selfcheck"]


def due(cfg, now=None):
    now = now or time.time()
    st = S.read_json(cfg["state_dir"] / "investigation.json", {}) or {}
    last = st.get("at", 0)
    b = S.read_json(cfg["state_dir"] / "brain_state.json", {}) or {}
    if b.get("investigate_now") and now - last >= 1800 and not st.get("running"):   # the guard's circuit breaker tripped
        why = b.pop("investigate_now")
        S.write_json_atomic(cfg["state_dir"] / "brain_state.json", b)
        return "회로 차단: " + why
    if now - last < INVESTIGATE_GAP:
        return None
    m = missed_goals(cfg, now)
    if m:
        return "목표 미달 지속: " + ", ".join(i["key"] for i in m)
    if now - last >= SCHEDULE:
        return "정기 조사"
    return None


def run(cfg, why="manual", dry=False):
    now = time.time()
    m = missed_goals(cfg, now)
    missed = "\n".join(f"- {i['key']}: {i['label']} = {i['value']} (target {i['target']}), missed {(now - i['missed_since']) / 60:.0f} min, "
                       f"owner {i['owner']}. {i.get('note') or ''}" for i in m) or "- (none missed long: do a general check of the goals)"
    prompt = PROMPT.format(missed=missed)
    if dry:
        print(prompt)
        return {}
    S.write_json_atomic(cfg["state_dir"] / "investigation.json", {"at": int(now), "running": True, "why": why})   # no second run meanwhile
    cmd = ["claude", "-p", prompt, "--model", MODEL, "--output-format", "json", "--max-turns", "60",
           "--allowedTools", " ".join(TOOLS), "--disallowedTools", "Edit Write NotebookEdit"]
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=str(cfg["dir"]), capture_output=True, text=True, timeout=1200)
        meta = json.loads(p.stdout or "{}")
    except (subprocess.TimeoutExpired, ValueError) as e:
        meta = {"result": "", "error": f"{type(e).__name__}"}
    text = meta.get("result") or ""
    if not re.search(r"\{[\s\S]*\}\s*$", text.strip()) and meta.get("session_id"):
        # 11-26: the turn limit cut two runs before the JSON; resume the same session and ask only for the answer
        try:
            p2 = subprocess.run(["claude", "-p", "Stop investigating. Answer now with the ONE JSON object the task asked for, from what you found.",
                                 "--resume", meta["session_id"], "--model", MODEL, "--output-format", "json", "--max-turns", "3",
                                 "--allowedTools", " ".join(TOOLS), "--disallowedTools", "Edit Write NotebookEdit"],
                                cwd=str(cfg["dir"]), capture_output=True, text=True, timeout=600)
            m2 = json.loads(p2.stdout or "{}")
            text = m2.get("result") or text
            meta["total_cost_usd"] = (meta.get("total_cost_usd") or 0) + (m2.get("total_cost_usd") or 0)
            meta["resumed"] = True
        except (subprocess.TimeoutExpired, ValueError) as e:
            meta["error"] = f"resume {type(e).__name__}"
    out = {}
    mt = re.search(r"\{[\s\S]*\}\s*$", text.strip())
    if mt:
        try:
            out = json.loads(mt.group(0))
        except ValueError:
            out = {}
    import brain
    import tasks as T
    changed = brain.apply_params(cfg, "investigator", out.get("params"), False) if out.get("params") else []
    opened = []
    for t in (out.get("tasks") or [])[:2]:
        if isinstance(t, dict) and t.get("text"):
            got = T.add(cfg, str(t["text"])[:900], str(t.get("check") or "manual"), t.get("args") if isinstance(t.get("args"), dict) else {},
                        by="investigator", tell=lambda msg: brain.tell(cfg, "조사관", msg, False))
            opened.append(got.get("id"))
    rec = {"at": int(now), "why": why, "seconds": round(time.time() - t0), "cost_usd": meta.get("total_cost_usd"),
           "turns": meta.get("num_turns"), "summary": out.get("summary") or text[:600], "causes": out.get("causes"),
           "params_changed": changed, "tasks_opened": opened, "ops": out.get("ops"), "error": meta.get("error") or (meta.get("subtype") if meta.get("subtype") != "success" else None), "resumed": meta.get("resumed")}
    S.write_json_atomic(cfg["state_dir"] / "investigation.json", rec)
    with open(cfg["dir"] / "logs" / "investigations.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    r = run(S.config(), "manual", a.dry_run)
    print(json.dumps(r, ensure_ascii=False, indent=1, default=str))
