"""Project the local observer's results onto the authenticated mini-app. No network."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile
import time

SKU = re.compile(r"G[0-9A-Fa-f]{8}\Z")
REV = re.compile(r"[0-9a-f]{64}\Z")
STEPS = frozenset(("observe", "hold_one", "buy_one", "request_wholesale_quote",
                   "review_forum_draft", "recheck_buyer_demand", "compare_competitor_prices",
                   "verify_unit_cost", "verify_remaining_life", "reconcile_cash"))
PARTS = ("이른 아침", "아침", "오전", "점심 무렵", "오후", "저녁", "밤")
WEATHER = ("맑음", "흐림", "바람이 셈", "비", "눈")
LIMIT = 16 * 1024 * 1024


def obj(x):
    return x if isinstance(x, dict) else {}


def number(x):
    return x if type(x) is int and 0 <= x < 2**53 else None


def flag(x):
    return x if type(x) is bool else None


def clock(x):
    if not isinstance(x, str):
        return None
    try:
        d = datetime.fromisoformat(x.replace("Z", "+00:00"))
        return int(d.timestamp()) if d.tzinfo else None
    except (ValueError, OverflowError, OSError):
        return None


def sku(x):
    return x if isinstance(x, str) and SKU.fullmatch(x) else None


def name(x, fallback):
    return " ".join(x.split())[:100] or fallback if isinstance(x, str) else fallback


def load(state, role):
    path = state / role / "latest.json"
    try:
        with path.open("rb") as f:
            raw = f.read(LIMIT + 1)
        if len(raw) <= LIMIT:
            return obj(json.loads(raw))
    except (ValueError, OSError, RecursionError):
        pass
    return {}


def frame(x, role, now):
    seq = number(x.get("through_seq"))
    t = clock(x.get("generated_at"))
    return (x.get("role") == role and seq is not None and t is not None
            and -10 <= now - t <= 300 and isinstance(x.get("snapshot_id"), str)
            and bool(REV.fullmatch(x["snapshot_id"])) and isinstance(x.get("revision"), str)
            and bool(REV.fullmatch(x["revision"])) and isinstance(x.get("output"), dict))


def project(observer, inventory, operations, now):
    if not frame(observer, "market_observer", now):
        raise ValueError("observer unavailable or stale")
    def matches(x, role):
        return frame(x, role, now) and all(x[k] == observer[k] for k in ("snapshot_id", "through_seq"))
    inv_ok = matches(inventory, "inventory_payment")
    ops_ok = (inv_ok and matches(operations, "operations_agent")
              and obj(operations.get("parents")).get("market_observer") == observer["revision"]
              and obj(operations.get("parents")).get("inventory_payment") == inventory["revision"])
    o = observer["output"]
    c, co = obj(o.get("clock")), obj(o.get("coverage"))
    village_at = clock(c.get("village_observed_at"))
    village_ok = c.get("village_fresh") is True and village_at is not None and -10 <= now - village_at <= 300
    restock_at = clock(c.get("restock_observed_at"))
    restock_ok = c.get("restock_fresh") is True and restock_at is not None and -10 <= now - restock_at <= 300
    ledger_at = clock(co.get("ledger_observed_at"))
    ledger_ok = ledger_at is not None and -10 <= now - ledger_at <= 300
    market = []
    for row in (o.get("market_forecast_baseline") or []) if ledger_ok else ():
        row = obj(row)
        k, settled, hh = sku(row.get("sku")), number(row.get("settlements_2h")), number(row.get("households_2h"))
        if k and settled and hh is not None and hh <= settled:
            market.append(dict(sku=k, name=name(row.get("product_name"), k), settled=settled, households=hh))
    demand, decision = {}, None
    if ops_ok:
        data = operations["output"]
        advice = obj(data.get("advice"))
        selection = obj(advice.get("selection"))
        k = sku(selection.get("sku"))
        step, status = selection.get("next_step"), advice.get("status")
        if isinstance(status, str) and status in ("selected", "abstained", "step_limit", "model_unavailable", "model_disabled"):
            decision = dict(status=status, sku=k, name=name(selection.get("name"), k),
                            next_step=step if isinstance(step, str) and step in STEPS else None)
        if ledger_ok and village_ok and obj(data.get("report")).get("household_snapshot_current") is True:
            for row in data.get("stock_actions") or []:
                row = obj(row)
                k, hh = sku(row.get("sku")), number(row.get("forecast_households"))
                if k and hh and (k not in demand or demand[k]["households"] < hh):
                    # Multiple grade rows can repeat the same household forecast. Do not sum them.
                    demand[k] = dict(sku=k, name=name(row.get("name"), k), households=hh,
                                     public_stock=number(row.get("own_public_units")))
    return dict(schema=1, generated_at=clock(observer["generated_at"]), through_seq=observer["through_seq"],
                village=dict(observed_at=village_at if village_ok else None,
                             part=c.get("world_part") if village_ok and c.get("world_part") in PARTS else None,
                             weather=c.get("weather") if village_ok and c.get("weather") in WEATHER else None,
                             market_day=flag(c.get("market_day")) if village_ok else None,
                             payday=flag(c.get("payday")) if village_ok else None,
                             restock_open=flag(obj(c.get("restock")).get("open")) if restock_ok else None),
                coverage=dict(registered=number(co.get("registered_households")),
                              in_town=number(co.get("in_town_count")) if village_ok else None,
                              matched=number(co.get("matched_profiles"))),
                market_observed_at=ledger_at if ledger_ok else None,
                market_sales=market[:12],
                demand=sorted(demand.values(), key=lambda r: (-r["households"], r["sku"]))[:12],
                inquiries=None,
                pipeline=dict(inventory="matched" if inv_ok else "unconfirmed",
                              operations="matched" if ops_ok else "unconfirmed",
                              decision=decision, execution="unconfirmed"))


def publish(state, output):
    now = int(time.time())
    data = project(*(load(state, r) for r in ("market_observer", "inventory_payment", "operations_agent")), now)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".radar-", delete=False) as f:
            temp = Path(f.name)
            f.write(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
        os.replace(temp, output)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--state", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--watch", action="store_true")
    a = p.parse_args()
    while True:
        try:
            publish(a.state, a.output)
        except (OSError, ValueError, TypeError, RecursionError):
            if not a.watch:
                return 1
        if not a.watch:
            return 0
        time.sleep(20)


if __name__ == "__main__":
    raise SystemExit(main())
