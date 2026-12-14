#!/usr/bin/env python3
"""Change control (12-02 16:50, owner): do not stop changes, control how they land.

Why: from 12-02 05:59 to 14:36 stock_and_price was forged ~45 times; meanwhile 7 listed items were priced under the
handler floor and sold nothing. On 11-30 a2a_handler v45 broke every time sale for 3.5 h. In the last 6 h 128 of
~170 memory writes were the FUNNEL line, a number code can compute, rewritten every run. Forge-heavy hours did not
sell less by themselves (conversion 0.19 with 0 forges and with 5+): the cost is the regressions and the drift
buyers see (re-quoted prices, posted price != checkout). So:

  1. forge      a tool is forged only to fix a failed scenario of that tool (ops/scenario_check.json) or the [>]
                task that names it; at most 2 forges per tool per 6 h unless a sev-1 scenario of it is failing.
                Before each forge the current files are kept in ops/tool_snapshots/<tool>/<time>/; after it,
                harness_check compares the tool's scenarios with the last result before the forge and raises a sev-1
                problem naming the snapshot to roll back to if one that passed now fails (regressions()).
  2. price      (harness_check + scenario P-1) a listed price changes at most once an hour and by 2% or more;
                a price quoted to a buyer holds 1 h (scenario B-5).
  3. memory     notes.md is the agent's working memory (the prompt shows its last 3,000 chars every run), so it
                holds decisions only. FUNNEL and WANTED are computed by the harness (ops/funnel.json) and not written.
                A write that changes nothing (same line up to numbers/times) is refused; at most 2 writes an hour
                (4 if the line is FAILED with a next step or LEARNED). Refused writes are kept in
                ops/memory_log.jsonl, so nothing is lost: recall {mode:read, path:ops/memory_log.jsonl}.
  4. owner      goal/harness changes land in two batches a day; ops/owner_batch.py records the scenario summary
                before and after each batch in ops/change_log.jsonl.
"""
import json
import re
import shutil
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

R = Path(__file__).resolve().parent.parent
FORGE_WINDOW, FORGE_MAX = 6 * 3600, 2
CONTROL_START = 1796972547            # 12-11 16:02 owner batch: reset 6h forge budget for Top-10 turnaround & G-10/G-14 v2
MEM_WINDOW, MEM_MAX, MEM_MAX_KEY = 3600, 2, 4
COMPUTED = re.compile(r"^\s*(FUNNEL|WANTED)\b")
KEY_LINE = re.compile(r"^\s*(LEARNED|EXP)\b|다음[:=]|→")

# Bump only checks whose pass/fail criteria changed. Unversioned rows and snapshots use version 1.
CRITERIA_VERSIONS = {
    **{(sid, "conversation"): 2 for sid in
       ("A-8", "A-9", "A-23", "A-24", "A-25", "B-8", "C-9", "D-15", "D-16", "F-2", "F-6", "F-7")},
    ("B-8", "audit"): 2,
    ("F-8", "audit"): 2,
    ("G-4", "contract"): 2,
    ("G-5", "contract"): 4,
    ("G-7", "contract"): 2,
    ("H-1", "contract"): 2,
    ("H-12", "replay"): 2,
    ("H-6", "contract"): 2,
    ("I-3", "loop"): 2,
    ("P-1", "contract"): 2,
    ("P-3", "replay"): 3,
    ("E-8", "contract"): 2,
    ("E-13", "audit"): 2,
    ("G-10", "contract"): 3,
    ("G-11", "contract"): 2,
    ("G-14", "contract"): 4,
    ("G-16", "replay"): 2,
    ("G-17", "replay"): 2,
}


def stamp_criteria(results):
    """Record the criteria when each result is measured, before it is saved or compared."""
    for row in results:
        version = CRITERIA_VERSIONS.get((row["id"], row["kind"]))
        if version is not None:
            row["criteria_version"] = version


def comparison_key(row):
    key = row["id"] + ":" + row.get("kind", "")
    version = row.get("criteria_version", 1)
    return key if version == 1 else f"{key}@{version}"


def _load(p, default):
    try:
        return json.loads((R / p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _rows(rel, since):
    out = []
    try:
        with open(R / rel, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if float(d.get("ts") or d.get("at") or 0) >= since:
                    out.append(d)
    except OSError:
        pass
    return out


def _scenarios():
    return (_load("ops/scenario_check.json", {}) or {}).get("results") or []


def failing(tool):
    return [r for r in _scenarios() if r.get("status") == "fail" and r.get("tool") == tool]


# ---- 1. forge ---------------------------------------------------------------------------------------------------------
def forge_retry_times(forges, scenarios, now):
    """Earliest whole-second retry for each capped tool. Failed attempts also consume a slot."""
    urgent = {r.get("tool") for r in scenarios if r.get("status") == "fail" and r.get("sev") == 1}
    since = max(CONTROL_START, now - FORGE_WINDOW)
    attempts = {}
    for row in forges:
        tool, ts = row.get("tool"), row.get("ts")
        if tool and tool not in urgent and isinstance(ts, (int, float)) and since <= ts <= now:
            attempts.setdefault(tool, []).append(ts)
    return {tool: int(sorted(stamps)[-FORGE_MAX] + FORGE_WINDOW) + 1 for tool, stamps in attempts.items()
            if len(stamps) >= FORGE_MAX}


def forge_gate(tool, top_task, now=None):
    """None (allow) or why the forge is refused."""
    now = now or time.time()
    scenarios = _scenarios()
    named = tool in (top_task or "")[:200]
    if not named and not any(r.get("tool") == tool and r.get("status") == "fail" for r in scenarios):
        return (f"Blocked forge_tool {tool} (change control): no failed scenario names {tool} "
                f"(ops/scenario_check.json) and the [>] task is about something else. A forge is accepted only when it "
                f"fixes a failed scenario of that tool. Work the [>] task.")
    forges = _rows("logs/forge.jsonl", max(now - FORGE_WINDOW, CONTROL_START))
    retry_at = forge_retry_times(forges, scenarios, now).get(tool)
    if retry_at:
        retry = time.strftime("%m-%d %H:%M:%S", time.localtime(retry_at))
        return (f"Blocked forge_tool {tool} (change control): limit {FORGE_MAX} attempts per 6 h. "
                f"Next slot {retry} unless a measured severity-1 scenario fails. Continue an executable task.")
    return None


def snapshot(tool, files, now=None):
    """Keep the current files before a forge replaces them (rollback target)."""
    if not files:
        return None
    now = now or time.time()
    d = R / "ops" / "tool_snapshots" / tool / time.strftime("%m%d-%H%M%S", time.localtime(now))
    d.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        if name.endswith((".py", ".yml", ".json")) and isinstance(text, str):
            (d / name).write_text(text, encoding="utf-8")
    keep = sorted((R / "ops" / "tool_snapshots" / tool).iterdir())
    for old in keep[:-6]:                         # last 6 versions per tool
        shutil.rmtree(old, ignore_errors=True)
    (d / "scenarios_before.json").write_text(json.dumps(
        {comparison_key(r): r["status"] for r in _scenarios() if r.get("tool") == tool},
        ensure_ascii=False), encoding="utf-8")
    return d


def regressions(results, now=None):
    """Scenarios of a tool that passed in its last snapshot (taken right before its last forge) and fail now."""
    now = now or time.time()
    out = []
    base = R / "ops" / "tool_snapshots"
    if not base.exists():
        return out
    # These observations depend on a moving catalog or a ledger window. The G-5 replay separately
    # runs the writer twice with the same fixture across forges to establish a code regression.
    operational = {("G-4", "contract"), ("G-5", "contract"), ("P-1", "contract"), ("E-8", "contract")}
    cur = {(r["tool"], comparison_key(r)): r["status"] for r in results
           if (r["id"], r.get("kind")) not in operational}
    for tdir in base.iterdir():
        snaps = sorted(p for p in tdir.iterdir() if (p / "scenarios_before.json").exists())
        if not snaps:
            continue
        last = snaps[-1]
        if now - last.stat().st_mtime > 6 * 3600:
            continue
        before = json.loads((last / "scenarios_before.json").read_text(encoding="utf-8"))
        broke = [k for k, st in before.items() if st == "pass" and cur.get((tdir.name, k)) == "fail"]
        if broke:
            out.append({"tool": tdir.name, "snapshot": str(last.relative_to(R)), "broke": broke})
    return out


# ---- 3. memory --------------------------------------------------------------------------------------------------------
def _lines(args):
    if args.get("mode") == "patch":
        return [str(args.get("line") or "")], args.get("section")
    if "text" in args:
        return str(args.get("text") or "").splitlines(), None
    return [l for h in ("rules", "now", "failed") for l in str(args.get(h) or "").splitlines()], None


def _norm(s):
    return re.sub(r"[\d,.:\-+/%=~]+", "#", s).strip()


def memory_gate(act, args, now=None):
    """None (allow) or why this notes write is refused. Refused content goes to ops/memory_log.jsonl."""
    now = now or time.time()
    if act == "memory" and args.get("mode") == "limits":
        return None
    lines, section = _lines(args)
    lines = [l for l in lines if l.strip()]
    if not lines:
        return None
    why = None
    if act == "memory" and args.get("mode") == "patch" and all(COMPUTED.match(l) for l in lines):
        why = ("FUNNEL and WANTED are computed by the harness every 5 min (harness_check.json funnel, ops/funnel.json; "
               "the owner app reads them there). Do not write them to notes.md.")
    if not why and act == "memory" and args.get("mode") == "patch":
        try:
            cur = (R / "notes.md").read_text(encoding="utf-8").splitlines()
        except OSError:
            cur = []
        pre = str(args.get("prefix") or "")
        old = next((l for l in cur if pre and l.startswith(pre)), None)
        if old is not None and _norm(old) == _norm(lines[0]):
            why = ("this line says the same as the one in notes.md (only numbers or times differ): no state changed. "
                   "Write memory only when a decision, blocker or result changes.")
    if not why:
        recent = [d for d in _rows("ops/memory_log.jsonl", now - MEM_WINDOW) if d.get("written")]
        key = section == "FAILED" or any(KEY_LINE.search(l) for l in lines)
        cap = MEM_MAX_KEY if key else MEM_MAX
        if len(recent) >= cap:
            why = (f"{len(recent)} notes writes in the last hour (limit {MEM_MAX}, {MEM_MAX_KEY} for FAILED-with-next-step "
                   "or LEARNED). notes.md is working memory for decisions; routine progress belongs in the logs.")
    rec = {"ts": now, "act": act, "mode": args.get("mode"), "section": section, "lines": [l[:300] for l in lines[:6]],
           "written": why is None}
    if why:
        rec["refused"] = why[:160]
    with open(R / "ops" / "memory_log.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    if why:
        return (f"Refused {act} (memory control): {why} The content is kept in ops/memory_log.jsonl "
                "(recall {mode:read, path:ops/memory_log.jsonl}) so nothing is lost. Continue with the next step.")
    return None


def gate(move, top_task="", now=None):
    act = str(move.get("action"))
    args = move.get("args") if isinstance(move.get("args"), dict) else {}
    if act in ("memory", "write_note"):
        return memory_gate(act, args, now)
    if act == "forge_tool":
        return forge_gate(str(args.get("name")), top_task, now)
    return None


# ---- funnel computed by code (replaces the agent's FUNNEL / WANTED lines) --------------------------------------------
FUNNEL_FIELDS = ("m", "i", "c", "s", "today")
FUNNEL_MAX_AGE = 15 * 60


def fresh_funnel(snapshot, now):
    """The hourly counters and KST day's total must come from one recent observation."""
    if not isinstance(snapshot, dict):
        return False
    measured = snapshot.get("observed_at")
    if type(measured) not in (float, int) or not 0 <= now - measured <= FUNNEL_MAX_AGE:
        return False
    return ((now + 9 * 3600) // 86400 == (measured + 9 * 3600) // 86400
            and all(type(snapshot.get(k)) is int and snapshot[k] >= 0 for k in FUNNEL_FIELDS))


def funnel(now, ledger, shop_url, skew=0, verify=None):
    import checkout_trace
    hour = [e for e in ledger if 0 <= now - (e["ts"] + skew) <= 3600]
    m = sum(1 for e in hour if e.get("kind") == "settle")
    s = sum(1 for e in hour if e.get("kind") == "settle" and (e.get("data") or {}).get("shop") == shop_url)
    kst = timezone(timedelta(hours=9))
    day0 = datetime.fromtimestamp(now, kst).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    today = sum(1 for e in ledger if e.get("kind") == "settle" and day0 <= e["ts"] + skew <= now
                and (e.get("data") or {}).get("shop") == shop_url)
    messages = [r for r in _rows("customers.jsonl", now - 3600) if (r.get("at") or r.get("ts")) <= now]
    evidence = checkout_trace.trace(messages, hour, shop_url, verify)
    i, c = len(messages), evidence["issued"]
    from collections import Counter
    wanted = Counter()
    for d in _rows("wanted.jsonl", now - 86400):
        w = d.get("item") or d.get("name") or d.get("want")
        if w:
            wanted[str(w)[:12]] += 1
    out = {"at": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "m": m, "i": i, "c": c, "s": s, "today": today,
           "observed_at": now, "checkout_trace": evidence, "trace_summary": checkout_trace.summary(evidence),
           "wanted": wanted.most_common(5),
           "line": f"FUNNEL {time.strftime('%Y-%m-%d %H:%M', time.localtime(now))} m={m} i={i} c={c} s={s} today={today}"}
    tmp = R / "ops" / "funnel.json.tmp"
    tmp.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    tmp.replace(R / "ops" / "funnel.json")
    return out
