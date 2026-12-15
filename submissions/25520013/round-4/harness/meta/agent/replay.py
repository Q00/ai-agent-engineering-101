#!/usr/bin/env python3
"""Replays the judgment step of an old cycle on its saved ctx, with today's digest, brief and prompt.

  /usr/bin/python3 replay.py runs/20261202-1613 [name] [--judge fake:<file.json>]
  /usr/bin/python3 replay.py runs/20261202-1613 name --recompare     (no model call: rebuild compare.md only)

It answers one question: what does a change to the digest or the prompt do to the cost of a cycle and to the
diagnosis? Output goes to replays/<old run>-<name>/: the ctx copy with the new digest, the prompt, the model's
diagnosis and proposal, decision.json and compare.md (old and new side by side).

A judgment replay is not a cycle. It writes nothing outside replays/: no line in decisions.jsonl (so it never counts
toward the dry period), no latest.md, no lessons. It does not read the shop folder and never calls deploy.py.
The model call itself is the same as in a cycle: same preflight, same double jail, same limits on the answer.
The deployment check below separately replays tool calls offline, without a model or deploy.py.
"""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cycle
import policy_store  # noqa: E402
import digest  # noqa: E402
import jail  # noqa: E402
import judge  # noqa: E402
import limits  # noqa: E402
import scoring  # noqa: E402

A, STATE = cycle.A, cycle.STATE
MAX_TOOL_CASES = 4
MAX_HISTORY_RUNS = 3
WINDOW_TIMES = re.compile(r'"(opens_at|closes_at)"\s*:\s*(\d+(?:\.\d+)?)')
FORGE_RESULT = "@@forge-result@@ "
REPLAY_PERMISSIONS = "@@replay-permissions@@ "
FROZEN_FORGE_RUNNER = """
import runpy
import sys
import time

clock = float(sys.argv.pop(1))
strftime = time.strftime
time.time = lambda: clock
time.time_ns = lambda: int(clock * 1_000_000_000)
time.strftime = lambda fmt, value=None: strftime(fmt, time.localtime(clock) if value is None else value)

def sleep(seconds):
    global clock
    clock += seconds

def trace(frame, event, args):
    global denied
    if event == "call":
        frame.f_trace_lines = False
    elif event == "exception" and isinstance(args[1], PermissionError):
        denied = True
    return trace

time.sleep = sleep
denied = False
sys.argv.pop(0)
sys.settrace(trace)
runpy.run_path(sys.argv[0], run_name="__main__")
sys.settrace(None)
print("@@replay-permissions@@ " + str(int(denied)))
"""


def recorded_cases(state, run, tools):
    """Read past call fixtures and reconstruct plan inputs from the shop's saved call timeline."""
    cases = {tool: [] for tool in tools}
    history = os.path.join(state, "runs")
    if not os.path.isdir(history):
        return cases
    archives = sorted(
        (entry.name for entry in os.scandir(history) if entry.is_dir()
         and entry.name < os.path.basename(run)
         and os.path.isfile(f"{entry.path}/ctx/logs/react_3h.jsonl")),
        reverse=True,
    )[:MAX_HISTORY_RUNS]
    for name in archives:
        ctx = f"{history}/{name}/ctx"
        rows = cycle.jl(f"{ctx}/logs/react_3h.jsonl", 4000)
        rows = [r for r in rows if isinstance(r, dict) and type(r.get("ts")) in (int, float)
                and isinstance(r.get("action"), str) and isinstance(r.get("args"), dict)
                and isinstance(r.get("observation"), str)]
        for row in reversed(rows):
            tool, args = row["action"], row["args"]
            if tool in cases and isinstance(args.get("fixture"), dict):
                cases[tool].append((name, row["ts"], "recorded fixture", args))
        if "plan" in cases:
            cases["plan"].extend(plan_cases(name, ctx, rows))
    for tool, samples in cases.items():
        by_call = {}
        for sample in sorted(samples, key=lambda sample: sample[1], reverse=True):
            # Consecutive saved contexts can contain the same historical call.
            by_call.setdefault(sample[1], sample)
        cases[tool] = list(by_call.values())[:MAX_TOOL_CASES]
    return cases


def plan_cases(name, ctx, rows):
    """Reconstruct open and closed window cases using observed calls and supply timestamps."""
    tools_path = f"{ctx}/tools"
    if not os.path.isdir(tools_path):
        return []
    tools = sorted(entry.name for entry in os.scandir(tools_path) if entry.is_dir())
    windows = set()
    for row in rows:
        if row["action"] in ("restock", "restock_status"):
            times = {key: float(value) for key, value in WINDOW_TIMES.findall(row["observation"])}
            if times.keys() == {"opens_at", "closes_at"}:
                windows.add((times["opens_at"], times["closes_at"]))
    windows = sorted(windows)
    activity = {
        "refund_check.json": "refund_check",
        "refunds_done.json": "refund",
        "regulars.json": "customer_book",
        "forecast.json": "regular_model",
        "policy.json": "policy",
        "forum_mentions.json": "forum_watch",
    }
    last, samples = {}, {}
    for row in rows:
        tool, now = row["action"], row["ts"]
        if not re.match(r'^\{"ok":\s*true\b', row["observation"]):
            continue
        if tool == "plan" and "fixture" not in row["args"]:
            window = next(((start, end) for start, end in windows if end > now), None)
            if window and window[0] - 1800 <= now:
                start, end = window
                opened = start <= now
                fixture = {
                    "now": now,
                    "tools": tools,
                    "restock": {"open": opened, "opens_at": start, "closes_at": end},
                    "age": {file: now - last[action] for file, action in activity.items() if action in last},
                    "forum": {"last": last.get("forum_post", 0)},
                }
                samples[opened] = (name, now, "reconstructed plan inputs", {**row["args"], "fixture": fixture})
        last[tool] = now
    return list(samples.values())


def run_tool_case(path, ts, args):
    """Run the forge call with the historical clock and fixture in a read-only, no-network jail."""
    request = {
        "args": {**args, "dry": True},
        "root": path,
        "market": "https://market.ourolabs.ai",
        "name": "lee-sungsoo",
        "tokens": {"shop": "replay-only"},
        "entities": ["shop"],
    }
    command = jail.bwrap(ro=[path, jail.VENV, jail.RUNNER], cwd=path) + [
        jail.VENV + "/bin/python", "-P", "-s", "-B", "-c", FROZEN_FORGE_RUNNER,
        str(ts), jail.RUNNER, path, "call",
    ]
    result = subprocess.run(
        command, input=json.dumps(request), capture_output=True, text=True, timeout=15,
        env={"PATH": jail.PATH, "HOME": jail.HOME, "TZ": "Asia/Seoul", "PYTHONHASHSEED": "0"},
    )
    lines = result.stdout.splitlines()
    forge = next((line[len(FORGE_RESULT):] for line in reversed(lines) if line.startswith(FORGE_RESULT)), None)
    permissions = next((line[len(REPLAY_PERMISSIONS):] for line in reversed(lines)
                        if line.startswith(REPLAY_PERMISSIONS)), None)
    if result.returncode or forge is None or permissions not in ("0", "1"):
        raise RuntimeError(f"no valid replay result (exit {result.returncode})")
    if permissions == "1":
        raise PermissionError("the tool attempted an operation denied by the replay")
    record = json.loads(forge)
    if not record.get("ok") or "result" not in record:
        raise RuntimeError("the tool failed on the replay input")
    return json.dumps(record["result"], ensure_ascii=False, sort_keys=True, allow_nan=False)


def autonomous_plan_output(args, output):
    fixture = args["fixture"]
    observed = json.loads(output)
    supply = fixture.get("restock") or {}
    try:
        opens_at, supply_open = int(supply["opens_at"]), bool(supply["open"])
    except (KeyError, ValueError, TypeError):
        opens_at, supply_open = None, None
    paid = {r.get("id") for r in fixture.get("refunds_done", [])}
    pending = sum(r.get("id") not in paid for r in fixture.get("refunds_approved", []))
    required = (["restock"] if supply_open is not False else []) + ["refund_check"]
    if pending:
        required.append("refund")
    required.append("book_check")
    score = {k: fixture.get("score", {}).get(k) for k in ("rank", "cash", "ts")}
    return (isinstance(observed, dict) and observed.get("due") == required
            and observed.get("score") == score and observed.get("supply_open") is supply_open
            and observed.get("opens_at") == opens_at and observed.get("refund_pending") == pending)


def deployment_check(run, state, live_goal, new_goal, code=None, *, autonomous_plan=False, wrapped_results=False):
    """Compare the existing and proposed blocks on identical recorded inputs."""
    old, new = code if code is not None else (limits.blocks(live_goal), limits.blocks(new_goal))
    changed = sorted(tool for tool in old.keys() | new.keys() if old.get(tool) != new.get(tool))
    if not changed:
        return {"status": "skipped", "reason": "no tool block changed", "tools": {}}, []

    results, violations = {}, []
    cases = recorded_cases(state, run, changed)
    for tool in changed:
        if tool not in old or tool not in new:
            results[tool] = {"status": "skipped", "reason": "no old or new block to compare"}
            continue
        if not cases[tool]:
            results[tool] = {"status": "skipped", "reason": "no replayable historical input"}
            continue

        paths = []
        for variant, blocks in (("live", old), ("candidate", new)):
            path = f"{run}/tool_replay/{tool}/{variant}"
            logic = blocks[tool]["logic"]
            if variant == "candidate" and wrapped_results:
                logic += "\nrun = run.native\n"
            cycle.put(path + "/logic.py", logic)
            os.makedirs(path + "/data", exist_ok=True)
            policy_store.seed(Path(path, "data", "policy.json"))
            cycle.put(path + "/permission.yml", "permission:\n  network: []\n  write: []\n")
            paths.append(path)
        samples = []
        for archive, ts, source, args in cases[tool]:
            sample = {"run": archive, "ts": ts, "source": source, "different": False, "violations": []}
            outputs = []
            for variant, path in zip(("live", "candidate"), paths):
                try:
                    outputs.append(run_tool_case(path, ts, args))
                except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
                    detail = str(exc) if not isinstance(exc, subprocess.TimeoutExpired) else "exceeded 15 s"
                    sample["violations"].append(f"{variant}: {type(exc).__name__}: {detail[:160]}")
            if len(outputs) == 2:
                if autonomous_plan and tool == "plan":
                    sample["contract"] = "required tasks, score and supply window"
                    sample["different"] = not autonomous_plan_output(args, outputs[1])
                else:
                    sample["different"] = outputs[0] != outputs[1]
            samples.append(sample)
        differences = sum(sample["different"] for sample in samples)
        failures = sum(len(sample["violations"]) for sample in samples)
        results[tool] = {
            "status": "failed" if differences or failures else "passed",
            "differences": differences, "violations": failures, "cases": samples,
        }
        if differences or failures:
            violations.append(("replay", f"{tool}: {differences} output differences, {failures} replay violations"))
    status = "skipped"
    if violations:
        status = "failed"
    elif any(result["status"] == "passed" for result in results.values()):
        status = "passed"
    return {"status": status, "tools": results}, violations


def call_seconds(run):
    """Wall time of the judgment step: the prompt is written just before it, the proposal at its end."""
    try:
        return int(os.path.getmtime(run + "/out/proposal.json") - os.path.getmtime(run + "/prompt.txt"))
    except OSError:
        return None


def key_numbers(c):
    """Numbers a diagnosis of this ctx should carry, as (label, accepted spellings)."""
    m, sc = digest.rd(c + "/measure.json", {}) or {}, digest.rd(c + "/scorecard.json", {}) or {}
    w = m.get("watchdog") or {}
    first, last = w.get("first") or {}, w.get("last") or {}
    win, prev = sc.get("window") or {}, sc.get("previous") or {}
    num = lambda x: [] if x is None else [f"{abs(int(x)):,}", str(abs(int(x)))]
    per = lambda x: [] if x is None else [f"{abs(100 * x):.2f}", f"{abs(100 * x):.1f}"]
    rs = (m.get("tools") or {}).get("restock") or {}
    rf = m.get("refunds") or {}
    out = [
        ("rank now", [f"{last.get('rank')}/{last.get('n')}", f"{last.get('rank')}위/{last.get('n')}"]),
        ("rank 3 h ago", [f"{first.get('rank')}/{last.get('n')}", f"{first.get('rank')}위"]),
        ("cash now", num(last.get("cash"))),
        ("cash 3 h ago", num(first.get("cash"))),
        ("cash change", num((last.get("cash") or 0) - (first.get("cash") or 0))),
        ("stock at cost now", num(last.get("stock_cost"))),
        ("share now (%)", per(win.get("share"))),
        ("share before (%)", per(prev.get("share"))),
        ("SE of the share change (%)", per(sc.get("share_change_se"))),
        ("z of the share change", [] if sc.get("share_change_z") is None else [f"{abs(sc['share_change_z']):.2f}"]),
        (
            "our/market sales now",
            [f"{win.get('our_sales')}/{win.get('market_sales')}", (f"{win.get('our_sales')}건", f"{win.get('market_sales')}건")],
        ),
        ("spent on buys now", num((win.get("our_buys") or {}).get("total"))),
        ("restock fails/calls", [f"{rs.get('fails')}/{rs.get('calls')}", f"{rs.get('calls')}회 중 {rs.get('fails')}"]),
        ("refunds approved = paid", [f"승인 {rf.get('approved')}", f"{rf.get('approved')}건"]),
        ("deploys in 24 h", [f"{m.get('deploys_24h')}회"]),
    ]
    return [(a, [x for x in b if x and "None" not in str(x)]) for a, b in out]


def decide(run, p, now):
    """The program's verdict on the proposal, from the state saved in ctx (supply window taken as closed)."""
    c = run + "/ctx"
    m = digest.rd(c + "/measure.json", {}) or {}
    live = dict(digest.rd(c + "/agent_fields.json", {}) or {}, goal=digest.text(c + "/goal.txt"))
    queue = digest.rd(c + "/queue.json", {"entries": [], "deny": []}) or {}
    deploys = (digest.rd(c + "/check.json", {}) or {}).get("deploys") or []
    drafts = {}
    for e in queue.get("entries", []):
        g = digest.text(f"{c}/queue/{e.get('version')}.goal.txt")
        if g:
            drafts[e["version"]] = dict(live, goal=g)
    new_goal = digest.text(run + "/out/goal.new.txt") or None
    loaded = sorted(x for x in os.listdir(c + "/tools") if os.path.isdir(f"{c}/tools/{x}")) if os.path.isdir(c + "/tools") else []
    taken = {e.get("version") for e in queue.get("entries", [])} | set(queue.get("deny") or [])
    return cycle.decide(
        p, new_goal, live, queue, drafts, deploys, now, digest.CLOSED, m.get("tools") or {}, loaded, [], {}, taken
    )


def handled(run, p, now):
    """What the program records next to the verdict: owner items by kind, the loop's own tasks, the decision record
    with its gaps, and the flags the answer left without a next action. An answer in the old format (owner items as
    plain sentences, no record) is shown as it was: nothing in it is classified."""
    c = run + "/ctx"
    m, sc = digest.rd(c + "/measure.json", {}) or {}, digest.rd(c + "/scorecard.json", {}) or {}
    asked = p.get("needs_owner") or []
    old_format = bool(asked) and not any(isinstance(x, dict) for x in asked) or "own_tasks" not in p
    kept, moved = scoring.split_owner(asked)
    tasks = scoring.own_tasks(p.get("own_tasks"), [] if old_format else moved)
    rec, gaps = scoring.record(p, scoring.metrics(m, sc), now)
    fl = digest.flags(c, m, sc)
    out = run + "/out"
    return {
        "old_format": old_format,
        "asked": len(asked),
        "owner": kept,
        "kinds": {k: sum(1 for x in kept if x["kind"] == k) for k in scoring.OWNER_KINDS},
        "moved": 0 if old_format else len(moved),
        "tasks": tasks,
        "record": rec,
        "gaps": gaps,
        "flags": fl,
        "unanswered": [x.split(":")[0] for x in scoring.unanswered(fl, p)],
        "drafts": sorted(f for f in (os.listdir(out) if os.path.isdir(out) else []) if f.startswith("draft.")),
    }


def side(run, now):
    p = digest.rd(run + "/out/proposal.json", None)
    diag = digest.text(run + "/out/diagnosis.md")
    d = decide(run, p, now) if p else None
    return {
        "run": os.path.relpath(run, STATE),
        "usage": judge.usage(run, call_seconds(run)),
        "prompt_chars": len(digest.text(run + "/prompt.txt")),
        "diagnosis_chars": len(diag),
        "sections": [h for h in ("## 성적", "## 원인 후보", "## 도구 감사", "## 다음 목표") if h in diag],
        "proposal": p,
        "verdict": d and {k: d[k] for k in ("action", "version", "tools", "violations")},
        "handled": handled(run, p, now) if p else None,
        "diag": diag,
    }


def compare(old, new, keys):
    u = lambda s, k: (s["usage"] or {}).get(k)
    unc = lambda s: None if u(s, "input") is None else u(s, "input") - (u(s, "cached") or 0)
    ratio = lambda a, b: "" if not a or b is None else f"{100 * (b - a) / a:+.0f}%"
    rows = [
        ("input tokens", u(old, "input"), u(new, "input")),
        ("cached input tokens", u(old, "cached"), u(new, "cached")),
        ("uncached input tokens", unc(old), unc(new)),
        ("output tokens", u(old, "output"), u(new, "output")),
        ("commands", u(old, "commands"), u(new, "commands")),
        ("chars returned by commands", u(old, "command_output_chars"), u(new, "command_output_chars")),
        ("seconds (prompt written -> answer)", u(old, "seconds"), u(new, "seconds")),
        ("prompt chars", old["prompt_chars"], new["prompt_chars"]),
        ("diagnosis chars", old["diagnosis_chars"], new["diagnosis_chars"]),
    ]
    o = [
        f"# Replay: {old['run']} (old) vs {new['run']} (new), same ctx",
        "",
        "| | old | new | change |",
        "|---|---|---|---|",
    ]
    o += [f"| {a} | {digest.n(b)} | {digest.n(c)} | {ratio(b, c)} |" for a, b, c in rows]
    pa = lambda s: (s["proposal"] or {}).get("action")
    o += [
        "",
        "## Verdict",
        "",
        "| | old | new |",
        "|---|---|---|",
        f"| model's action | {pa(old)} {(old['proposal'] or {}).get('version') or ''} | {pa(new)} {(new['proposal'] or {}).get('version') or ''} |",
        f"| program's verdict | {old['verdict']} | {new['verdict']} |",
        f"| diagnosis sections | {len(old['sections'])}/4 | {len(new['sections'])}/4 |",
        "",
        f"Same action: **{'yes' if pa(old) == pa(new) and (old['proposal'] or {}).get('version') == (new['proposal'] or {}).get('version') else 'NO'}**",
        "",
        "## Who handles what, and the decision record",
        "",
        "| | old | new |",
        "|---|---|---|",
    ]
    h = lambda s: s["handled"] or {}
    chk = lambda s: (h(s).get("record") or {}).get("check") or {}
    exp = lambda s: (h(s).get("record") or {}).get("expected") or {}
    o += [
        f"| items the answer sent to the owner | {h(old).get('asked')} | {h(new).get('asked')} |",
        f"| of them money / irreversible / blocked | {'not classified' if h(old).get('old_format') else h(old).get('kinds')} | {'not classified' if h(new).get('old_format') else h(new).get('kinds')} |",
        f"| moved to the loop's own tasks by code | {h(old).get('moved')} | {h(new).get('moved')} |",
        f"| own tasks done in the cycle / carried to the next | {sum(1 for x in h(old).get('tasks') or [] if x['when'] == 'done')} / {sum(1 for x in h(old).get('tasks') or [] if x['when'] != 'done')} | {sum(1 for x in h(new).get('tasks') or [] if x['when'] == 'done')} / {sum(1 for x in h(new).get('tasks') or [] if x['when'] != 'done')} |",
        f"| drafts written under out/ | {h(old).get('drafts') or 'none'} | {h(new).get('drafts') or 'none'} |",
        f"| flags found by code (same ctx) / left without a next action | {len(h(old).get('flags') or [])} / {h(old).get('unanswered')} | {len(h(new).get('flags') or [])} / {h(new).get('unanswered')} |",
        f"| alternatives with a reason | {len((h(old).get('record') or {}).get('alternatives') or [])} | {len((h(new).get('record') or {}).get('alternatives') or [])} |",
        f"| expected effect | {exp(old).get('metric')} {exp(old).get('from')} -> {exp(old).get('to')} in {exp(old).get('within_hours')} h | {exp(new).get('metric')} {exp(new).get('from')} -> {exp(new).get('to')} in {exp(new).get('within_hours')} h |",
        f"| check | {chk(old).get('metric')} {chk(old).get('op')} {chk(old).get('value')} after {chk(old).get('after_hours')} h (now {chk(old).get('baseline')}) | {chk(new).get('metric')} {chk(new).get('op')} {chk(new).get('value')} after {chk(new).get('after_hours')} h (now {chk(new).get('baseline')}) |",
        f"| confidence | {(h(old).get('record') or {}).get('confidence')} | {(h(new).get('record') or {}).get('confidence')} |",
        f"| record gaps | {len(h(old).get('gaps') or [])} | {h(new).get('gaps') or 'none'} |",
        "",
        "Flags in this ctx: " + ("; ".join(h(new).get("flags") or []) or "none"),
        "",
        "## Key numbers in the diagnosis",
        "",
        "| number | expected | old | new |",
        "|---|---|---|---|",
    ]
    body = lambda s: s["diag"] + json.dumps(s["proposal"], ensure_ascii=False)
    # a spelling is one string, or a tuple of strings that must all be there ("63건" and "355건")
    has = lambda s, alts: "yes" if any(all(y in body(s) for y in ([x] if isinstance(x, str) else x)) for x in alts) else "no"
    for label, alts in keys:
        if alts:
            o.append(f"| {label} | {alts[0] if isinstance(alts[0], str) else ' and '.join(alts[0])} | {has(old, alts)} | {has(new, alts)} |")
    def line(y):
        if isinstance(y, dict) and "item" in y:
            return f"[{y.get('kind')}] {y.get('item')} (basis: {y.get('basis')})"
        if isinstance(y, dict) and "task" in y:
            return f"[{y.get('when')}] {y.get('task')}" + (f" -> {y.get('result')}" if y.get("result") else "")
        if isinstance(y, dict) and "option" in y:
            return f"{y.get('option')} / why not: {y.get('why_not')}"
        return str(y)

    for title, k in (
        ("Reason", "reason"),
        ("Summary", "summary"),
        ("Alternatives weighed", "alternatives"),
        ("Expected effect", "expected"),
        ("Check", "check"),
        ("Asked the owner", "needs_owner"),
        ("Own tasks", "own_tasks"),
        ("Later candidates", "next_candidates"),
        ("Lessons", "lessons"),
    ):
        o += ["", f"## {title}", ""]
        for name, s in (("old", old), ("new", new)):
            x = (s["proposal"] or {}).get(k)
            if k in ("expected", "check") and isinstance(x, dict):
                x = x.get("text")
            o += [f"**{name}**", ""] + ["- " + line(y) for y in (x if isinstance(x, list) else [x])] + [""]
    return "\n".join(o) + "\n"


def queue_check(new):
    """The program's own check of every draft in the replay's queue: content limits of a queue draft against the
    live goal and against the goal the entry names as its base, and the changed tools' tests in the jail."""
    c = new + "/ctx"
    live = dict(digest.rd(c + "/agent_fields.json", {}) or {}, goal=digest.text(c + "/goal.txt"))
    entries = (digest.rd(c + "/queue.json", {}) or {}).get("entries", [])
    goals = {e["version"]: digest.text(f"{c}/queue/{e['version']}.goal.txt") for e in entries}
    named = dict({cycle.sha(live["goal"]): "live"}, **{cycle.sha(g): v for v, g in goals.items() if g})
    codes = lambda a, b: sorted({k for k, _ in limits.check_content(dict(live, goal=a), dict(live, goal=b), False)})
    out = {}
    for e in entries:
        ver, g = e["version"], goals.get(e["version"])
        if not g:
            continue
        base = next((b for b in e.get("bases") or [] if b in named), None)
        base_goal = live["goal"] if named.get(base) == "live" else goals.get(named.get(base))
        res, _ = cycle.block_tests(new, live["goal"], g, tag=".queue." + ver)
        out[ver] = {
            "chars": len(g),
            "sha256": cycle.sha(g),
            "stand_in_kits": limits.stand_in_kits(g)[0],
            "limits_vs_live": codes(live["goal"], g),
            "base": named.get(base),
            "limits_vs_base": codes(base_goal, g) if base_goal else None,
            "tests": {t: bool(r.get("pass")) for t, r in res.items()},
            "test_errors": {t: (r.get("error") or "")[:160] for t, r in res.items() if not r.get("pass")},
        }
    return out


def main():
    arg = [a for a in sys.argv[1:]]
    fake = None
    if "--judge" in arg:
        i = arg.index("--judge")
        fake = arg[i + 1][5:]
        del arg[i : i + 2]
    own = None  # --own-drafts <folder>: replay as the cycle AFTER the model wrote corrected drafts (draft.<version>.goal.txt there)
    if "--own-drafts" in arg:
        i = arg.index("--own-drafts")
        own = os.path.abspath(arg[i + 1] if os.path.isabs(arg[i + 1]) or os.path.isdir(arg[i + 1]) else STATE + "/" + arg[i + 1])
        del arg[i : i + 2]
    again = "--recompare" in arg
    queue_now = "--queue-now" in arg  # replay with today's queue.json and drafts/ in place of the old cycle's copies
    arg = [a for a in arg if a not in ("--recompare", "--queue-now")]
    old = os.path.abspath(arg[0] if os.path.isabs(arg[0]) or os.path.isdir(arg[0]) else STATE + "/" + arg[0])
    name = arg[1] if len(arg) > 1 else time.strftime("%m%d-%H%M")
    new = f"{STATE}/replays/{os.path.basename(old)}-{name}"
    m = digest.rd(old + "/ctx/measure.json", None)
    if not m:
        sys.exit(f"{old}/ctx/measure.json not found")
    now = m["ts"]
    if again:
        if not os.path.isfile(new + "/out/proposal.json"):
            sys.exit(f"{new} has no answer to compare")
        return report(old, new, now, len(digest.text(new + "/ctx/digest.md")))
    if os.path.exists(new):
        sys.exit(f"{new} exists; give another name")
    os.makedirs(new + "/out")
    shutil.copytree(old + "/ctx", new + "/ctx")
    for x in ("knowledge", "reference", "kit", "digest.md"):  # replaced by today's versions
        p = f"{new}/ctx/{x}"
        shutil.rmtree(p) if os.path.isdir(p) else os.path.exists(p) and os.remove(p)
    shutil.copytree(A + "/knowledge", new + "/ctx/reference")
    os.makedirs(new + "/ctx/kit")
    for f in ("limits.py", "blocktest.py", "precheck.py"):
        shutil.copy(f"{A}/{f}", f"{new}/ctx/kit/{f}")
    cycle.wr(new + "/ctx/kit/env.json", cycle.KIT_ENV)
    shutil.copy(A + "/schema.json", new + "/schema.json")
    if queue_now:
        q, live_goal = cycle.rd(STATE + "/queue.json", {"entries": [], "deny": []}), digest.text(new + "/ctx/goal.txt")
        shutil.rmtree(new + "/ctx/queue", ignore_errors=True)
        cycle.wr(new + "/ctx/queue.json", q)
        for e in q.get("entries", []):
            d = cycle.rd(f"{STATE}/{e['draft']}", None) if e.get("draft") else None
            if d:
                cycle.put(f"{new}/ctx/queue/{e['version']}.goal.txt", d["goal"])
                cycle.put(f"{new}/ctx/queue/{e['version']}.diff", cycle.goal_diff(live_goal, d["goal"]))
        cycle.wr(new + "/queue_check.json", queue_check(new))
    if own:
        kept = {}
        for g in sorted(os.listdir(own)):
            if g.startswith("draft.") and g.endswith(".goal.txt"):
                ver, text = g[6:-9], digest.text(f"{own}/{g}")
                cycle.put(f"{new}/ctx/history/own.draft.{ver}.goal.txt", text)
                kept[ver] = {"run": os.path.basename(os.path.dirname(own)), "chars": len(text), "file": f"history/own.draft.{ver}.goal.txt", "queue_copy_changed": False}
                try:  # the program's own check of the draft, as a cycle does when it keeps one
                    live = dict(digest.rd(new + "/ctx/agent_fields.json", {}) or {}, goal=digest.text(new + "/ctx/goal.txt"))
                    res, _ = cycle.block_tests(new, live["goal"], text, tag="." + ver)
                    kept[ver]["checked"] = {"limits": sorted({c for c, _ in limits.check_content(live, dict(live, goal=text), False)}), "tests": {t: bool(r.get("pass")) for t, r in res.items()}, "tests_ran": bool(res)}
                except Exception as e:
                    kept[ver]["checked"] = {"error": str(e)[:160]}
        cycle.wr(new + "/ctx/history/own_drafts.json", kept)
    queue = digest.rd(new + "/ctx/queue.json", {}) or {}
    taken = {e.get("version") for e in queue.get("entries", [])} | set(queue.get("deny") or [])
    prompt, dg = cycle.make_prompt(new, now, "dry", [], None, taken)
    cycle.put(new + "/prompt.txt", prompt)
    p, error = judge.run_fake(new, fake) if fake else judge.run_codex(new, prompt)
    if p is None:
        cycle.put(new + "/error.txt", error)
        sys.exit("the judgment step failed: " + error)
    return report(old, new, now, len(dg))


def report(old, new, now, digest_chars):
    o, nw = side(old, now), side(new, now)
    text = compare(o, nw, key_numbers(new + "/ctx"))
    qc = digest.rd(new + "/queue_check.json", None)
    if qc is not None:
        text += "\n## Queue drafts of today, checked by the program (limits as a queue draft, tool tests in the jail)\n\n"
        text += "| version | chars | sha256 | stand-in kits in tests | limits broken vs live | base | limits broken vs base | tool tests |\n|---|---|---|---|---|---|---|---|\n"
        for ver, x in qc.items():
            tests = ", ".join(f"{t} {'pass' if ok else 'FAIL'}" for t, ok in sorted(x["tests"].items())) or "did not run"
            text += f"| {ver} | {x['chars']:,} | {x['sha256'][:12]} | {x['stand_in_kits']} | {', '.join(x['limits_vs_live']) or 'none'} | {x['base'] or 'not in this ctx'} | {'-' if x['limits_vs_base'] is None else ', '.join(x['limits_vs_base']) or 'none'} | {tests} |\n"
    cycle.put(new + "/compare.md", text)
    cycle.wr(new + "/decision.json", {"replay_of": o["run"], "ts": now, "digest_chars": digest_chars, "old": {k: v for k, v in o.items() if k != "diag"}, "new": {k: v for k, v in nw.items() if k != "diag"}})
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
