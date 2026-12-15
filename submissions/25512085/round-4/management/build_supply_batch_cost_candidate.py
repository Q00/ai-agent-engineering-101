"""Build an offline candidate from the pinned supply_batch v4 logic.py."""
import argparse
import hashlib
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[2]
V4 = "374553ee5d3ab314344f70eab4be3ac2c158d8b2c7800715305f059706a8259c"
SOURCE = ROOT / "tools" / ".versions" / "supply_batch" / V4 / "logic.py"
SOURCE_SHA = "59035dc44d5649a3509f30aafec571ec7544a5b7433ed943fe4f5b9b6397bed2"

OLD_CAP = '''def _grade_cost_cap(sku, grade):
    try:
        doc = _doc("app/market-control/moving_avg_costs.json", cap=512*1024)
        skus = doc.get("skus") or {}
        entry = skus.get(sku)
        if not isinstance(entry, dict):
            return None
        avg = entry.get(grade) or entry.get("all")
        mult = float(doc.get("cap_multiplier", 1.10))
        if isinstance(avg, (int, float)) and avg > 0:
            return int(math.ceil(avg * mult))
    except Exception:
        pass
    return None'''

NEW_CAP = '''def _grade_cost_caps(sku, grades, now):
    # One fresh snapshot per check. Follow the telemetry writer's 24 h contract.
    try:
        doc = _doc("app/market-control/moving_avg_costs.json", cap=512*1024)
    except (OSError, ValueError, RecursionError):
        return None
    stamp, ttl = doc.get("updated_at"), doc.get("ttl_seconds")
    window, mult = doc.get("window_hours"), doc.get("cap_multiplier")
    if (type(stamp) is not int or not 0 < stamp <= now
            or type(ttl) is not int or not 0 <= now - stamp < ttl <= 86400
            or type(window) is not int or window != 24
            or type(mult) not in (int, float) or mult != 1.10):
        return None
    costs = doc.get("costs")
    entry = costs.get(sku) if isinstance(costs, dict) else None
    if not isinstance(entry, dict):
        return None
    averages = {grade: entry.get(grade) for grade in grades}
    if any(type(avg) is not int or not 0 < avg <= PAY_LIMIT // WEI for avg in averages.values()):
        return None
    # Exact ceil(avg * 1.10), without floating-point rounding past an integer.
    return {grade: (avg * 11 + 9) // 10 for grade, avg in averages.items()}


def _food_cost_reason(q, sku, goods):
    # Called after quote quality/quantity and actual charge have been verified.
    units = q.get("units")
    if units is None:
        units = q["quote"]["units"]
    grades = [str(u["grade"]).strip().upper() for u in units]
    if any(u.get("sku", sku) != sku for u in units):
        return "quote_unit_sku_mismatch"
    if len(units) == 1:
        # The verified goods subtotal is the actual unit charge, excluding fees.
        nominal = units[0].get("cost", goods)
        if type(nominal) is not int or nominal <= 0:
            return "quote_unit_cost_unverified"
        charges = [max(goods, nominal)]
    else:
        # Never substitute an average for the unknown individual charges.
        charges = [u.get("cost") for u in units]
        if any(type(n) is not int or n <= 0 for n in charges) or sum(charges) != goods:
            return "quote_unit_cost_unverified"
    caps = _grade_cost_caps(sku, grades, time.time())
    if caps is None:
        return "cost_cap_unverified"
    if any(cost > caps[grade] for cost, grade in zip(charges, grades)):
        return "cost_above_cap"
    return None'''

EDITS = (
    (OLD_CAP, NEW_CAP),
    ("owner_min_hours=None, sku=None):", "owner_min_hours=None):"),
    ('''        if kind == "food" and g in ("A", "B") and sku:
            cap = _grade_cost_cap(sku, g)
            uc = u.get("cost")
            if cap is not None and isinstance(uc, (int, float)) and uc > cap:
                bad.append({"reason": "cost_above_cap", "grade": g, "cost": uc, "cap": cap})
                continue
''', ""),
    ("owner_min_hours=_owner_min_hours(sku,source,kind),sku=sku)", "owner_min_hours=_owner_min_hours(sku,source,kind))"),
    ('''    meta.update(cost)
''', '''    meta.update(cost)
    if kind=="food":
        reason=_food_cost_reason(q,sku,cost["goods_credits"])
        if reason:
            return "blocked",reason,0
'''),
    ('''            raise _NoPay("stopped_before_payment")
        if source=="approved":
''', '''            raise _NoPay("stopped_before_payment")
        if kind=="food":
            reason=_food_cost_reason(q,sku,cost["goods_credits"])
            if reason:
                raise _NoPay(reason)
        if source=="approved":
'''),
)


def candidate_bytes():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError("supply_batch v4 logic.py byte hash mismatch")
    for old, new in EDITS:
        anchor = old.encode("utf-8")
        if raw.count(anchor) != 1:
            raise ValueError("unexpected supply_batch v4 patch anchor")
        raw = raw.replace(anchor, new.encode("utf-8"), 1)
    compile(raw, "logic.py", "exec")
    return raw


def prepare(output):
    output = output.resolve()
    if output.is_relative_to(REPO):
        raise ValueError("choose a new local output directory outside the repository")
    raw = candidate_bytes()
    output.mkdir()  # Never reuse a directory or create missing parents.
    with (output / "logic.py").open("xb") as f:
        f.write(raw)
    return hashlib.sha256(raw).hexdigest()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new local directory outside the repository")
    args = parser.parse_args()
    print("candidate logic.py SHA-256:", prepare(args.output))
