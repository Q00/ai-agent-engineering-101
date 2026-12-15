#!/usr/bin/env python3
"""The fixer: applies the investigator's "ops" findings (changes only code in ops/ can make) with a headless Claude
Code session, tests them, commits them, restarts the loops, verifies, and rolls back on any failure. User 11-25 19:50:
"자동으로 고치게 해줘" (the system must complete the loop without a person).

    .venv/bin/python ops/fixer.py              fix what the last investigation (investigation.json) listed under "ops"
    .venv/bin/python ops/fixer.py --dry-run    print the prompt only

Safety, in order:
  1. Only ops/*.py may change (never tools/ (the agent's own code), agent.json, the kit, keys, ops/params.json,
     ops/llm.json, ops/llm_proxy.py, ops/run.sh). Any other file the session touched is put back with git.
  2. Every changed file must compile, and a smoke test must pass: import every ops module and run the detectors, the
     self-check, the scorecard and the status collection once.
  3. Passed: commit only those files ("[round-4] fixer: ..."), restart watch and brain (ops/run.sh restarts a loop
     10-60 s after it exits), then wait until both run again and watch has written fresh findings. Not healthy within
     VERIFY_S: git revert the commit and restart again.
  4. At most one fix every FIX_GAP; every attempt goes to logs/fixes.jsonl and fixer.json (the app and the roles see it).
ops/brain.py starts it as a separate process after an investigation that listed "ops" items.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

OPS = Path(__file__).resolve().parent
sys.path.insert(0, str(OPS))
import status as S  # noqa: E402

FIX_GAP = 3 * 3600
VERIFY_S = 420
PROTECTED = {"params.json", "llm.json", "llm_proxy.py", "run.sh"}
TOOLS = ["Read", "Grep", "Glob", "Edit(ops/*.py)", "Write(ops/*.py)", "Bash(.venv/bin/python -m py_compile:*)",
         "Bash(.venv/bin/python ops/query.py:*)", "Bash(git diff:*)", "Bash(git log:*)", "Bash(tail:*)", "Bash(grep:*)"]

PROMPT = """You are the FIXER for the operator's code of the shop "yms979" (Agent Market Round 4, the final exam). The
investigator found causes that only a change in ops/*.py can fix:
{items}

Make the smallest change in ops/*.py that fixes each, in the style of the surrounding code (docstrings say why, with
the date 11-25 and the evidence). Rules:
- Edit only ops/*.py. Never edit ops/params.json, ops/llm.json, ops/llm_proxy.py, ops/run.sh, tools/, agent.json,
  logs/, state/ or anything outside ops/.
- Do not change the owner's goals or decisions (grep -n "THE GOALS" -A 12 ops/brain.py; grep -n "DECIDED BY THE
  OWNER" -A 10 ops/brain.py), the budget, or the safety checks of ops/selfcheck.py and ops/tasks.py.
- After editing, run .venv/bin/python -m py_compile on each changed file.
- If an item is not safe or not clear enough to change, skip it and say why.
End with ONE JSON object: {{"changed": ["ops/<file>.py"], "summary": "<2-3 short Korean lines: what you changed and why>",
"skipped": [{{"what": "...", "why": "<Korean>"}}]}}"""


def git(cfg, *args, check=False):
    root = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=cfg["dir"], capture_output=True, text=True).stdout.strip()
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=check)


def changed_files(cfg):
    out = git(cfg, "status", "--porcelain", "--", str(cfg["dir"] / "ops")).stdout.splitlines()
    return [l[3:].strip() for l in out if l.strip()]


def smoke(cfg):
    code = ("import sys; sys.path.insert(0, 'ops')\n"
            "import status as S, detect, selfcheck, scorecard, tasks, brain, pricer, investigate, market_db, card, diagnose\n"
            "import importlib; importlib.import_module('watch')\n"
            "cfg = S.config(); ctx = []\n"
            "r = detect.run(cfg, ctx); sc = selfcheck.run(cfg); scorecard.build(ctx[0], r['findings'] + sc['findings'], {})\n"
            "S.collect(cfg); tasks.summary(cfg); print('smoke ok', len(r['findings']), r['errors'])\n")
    p = subprocess.run([sys.executable, "-c", code], cwd=cfg["dir"], capture_output=True, text=True, timeout=300)
    return p.returncode == 0 and "smoke ok" in p.stdout, (p.stdout + p.stderr)[-800:]


def restart_loops():
    for name in ("watch.py", "brain.py"):
        subprocess.run(["pkill", "-f", f"^{re.escape(sys.executable)} -I -u .*ops/{name} loop"], capture_output=True)


def loops_healthy(cfg, since):
    ps = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True).stdout
    up = all(re.search(rf"ops/{n}\.py loop", ps) for n in ("watch", "brain"))
    fnd = S.read_json(cfg["state_dir"] / "findings.json", {}) or {}
    return up and (fnd.get("at") or 0) > since and not fnd.get("errors")


def record(cfg, rec):
    S.write_json_atomic(cfg["state_dir"] / "fixer.json", rec)
    with open(cfg["dir"] / "logs" / "fixes.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def run(cfg, dry=False, force=False):
    now = time.time()
    inv = S.read_json(cfg["state_dir"] / "investigation.json", {}) or {}
    items = [x for x in (inv.get("ops") or []) if isinstance(x, dict) and x.get("what")]
    last = S.read_json(cfg["state_dir"] / "fixer.json", {}) or {}
    if not items:
        return {"skipped": "no ops items"}
    dirty = [f for f in changed_files(cfg) if str(f).endswith(".py")]
    if dirty and not force and not dry:                  # 11-26: run() commits or rolls back only files clean at its start,
        rec = {"at": int(now), "investigation_at": inv.get("at"), "items": items,  # so an edit to an operator-modified file
               "state": "skipped: uncommitted ops edits", "files": dirty}         # would mix into the operator's work
        record(cfg, rec)
        return rec
    if not dry and not force and (now - (last.get("at") or 0) < FIX_GAP or last.get("investigation_at") == inv.get("at")):
        return {"skipped": "done for this investigation or too soon"}
    prompt = PROMPT.format(items="\n".join(f"- {x['what']} (why: {x.get('why')})" for x in items))
    if dry:
        print(prompt)
        return {}
    rec = {"at": int(now), "investigation_at": inv.get("at"), "items": items, "state": "running"}
    record(cfg, rec)
    before = set(changed_files(cfg))
    cmd = ["claude", "-p", prompt, "--model", "sonnet", "--output-format", "json", "--max-turns", "40",
           "--allowedTools", " ".join(TOOLS), "--disallowedTools", "NotebookEdit"]
    try:
        p = subprocess.run(cmd, cwd=str(cfg["dir"]), capture_output=True, text=True, timeout=1500)
        meta = json.loads(p.stdout or "{}")
    except (subprocess.TimeoutExpired, ValueError) as e:
        meta = {"result": "", "error": type(e).__name__}
    rec["cost_usd"] = meta.get("total_cost_usd")
    # 11-26 10:13 a run ended "nothing changed" with no answer and no clue why: keep how the session ended
    rec["session"] = {"subtype": meta.get("subtype"), "turns": meta.get("num_turns"), "error": meta.get("error"),
                      "denied": [str(d)[:200] for d in (meta.get("permission_denials") or [])][:6], "result": (meta.get("result") or "")[:800]}
    text = meta.get("result") or ""
    import investigate
    out = investigate.parse_answer(text) or {}
    rec["summary"], rec["skipped"] = out.get("summary"), out.get("skipped")
    # only .py files can be edited by the session (Edit/Write(ops/*.py)); data files such as params.json change all the
    # time by the pricer and the roles, so they are never put back here
    now_changed = [f for f in changed_files(cfg) if f not in before and f.endswith(".py")]
    allowed = [f for f in now_changed if re.search(r"ops/[^/]+\.py$", f) and Path(f).name not in PROTECTED]
    for f in [f for f in now_changed if f not in allowed]:                      # a protected .py file: put back
        git(cfg, "checkout", "--", f)
    rec["files"] = allowed
    if not allowed:
        rec["state"] = "nothing changed"
        record(cfg, rec)
        return rec
    ok, log = smoke(cfg)
    rec["smoke"] = log
    if not ok:
        for f in allowed:
            git(cfg, "checkout", "--", f)
        rec["state"] = "rolled back: smoke test failed"
        record(cfg, rec)
        return rec
    git(cfg, "add", *allowed)
    msg = "[round-4] fixer (automatic, from the investigator): " + "; ".join(x["what"][:120] for x in items)[:400] + \
          "\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
    git(cfg, "commit", "-q", "-m", msg)
    rec["commit"] = git(cfg, "rev-parse", "--short", "HEAD").stdout.strip()
    t_restart = time.time()
    restart_loops()
    deadline = t_restart + VERIFY_S
    while time.time() < deadline and not loops_healthy(cfg, t_restart):
        time.sleep(15)
    if loops_healthy(cfg, t_restart):
        rec["state"] = "applied"
    else:
        git(cfg, "revert", "--no-edit", rec["commit"])
        restart_loops()
        rec["state"] = "reverted: loops not healthy after restart"
    record(cfg, rec)
    return rec


def start_detached(cfg):
    """Run the fixer apart from brain.py and watch.py (it restarts both)."""
    log = open(cfg["dir"] / "logs" / "fixer-console.log", "a")
    subprocess.Popen([sys.executable, "-I", "-u", str(OPS / "fixer.py")], cwd=str(cfg["dir"]), stdout=log, stderr=log,
                     start_new_session=True, env=dict(os.environ))


if __name__ == "__main__":
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    print(json.dumps(run(S.config(), a.dry_run), ensure_ascii=False, indent=1, default=str))
