#!/usr/bin/env python3
"""One line in hq/changes.jsonl for a change a person made (owner, or the diagnosis session through the owner).

    python log_change.py --dir <round-4 dir> --source owner|diagnosis --kind policy|tool|hq_code --what "..." [--ref "..."] [--ts N]

Until 11-27 the change log held only what consult.py proposed; 24 HQ installs and three policy versions in a day were
nowhere in it, so the consultant proposed against a strategy that had changed and the report could not tell automatic
from human. The event is 'human', not 'applied': apply.py measures and reverts only its own.
"""
import argparse, json, time
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--dir", required=True); ap.add_argument("--source", required=True, choices=["owner", "diagnosis"])
ap.add_argument("--kind", required=True, choices=["policy", "tool", "hq_code"]); ap.add_argument("--what", required=True)
ap.add_argument("--ref", default=""); ap.add_argument("--ts", type=int, default=0)
# 13주차 5): how the change is judged, required (the metric, its value in the three hours before, success, stop, verdict time)
for k in ("--metric", "--baseline", "--success", "--stop", "--verdict-at"): ap.add_argument(k, required=True)
a = ap.parse_args()
ts = a.ts or int(time.time())
e = {"ts": ts, "at": time.strftime("%m-%d %H:%M", time.gmtime(ts + 9 * 3600)), "id": f"human-{ts}-{abs(hash(a.what)) % 1000}", "event": "human",
     "source": a.source, "kind": a.kind, "what": a.what[:240], "ref": a.ref[:120],
     "judge": {"metric": a.metric, "baseline": a.baseline, "success": a.success, "stop": a.stop, "verdict_at": a.verdict_at}}
with (Path(a.dir) / "hq" / "changes.jsonl").open("a", encoding="utf-8") as f:
    f.write(json.dumps(e, ensure_ascii=False) + "\n")
print(e["id"], e["at"], e["source"], e["kind"])
