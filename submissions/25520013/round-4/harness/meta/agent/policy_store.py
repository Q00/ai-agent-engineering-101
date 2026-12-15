"""Trusted policy writes, durable audit records, and policy-only rollback."""

import contextlib
import fcntl
import json
import math
import os
from pathlib import Path
import tempfile

import policy_ranges

MARKER = "[정책 값]"
EDIT_MARKER = "[정책 값 수정]"
TOOLS = frozenset({"restock", "price_rule", "policy", "card_writer", "forum_post"})


@contextlib.contextmanager
def locked(path):
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(directory, fcntl.LOCK_EX)
        yield
    finally:
        os.close(directory)


def write(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix="." + path.name + ".", delete=False) as stream:
        json.dump(data, stream, ensure_ascii=False, indent=1)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_policy(path):
    with locked(path):
        return read(path)


def seed(path):
    write(path, {"thresholds": policy_ranges.defaults()})


def initialize(path):
    """Called only by the exact queued migration, with the shop stopped."""
    with locked(path):
        policy = read(path)
        if "thresholds" not in policy:
            policy["thresholds"] = policy_ranges.defaults()
            write(path, policy)
        if errors := policy_ranges.errors(policy["thresholds"]):
            raise ValueError("; ".join(errors))


CONSOLIDATION_VALUES = {"goods_clear_after_days": 2, "goods_clear_long_days": 7}


def apply_consolidation(path):
    with locked(path):
        policy = read(path)
        thresholds = policy["thresholds"]
        before = {name: thresholds.get(name) for name in CONSOLIDATION_VALUES}
        before["regular_discount"] = policy.get("regular_discount")
        thresholds.update(CONSOLIDATION_VALUES)
        policy["regular_discount"] = 0.03
        write(path, policy)
        return before


def undo_consolidation(path, before):
    with locked(path):
        policy = read(path)
        for name in CONSOLIDATION_VALUES:
            if before[name] is None:
                policy["thresholds"].pop(name, None)
            else:
                policy["thresholds"][name] = before[name]
        if before["regular_discount"] is None:
            policy.pop("regular_discount", None)
        else:
            policy["regular_discount"] = before["regular_discount"]
        write(path, policy)


def initialize_goods_c_max_cost(path):
    with locked(path):
        policy = read(path)
        values = policy["thresholds"]
        if "goods_c_max_cost" in values:
            return False
        values["goods_c_max_cost"] = policy_ranges.RANGES["goods_c_max_cost"][0]
        write(path, policy)
        return True


def undo_goods_c_max_cost_initialization(path):
    with locked(path):
        policy = read(path)
        values = policy["thresholds"]
        if values.get("goods_c_max_cost") == policy_ranges.RANGES["goods_c_max_cost"][0]:
            del values["goods_c_max_cost"]
            write(path, policy)


def initialize_food_c_cap(path):
    with locked(path):
        policy = read(path)
        if errors := policy_ranges.food_c_cap_errors(policy):
            raise ValueError("; ".join(errors))
        if "food_c_cap" in policy:
            return False
        policy["food_c_cap"] = {sku: bounds[0] for sku, bounds in policy_ranges.RICE_C_CAP_RANGE.items()}
        write(path, policy)
        return True


def undo_food_c_cap_initialization(path):
    with locked(path):
        policy = read(path)
        initial = {sku: bounds[0] for sku, bounds in policy_ranges.RICE_C_CAP_RANGE.items()}
        if policy.get("food_c_cap") == initial:
            del policy["food_c_cap"]
            write(path, policy)


def apply_food_c_cap(path, rollback_file):
    """Activate the approved SKU cap and store only that policy field for rollback."""
    with locked(path):
        policy = read(path)
        if errors := policy_ranges.food_c_cap_errors(policy):
            raise ValueError("; ".join(errors))
        before = {"food_c_cap": policy.get("food_c_cap")}
        write(rollback_file, before)
        policy["food_c_cap"] = {sku: bounds[0] for sku, bounds in policy_ranges.RICE_C_CAP_RANGE.items()}
        write(path, policy)


def restore_food_c_cap(path, before):
    with locked(path):
        policy = read(path)
        if before["food_c_cap"] is None:
            policy.pop("food_c_cap", None)
        else:
            policy["food_c_cap"] = before["food_c_cap"]
        write(path, policy)


def history(meta):
    try:
        return read(Path(meta) / "policy_changes.json")
    except FileNotFoundError:
        return []


def save_history(meta, changes):
    write(Path(meta) / "policy_changes.json", changes)


def editable_values(policy, *, rice=False):
    values = dict(policy["thresholds"])
    if rice and "food_c_cap" in policy:
        values["food_c_cap"] = policy["food_c_cap"]
    return values


def edit_errors(values):
    if not isinstance(values, dict):
        return ["expected policy values"]
    rice = {"food_c_cap": values["food_c_cap"]} if "food_c_cap" in values else {}
    thresholds = {key: value for key, value in values.items() if key != "food_c_cap"}
    return policy_ranges.errors(thresholds) + policy_ranges.food_c_cap_errors(rice)


def with_values(policy, values):
    thresholds = {key: value for key, value in values.items() if key != "food_c_cap"}
    changed = dict(policy, thresholds=thresholds)
    if "food_c_cap" in values:
        changed["food_c_cap"] = values["food_c_cap"]
    return changed


def proposal(path, snapshot, *, rice_only=False):
    """Read a bounded ordinary model-output file and check expected old values."""
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 8000:
        return None
    change = read(path)
    allowed = {"food_c_cap"} if rice_only else policy_ranges.RANGES.keys()
    if (not isinstance(change, dict)
            or change.keys() != {"set", "reason"} or not isinstance(change["set"], dict)
            or not change["set"] or not change["set"].keys() <= allowed
            or not isinstance(change["reason"], str) or not 10 <= len(change["reason"].strip()) <= 400
            or edit_errors(snapshot) or rice_only and "food_c_cap" not in snapshot):
        raise ValueError("expected a nonempty set of declared keys and a reason of 10–400 characters")
    values = dict(snapshot, **change["set"])
    if errors := edit_errors(values):
        raise ValueError("; ".join(errors))
    return values, " ".join(change["reason"].split())


def audit(state, record):
    with (Path(state) / "decisions.jsonl").open("a+", encoding="utf-8") as log:
        # Keep concurrent appends whole. A journal recovery can repeat this call.
        fcntl.flock(log, fcntl.LOCK_EX)
        log.seek(0)
        for line in log:
            try:
                previous = json.loads(line)
            except ValueError:
                continue
            if previous.get("id") == record["id"]:
                return
        log.write(json.dumps(record, ensure_ascii=False) + "\n")
        log.flush()
        os.fsync(log.fileno())


def recover(path, meta, state, changes):
    """Reconcile a journal written before the atomic policy replacement."""
    if not changes:
        return
    record = changes[-1]
    with locked(path):
        if record["status"] == "pending":
            current = editable_values(read(path), rice="food_c_cap" in record["after"])
            if current == record["after"]:
                record["status"] = "watch"
            elif current == record["before"]:
                record["status"] = "aborted"
            else:
                raise ValueError("policy change journal does not match the active policy")
            save_history(meta, changes)
        if record["status"] == "rollback_pending":
            restore_locked(path, record)
            record["status"] = "rolled_back"
            save_history(meta, changes)
        if record["status"] in ("watch", "kept", "rolled_back"):
            audit(state, record["audit"])
        if record["status"] == "rolled_back" and record.get("rollback_audit"):
            audit(state, record["rollback_audit"])


def goods_clearance(stock, values, now):
    """Keep the watchdog's approved goods-clearance allowance aligned with price_rule."""
    units, loss = {}, 0
    for unit in stock.get("units", stock) if isinstance(stock, dict) else stock:
        supplied = ((unit.get("cert") or {}).get("cert") or {}).get("supplied_at") or unit.get("received_at")
        age = (now - float(supplied)) / 86400 if supplied else 0
        if unit.get("kind") != "goods" or age < values["goods_clear_after_days"]:
            continue
        cost = float(unit["cost"])
        minimum = values["goods_clear_min_fraction"]
        if age > values.get("goods_clear_long_days", 7):
            minimum = values.get("goods_clear_long_min_fraction", .10)
        fraction = max(minimum,
                       1 - values["goods_clear_daily_drop"] * (age - values["goods_clear_after_days"]))
        floor = math.ceil(round(cost * fraction, 6) / 10) * 10
        units[unit["unit"]] = cost
        loss += max(0, cost - floor)
    return units, int(loss)


def update(path, meta, state, changes, before, after, basis, now, run, value0, stock=None):
    if errors := edit_errors(after):
        raise ValueError("; ".join(errors))
    with locked(path):
        policy = read(path)
        if editable_values(policy, rice="food_c_cap" in after) != before:
            raise ValueError("policy values changed since the model read them")
        if before == after:
            return None
        ts = int(now)
        key = f"policy-{ts}-{run}"
        diff = {k: [before.get(k), after[k]] for k in after if after[k] != before.get(k)}
        decision = {
            "id": key, "event": "policy_change", "action": "policy_change", "version": key,
            "ts": ts, "run": run, "ok": True, "deployed": True, "reason": basis,
            "changes": diff, "watch_until": ts + 7200, "evaluation_at": ts + 86400,
        }
        entry = {
            "version": key, "ts": ts, "eval_h": 2, "watch_rules": 5, "status": "pending",
            "toolsrc": True, "value0": value0, "scope": {"tools": sorted(TOOLS), "global": False},
            "before": before, "after": after, "audit": decision,
        }
        units, allowance = goods_clearance(stock or {}, after, now)
        if units:
            entry.update(clear_units=units, cash_drop_allow=allowance)
        changes.append(entry)
        save_history(meta, changes)
        write(path, with_values(policy, after))
        entry["status"] = "watch"
        save_history(meta, changes)
        audit(state, decision)
    return decision


def restore_locked(path, entry):
    current = read(path)
    values = editable_values(current, rice="food_c_cap" in entry["after"])
    if values != entry["after"] and values != entry["before"]:
        raise ValueError("policy values changed after the watched edit")
    write(path, with_values(current, entry["before"]))


def rollback(path, meta, state, changes, entry, now, reasons):
    with locked(path):
        entry.update(status="rollback_pending", rolled_back_at=now, reason=reasons)
        entry["rollback_audit"] = {
            "id": entry["version"] + "-rollback", "event": "policy_rollback",
            "ts": now, "version": entry["version"], "reason": reasons,
        }
        save_history(meta, changes)
        restore_locked(path, entry)
        entry["status"] = "rolled_back"
        save_history(meta, changes)
        audit(state, entry["rollback_audit"])
