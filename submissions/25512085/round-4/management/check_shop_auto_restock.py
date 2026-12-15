"""Read auto-run evidence for a specific wall-clock window; do not purchase."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

KST = timezone(timedelta(hours=9))


def check(project, start):
    events = []
    with (project / "logs/react.jsonl").open("rb") as stream:
        for line in stream:
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if isinstance(entry, dict) and entry.get("action") == "supply_batch_auto":
                result = entry.get("observation")
                if isinstance(result, dict) and result.get("window") == start:
                    events.append({"result": result, "at": datetime.fromtimestamp(entry["ts"], KST).isoformat()})
    claim = (project / ".kit/auto-restock" / f"{start}.json").exists()
    logged = sum(f'"window":{start},' in line and "[auto-restock]" in line
                 for line in (project / "logs/agent-kit.log").read_text(encoding="utf-8", errors="replace").splitlines())
    print(json.dumps(dict(window=datetime.fromtimestamp(start, KST).isoformat(),
                          claimed=claim, matching_kit_logs=logged, events=events)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("start", type=int)
    args = parser.parse_args()
    check(args.project, args.start)
