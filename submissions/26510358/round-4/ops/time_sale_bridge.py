"""Bridge between two agent tools that keep separate loss books (11-29 22:20).

stock_and_price v14 marks food expiring within 12 h down to median -10% (the owner's TIME SALE rule, which overrides every
floor) and records the loss in time_sale_losses.json. a2a_handler v43 sells below its floor only when loss_reservations.json
has an active reservation for that unit, today, at that price, with loss >= floor - price. So the shop advertised 쌈채소 5,614,
계란 4,109 and 부추 3,881 on its card and the forum, and answered every buyer "보류 중이거나 판매가를 확인 중": 9 of the
last 10 inquiries got no checkout, and the units expired.

Every desk tick (60 s) this copies each current time-sale unit's recorded loss into loss_reservations.json in the shape
a2a_handler checks. It never sets a price or a loss of its own: the price comes from the agent's catalog and the loss
from the agent's own time_sale_losses record (raised by the handler's fee margin so the floor test passes).
Entries carry "by": "ops/time_sale_bridge" so harness_check keeps reporting the mismatch until the agent re-forges the
tools to share one book; then this finds nothing to copy.
"""
import json
import math
import os
import time
from pathlib import Path

R = Path(__file__).resolve().parent.parent
BY = "ops/time_sale_bridge"


def _load(p, default):
    try:
        return json.loads((R / p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _proceeds(p):                      # stock_and_price: what the shop keeps after fees
    return p - p // 100 - 210


def _handler_floor(c):                 # a2a_handler floor() for a unit of cost c
    return math.ceil((c + 210) * 100 / 99) + math.ceil(c * .005)


def handler_sees(u, x, logs, now):
    """Does the live a2a_handler itself treat unit u as a time sale at x['price']?

    11-30 08:40: the bridge retired itself at 22:58 because a2a_handler v44/v45 mention time_sale_losses.json. But
    stock_and_price keys that file "u-xxx:price", and the handler's time_sale_entries() drops every key that starts
    with "u-" but is not exactly the unit id. So from 05:23 to 08:40 every 계란/두부 time sale answered "판매가를 확인
    중" (about 25 inquiries, 0 checkouts). Ask the handler's own code instead of grepping it."""
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_a2a_probe", R / "tools" / "a2a_handler" / "logic.py")
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        stub = {"unit": u, "sku": x.get("sku"), "grade": x.get("grade"), "kind": "food", "expires_at": x.get("expires_at")}
        return bool(m.is_time_sale(stub, x, m.time_sale_entries(logs), now))
    except Exception:
        return False


def run(now=None):
    now = now or time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now + 32400))
    items = (_load("public/catalog.json", {}) or {}).get("items") or []
    logs = _load("time_sale_losses.json", {}) or {}
    res = _load("loss_reservations.json", [])
    if not isinstance(res, list) or not isinstance(logs, dict):
        return []
    added = []
    for x in items:
        if not x.get("time_sale") or not isinstance(x.get("price"), int):
            continue
        p = x["price"]
        if x.get("expires_at") and float(x["expires_at"]) < now:
            continue
        for u in x.get("units") or []:
            rec = next((v for k, v in logs.items() if isinstance(v, dict) and (v.get("unit") or k.split(":")[0]) == u
                        and v.get("price") == p and v.get("time_sale", True)), None)
            if not rec or int(rec.get("loss") or 0) <= 0:
                continue                   # at or above cost: the handler's floor already allows it
            if handler_sees(u, x, logs, now):
                continue                   # the handler reads this record itself
            cost = int(rec["loss"]) + _proceeds(p)
            need = max(0, _handler_floor(cost) - p)
            if any(isinstance(r, dict) and r.get("unit") == u and r.get("active") is True and r.get("day") == day
                   and r.get("price") == p and isinstance(r.get("loss"), int) and r["loss"] >= need for r in res):
                continue
            row = {"day": day, "unit": u, "sku": x.get("sku"), "grade": x.get("grade"), "price": p, "loss": need,
                   "active": True, "line": f"LOSS {time.strftime('%Y-%m-%d %H:%M', time.localtime(now))} {x.get('sku')} {need} TIME SALE",
                   "by": BY}
            res.append(row)
            added.append(f"{str(x.get('name'))[:12]} {p}")
    if added:
        tmp = R / "loss_reservations.json.bridge"
        tmp.write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, R / "loss_reservations.json")
    return added


if __name__ == "__main__":
    print(run())
