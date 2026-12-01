"""Read model-initiated supply calls in a window without exposing raw observations."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re


def check(project, start, end):
    events = []
    automatic = 0
    kst = timezone(timedelta(hours=9))
    with (project / "logs/react.jsonl").open("rb") as stream:
        for line in stream:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("action") == "supply_batch_auto":
                if isinstance(row.get("observation"), dict) and row["observation"].get("window") == start:
                    automatic += 1
                continue
            if row.get("action") != "supply_batch" or not start <= row.get("ts", 0) <= end + 150:
                continue
            at = datetime.fromtimestamp(row["ts"], kst).isoformat()
            try:
                obs = json.loads(row["observation"])
                result = obs.get("result") or {}
                if row["ts"] > end and result.get("blocked") in ("closed", "window_or_budget"):
                    continue
                outcomes = result.get("rows") or []
                error = result.get("blocked") or obs.get("error")
                safe_error = error if isinstance(error, str) and re.fullmatch(r"[a-z_ =-]{1,80}", error) else None
                events.append(dict(at=at, version=(obs.get("_handler") or {}).get("version"),
                                   blocked=safe_error, statuses=dict(Counter(x.get("status") for x in outcomes)),
                                   rate_limited=sum(x.get("reason") == "quote_http_429" for x in outcomes),
                                   confirmed_total_credits=result.get("confirmed_total_credits")))
            except (ValueError, TypeError, KeyError, AttributeError):
                events.append(dict(at=at, observation="truncated_or_unavailable"))
    print(json.dumps(dict(model_calls=events, automatic=automatic)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int)
    args = parser.parse_args()
    check(args.project, args.start, args.end)
