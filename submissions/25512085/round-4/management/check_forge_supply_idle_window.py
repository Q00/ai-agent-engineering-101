"""Read-only confirmation from the Shop call log and the settled batch journal."""
import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_supply_batch_v3 import SHA, doc, rows

KST = timezone(timedelta(hours=9))


def at(value):
    return datetime.fromtimestamp(value, KST).isoformat(timespec="seconds")


def result_rows(observation):
    """Read complete array elements preceding a truncated observation."""
    try:
        full = json.loads(observation)
        return full.get("result", {}).get("rows") or [], True
    except (ValueError, TypeError, AttributeError):
        marker = '"rows": ['
        if not isinstance(observation, str) or marker not in observation:
            return [], False
        rest = observation.split(marker, 1)[1].lstrip()
        decoder, result = json.JSONDecoder(), []
        while rest.startswith("{"):
            try:
                part, end = decoder.raw_decode(rest)
            except ValueError:
                break
            result.append(part)
            rest = rest[end:].lstrip()
            if not rest.startswith(","):
                break
            rest = rest[1:].lstrip()
        return result, False


def read_window(project, start, end):
    active = doc(project / "logs/tool_registry.json")["active"]["supply_batch"]
    calls, fields = [], {}
    quote_429 = 0
    complete = True
    for x in rows(project / "logs/react.jsonl"):
        if x.get("action") != "supply_batch" or not start <= x.get("ts", 0) <= end:
            continue
        outcomes, whole = result_rows(x.get("observation"))
        complete &= whole
        calls.append(at(x["ts"]))
        for r in outcomes:
            quote_429 += r.get("quote_429_count", 0)
            if r.get("status") == "bought":
                fields[r.get("sku")] = {k: r[k] for k in ("grade", "goods_credits", "storage_credits",
                             "other_credits", "qty_requested") if k in r}

    pending, purchases = {}, []
    for entry in rows(project / "market_input/supply_batch_progress.jsonl"):
        stage = entry.get("stage")
        if stage == "pay" and entry.get("window", [None, None])[1:] == [start, end]:
            pending[entry["quote"]] = entry
        elif stage == "confirmed" and entry.get("quote") in pending:
            payment = pending.pop(entry["quote"])
            sku = payment["sku"]
            purchases.append(dict(sku=sku, paid_credits=payment["wei"] / 10**15, **fields.get(sku, {})))
    return dict(window=[at(start), at(end)], model_calls=calls,
                v3_loaded_before_window=active["bundle_sha"] == SHA and active["activated_at"] <= start,
                confirmed=purchases, pending=len(pending), observed_429=quote_429 if calls else None,
                observations_complete=bool(calls) and complete)


def gate_evidence(root, restart):
    project = root / "project"
    forge = root / "tool-forge/approved-forge"
    proof = doc(forge / "shop-state/supply-activity.json")
    signals = []
    for line in (project / "logs/agent-kit.log").read_text(encoding="utf-8", errors="replace").splitlines():
        if len(line) < 9 or not restart.strftime("%H:%M:%S") <= line[:8]:
            continue
        if "[approved-forge] " in line:
            payload = line.split("[approved-forge] ", 1)[1]
            try:
                parsed = json.loads(payload)
            except ValueError:
                continue
            if parsed.get("event") == "gate" and parsed.get("allowed") is True and parsed.get("supply_idle") is True:
                signals.append(line[:8])
    return dict(policy_on=doc(project / "policy.json")["allow_restock"],
                supply_idle=proof["idle"], age_s=round(time.time() - proof["sampled_at"], 2),
                allowed_with_supply_idle=signals[-1] if signals else None)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("start", type=int, nargs="?")
    parser.add_argument("end", type=int, nargs="?")
    a = parser.parse_args()
    restart = datetime.fromisoformat(Path(__file__).with_name("restart-at.txt").read_text(encoding="utf-8"))
    report = {"restart": restart.isoformat(), "gate": gate_evidence(a.root, restart)}
    if a.start is not None:
        report["window"] = read_window(a.root / "project", a.start, a.end)
    print(json.dumps(report, ensure_ascii=True))
