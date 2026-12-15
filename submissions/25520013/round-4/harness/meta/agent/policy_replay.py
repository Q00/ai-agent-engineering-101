"""Compare the old tools and queued sources on reconstructed recent observations.

Runs locally and dry with mock HTTP and a token placeholder. No market calls,
payments, writes to the shop, or access to credentials.
"""

import argparse
from collections import Counter
import datetime
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import policy_ranges


DAY = 86400
KST = datetime.timezone(datetime.timedelta(hours=9))
TOOLS = ("restock", "price_rule")


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path):
    for line in path.open(encoding="utf-8"):
        try:
            yield json.loads(line)
        except ValueError:
            continue


def observed(row):
    try:
        result = json.loads(row["observation"])
        if result["ok"] and isinstance(result["result"], dict):
            return result["result"]
    except (KeyError, TypeError, ValueError):
        pass
    return {}


def snapshots(path):
    files = []
    for entry in path.glob("????????-????/ctx/data"):
        stamp = datetime.datetime.strptime(entry.parents[1].name, "%Y%m%d-%H%M")
        if all((entry / f"{name}.json").is_file() for name in ("stock", "asks", "trend")):
            files.append((stamp.replace(tzinfo=KST).timestamp(),
                          {name: read(entry / f"{name}.json") for name in ("stock", "asks", "trend")}))
    return sorted(files)


def latest(data, at, max_age):
    return next((value for ts, value in reversed(data) if 0 <= at - ts <= max_age), None)


def result(logic, tool, args, at):
    mod = {"__name__": "replay"}
    exec(compile(logic, tool, "exec"), mod)
    mod["time"] = SimpleNamespace(time=lambda: at, sleep=Mock(side_effect=AssertionError("sleep")))
    if tool == "restock":
        mod["httpx"] = SimpleNamespace(get=Mock(side_effect=AssertionError("network")),
                                       post=Mock(side_effect=AssertionError("network")))
    kit = SimpleNamespace(market="https://offline.invalid", token=lambda role: "offline",
                          pay=Mock(side_effect=AssertionError("payment")))
    value = mod["run"]({"dry": True, "fixture": args}, kit)
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)


def compare(root, start, end):
    agent, meta = root / "agent", root / "meta" / "agent"
    draft = read(meta / "drafts" / "agent.v1.75.json")["_toolsrc"]
    old = {tool: (agent / "toolsrc" / tool / "logic.py").read_text() for tool in TOOLS}
    observations = [row for row in rows(agent / "logs" / "react.jsonl")
                    if start <= row.get("ts", 0) < end and row.get("action") in TOOLS
                    and "observation" in row]
    observed_windows = sorted({(data["opens_at"], data["closes_at"])
                               for row in observations if row["action"] == "restock"
                               and {"opens_at", "closes_at"} <= (data := observed(row)).keys()})
    snaps = snapshots(meta / "runs")
    book = [entry for entry in rows(agent / "data" / "book.jsonl") if start - 2 * DAY <= entry.get("ts", 0) < end]
    policies = sorted((row["ts"], row["policy"]) for row in rows(agent / "data" / "policy_log.jsonl")
                      if "ts" in row and "policy" in row)
    catalog = read(agent / "data" / "catalog.json")
    counts = {tool: Counter() for tool in TOOLS}
    reasons = {tool: Counter() for tool in TOOLS}
    failures, differences = [], []
    for row in observations:
        at, tool, out = row["ts"], row["action"], observed(row)
        tally = counts[tool]
        tally["calls"] += 1
        snap = latest(snaps, at, 4 * 3600)
        coverage = None
        if tool == "price_rule" and out and snap:
            args = dict(stock=snap["stock"], catalog=catalog, trend=snap["trend"], now=at)
            coverage = "price_units"
        elif tool == "restock" and out.get("open") is False and out.get("waited") == 0:
            restock = {key: value for key, value in out.items() if key not in ("waited", "plan")}
            args = {"restock": restock}
            coverage = "closed_window"
        elif tool == "restock" and "plan" in out and snap:
            window = next(((left, right) for left, right in observed_windows if left <= at < right), None)
            policy = latest(policies, at, DAY)
            if window is None:
                reasons[tool]["open window timestamps missing"] += 1
                continue
            if policy is None:
                reasons[tool]["historical SKU policy missing"] += 1
                continue
            recent = [entry for entry in reversed(book) if at - 2 * DAY <= entry["ts"] <= at]
            args = dict(
                restock={"open": True, "opens_at": window[0], "closes_at": window[1]},
                inventory=snap["stock"], trend=snap["trend"], asks=snap["asks"],
                regulars={}, reserved={}, policy=policy, t0=at,
                hist=[unit for entry in recent for unit in entry.get("bought") or []],
                sold=[(entry["ts"], unit["sku"]) for entry in recent for unit in entry.get("sold") or []],
            )
            coverage = "open_window_plan"
        else:
            reasons[tool]["observation missing or truncated" if not out else "prior stock/trend snapshot missing"] += 1
            continue
        tally[coverage] += 1
        args["thresholds"] = policy_ranges.defaults()
        try:
            before = result(old[tool], tool, args, at)
            after = result(draft[tool]["logic"], tool, args, at)
        except Exception as exc:
            failures.append({"tool": tool, "ts": at, "error": f"{type(exc).__name__}: {exc}"})
            tally["error"] += 1
            continue
        if before == after:
            tally["equal"] += 1
        else:
            tally["different"] += 1
            differences.append({"tool": tool, "ts": at, "coverage": coverage})
    return dict(start=start, end=end, counts=counts, not_reconstructed=reasons,
                errors=failures, differences=differences)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--end", type=int, required=True)
    args = parser.parse_args()
    report = compare(args.root, args.end - DAY, args.end)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(bool(report["errors"] or report["differences"]))
