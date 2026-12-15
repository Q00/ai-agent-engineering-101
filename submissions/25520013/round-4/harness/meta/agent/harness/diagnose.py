"""Produce the meta cycle's evidence for loop behavior and observed outcomes."""
import json
from pathlib import Path

from harness import assortment, experience, forge_review, health, metrics


def active(root):
    path = root / "agent/toolsrc/look/logic.py"
    try:
        return "EXPERIENCE_ENABLED = True\n" in path.read_text()
    except OSError:
        return False


def audit(data, now):
    begin = now - 6 * metrics.HOUR
    moves = [row for row in data["react"] if begin <= row.get("ts", 0) < now]
    cases = []
    pending_error = None
    repeated = set()
    rounds = []
    prior_decision = None
    steps = 0
    for row in moves:
        action = row.get("action")
        result = metrics.observation(row)
        ts = row["ts"]
        if pending_error is not None and action in {"look", "plan", "sleep", pending_error["action"], *metrics.GROUP}:
            if action not in {"look", "plan", pending_error["action"]}:
                cases.append({"kind": "failure_without_recheck", "ts": ts, "action": action,
                              "source": pending_error})
            pending_error = None
        if metrics.failure(result):
            pending_error = {"ts": ts, "action": action, "result": str(result).splitlines()[0][:150]}
        if action == "sleep":
            repeated.clear()
        elif action not in metrics.GROUP:
            key = (action, json.dumps(row.get("args") or {}, sort_keys=True))
            if key in repeated:
                cases.append({"kind": "same_read_in_one_run", "ts": ts, "action": action})
            repeated.add(key)
        if prior_decision is not None:
            steps += 1
        if action in metrics.GROUP:
            if prior_decision is not None:
                rounds.append({"action": action, "steps": steps, "seconds": ts - prior_decision})
            prior_decision, steps = ts, 0
    return {"sample": metrics.band(data, begin, now), "cases": cases[-14:],
            "decision_intervals": rounds[-20:], "observation_results": health.evaluate_evidence(moves)}


def write(root, context, now):
    data = metrics.load(root)
    result = audit(data, now)
    result["rolling_24h"] = metrics.point(data, now, root)
    result["trade_outcome_6h"] = assortment.trading_outcome(root, now)
    result["health_detection"] = assortment.read(root / "meta/agent/cache/harness_health.json", {})
    result["stock_coverage"] = assortment.native_prices_coverage(root / "agent", now)[:10]
    result["assortment"] = assortment.candidates(root / "agent", now)[:10]
    result["forged_tools"] = forge_review.inventory(root, data)
    result["experience"] = experience.publish(data, root, now, result["forged_tools"])
    path = Path(context, "harness_scorecard.json")
    path.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    return result
