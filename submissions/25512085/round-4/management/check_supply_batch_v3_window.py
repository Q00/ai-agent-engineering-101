"""Summarize an observed window without calling any purchase or payment tool."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_supply_batch_v3 import SHA, doc, emit, kst, rows

LOGIC = "37b1fab4dedc95a7e8299ab8c8482e5b3f8b083a26ff019feeef2464e966de1b"


def observe(project, start, end):
    active = doc(project / "logs/tool_registry.json")["active"]["supply_batch"]
    calls, unparsed = [], 0
    for event in rows(project / "logs/react.jsonl"):
        if event.get("action") != "supply_batch" or not start <= event["ts"] <= end + 150:
            continue
        try:
            payload = event["observation"]
            result = json.loads(payload) if isinstance(payload, str) else payload
            handler = result["_handler"]
            body = result["result"]
            if handler.get("version") != 3 or handler.get("sha") != LOGIC:
                continue
            if event["ts"] > end and body.get("blocked") == "closed":
                continue
            outcomes = body.get("rows", [])
            calls.append(dict(at=kst(event["ts"]), blocked=body.get("blocked"),
                              bought=sum(x.get("status") == "bought" for x in outcomes),
                              failed=sum(x.get("status") == "failed" for x in outcomes),
                              uncertain=sum(x.get("status") == "uncertain" for x in outcomes),
                              rows=len(outcomes), auto_status=body.get("auto_status"),
                              quote_429=sum(x.get("quote_429_count", 0) for x in outcomes),
                              retry_evidence=sum(x.get("quote_429_count", 0) >= 2 or
                                                 (x.get("quote_429_count", 0) == 1 and x.get("status") == "bought")
                                                 for x in outcomes)))
        except (ValueError, AttributeError, KeyError, TypeError):
            unparsed += 1
    emit(window_open=kst(start), window_close=kst(end), registry_matches=active.get("bundle_sha") == SHA,
         calls=calls, unparsed=unparsed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("start", type=int)
    parser.add_argument("end", type=int)
    args = parser.parse_args()
    observe(args.project, args.start, args.end)
