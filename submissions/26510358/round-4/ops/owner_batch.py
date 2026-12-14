#!/usr/bin/env python3
"""Owner change batches (12-02 16:50, change control rule 4): goal and harness changes land in two batches a day
(about 11:00 and 23:00 KST), not one by one. Run this right after a batch is committed and the desk/shim restarted:

    python ops/owner_batch.py "what the batch changes, one line"

It appends to ops/change_log.jsonl: time, the owner-side commits since the last batch, and the scenario summary now
(ops/scenario_check.json) next to the one recorded at the last batch, so each batch shows what it moved.
Run with --check to print how long since the last batch and the commits waiting for the next one.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
LOG = R / "ops" / "change_log.jsonl"
OWNER_PATHS = ["agent.json", "ops/harness_check.py", "ops/scenario_check.py", "ops/change_control.py",
               "ops/customer_scenarios.py", "ops/pack_scenarios.py", "ops/visit_outcomes.py", "ops/scenarios.md",
               "ops/hermes_loop.py", "ops/llm_shim.py", "ops/goal_patches.json", "ops/task_priority.json",
               "ops/shelf_probe.py", "ops/owner_desk.py", "ops/buyer_profiles.py", "ops/pack_demand.py",
               "ops/followup_scenarios.py", "ops/checkout_trace.py", "kit/agent_kit.py"]


def last():
    try:
        return json.loads(LOG.read_text(encoding="utf-8").splitlines()[-1])
    except (OSError, IndexError, ValueError):
        return {}


def commits(since):
    out = subprocess.run(["git", "log", f"--since=@{int(since)}", "--format=%h %s", "--", *OWNER_PATHS],
                         cwd=R, capture_output=True, text=True).stdout.splitlines()
    return [l for l in out if "agent records" not in l]


def summary():
    try:
        d = json.loads((R / "ops" / "scenario_check.json").read_text(encoding="utf-8"))
        return {"at": d.get("at"), **d.get("summary", {}),
                "fail": sorted(r["id"] for r in d.get("results", []) if r.get("status") == "fail")}
    except (OSError, ValueError):
        return {}


if __name__ == "__main__":
    prev = last()
    since = prev.get("ts", time.time() - 86400)
    if "--check" in sys.argv:
        print(f"last batch {time.strftime('%m-%d %H:%M', time.localtime(since))} ({(time.time() - since) / 3600:.1f} h ago)")
        print("\n".join(commits(since)) or "(no owner commits waiting)")
        sys.exit(0)
    now = time.time()
    rec = {"ts": now, "at": time.strftime("%Y-%m-%d %H:%M", time.localtime(now)), "what": " ".join(sys.argv[1:])[:300],
           "commits": commits(since), "scenarios_before": prev.get("scenarios_after"), "scenarios_after": summary()}
    with LOG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(json.dumps(rec, ensure_ascii=False, indent=1))
