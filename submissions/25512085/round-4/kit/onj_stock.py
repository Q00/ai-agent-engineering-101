"""Authenticated, read-only stock projection owned by the Shop process."""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import os
import re
import time
import uuid

MARKET = "https://market.ourolabs.ai"
FRESH = 90


def get(path, default=None):
    try:
        return json.loads(path.read_bytes())
    except FileNotFoundError:
        if default is None:
            raise
        return default


def publish(path, value):
    tmp = path.with_name("." + path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with tmp.open("x", encoding="utf-8") as out:
            json.dump(value, out, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def project_units(units, reservations, policy, category, previous, pricing, now):
    if not isinstance(units, list) or not isinstance(reservations, dict):
        raise ValueError("missing inventory")
    available = defaultdict(list)
    totals, counts, hours, prices, types = Counter(), Counter(), {}, {}, {}
    names, seen, goods_cost = {}, set(), Counter()
    old = {r["sku"]: r for r in previous.get("rows", [])}
    holds = pricing._clean_reservations(reservations, now)
    highest = pricing._highest_grade_costs(units, holds, now)
    for raw in units:
        if raw.get("expired") or raw.get("is_expired"):
            continue
        uid, sku, grade = raw.get("unit"), raw.get("sku"), raw.get("grade")
        if not uid or uid in seen or not sku or grade not in ("A", "B", "C"):
            raise ValueError("incomplete unit")
        seen.add(uid)
        kind = raw["kind"]
        totals[sku] += 1
        counts[sku, grade] += 1
        names[sku] = str(raw.get("name") or sku)[:150]
        types[sku] = kind
        if kind == "goods":
            goods_cost[sku] += int(raw["cost"])
        key = sku, grade
        left = pricing._hours_left(raw, now)
        if left is not None:
            hours[key] = min(hours.get(key, 10**8), max(0, left))
        if uid in holds or raw.get("cert") is None or kind == "food" and (left is None or left < 1):
            continue
        unit = pricing._with_grade_cost(raw, highest)
        price = pricing._compute_price(unit, now, policy, 0)[0]
        token = pricing._REG_BUYER.set(1)
        try:
            regular = pricing._compute_price(unit, now, policy, 1)[0]
        finally:
            pricing._REG_BUYER.reset(token)
        available[key].append((left if left is not None else 10**8, uid, price, regular))
    rows, items, groups = [], [], Counter()
    for sku in sorted(totals):
        previous_row = old.get(sku, {})
        override = category.get("overrides", {}).get(sku, {})
        group = override.get("group") or previous_row.get("group") or (
            "생활용품" if types[sku] == "goods" else "기타 식품")
        groups[group] += 1
        for grade in "ABC":
            key = sku, grade
            if not counts[key]:
                continue
            price = min(available[key])[2] if available[key] else None
            if price is not None:
                prices[key] = price
            meta = {k: override.get(k, previous_row.get(k, [])) for k in ("aliases", "tags", "spec")}
            rows.append(dict(meta, group=group, name=names[sku], sku=sku, kind=types[sku], grade=grade,
                             quantity=counts[key], available_quantity=len(available[key]),
                             sell_price=price, regular_price=min(available[key])[3] if available[key] else None,
                             min_hours_left=int(hours[key]) if key in hours else None))
        items.append(dict(sku=sku, name=names[sku], count=totals[sku],
                          ABC="/".join(str(counts[sku, g]) for g in "ABC"),
                          min_price=min((prices[sku, g] for g in "ABC" if (sku, g) in prices), default=None),
                          min_h=min((int(hours[sku, g]) for g in "ABC" if (sku, g) in hours), default=None)))
    meta = dict(schema=1, total_skus=len(totals), total_units=sum(totals.values()),
                observed_at=now, generated_at=now, source="authenticated_inventory")
    return (dict(meta, items=items),
            dict(meta, rows=rows, group_sku_counts=dict(groups), price_conflicts=[],
                 unclassified_skus=[s for s in totals if s not in old],
                 estimated_goods_carry_per_hour=round(sum(goods_cost.values())*.005),
                 goods_carry=[dict(sku=k, name=names[k], hourly=round(v*.005))
                              for k, v in goods_cost.most_common()]))


def refresh(root, ctx, client):
    import onj_prices as pricing
    if hashlib.sha256((root/"tools/sales_handler/logic.py").read_bytes()).hexdigest() != pricing.SOURCE:
        raise ValueError("pricing version changed")
    product = root / "app/market-control"
    now = int(time.time())
    token = ctx["tokens"]["shop"]
    if not token:
        raise ValueError("shop not joined")
    response = client.get(MARKET+"/api/inventory", headers={"Authorization": "Bearer "+token})
    response.raise_for_status()
    doc = response.json()
    units = doc.get("units", doc.get("inventory")) if isinstance(doc, dict) else doc
    pricing.bind(root)
    snap, cat = project_units(units, get(root/"reserved_units.json", {}), get(root/"policy.json"),
                              get(product/"shop_category_map.json", {}),
                              get(product/"shop_catalog.json", {}), pricing, now)
    publish(product/"shop_inventory_snapshot.json", snap)
    publish(product/"shop_catalog.json", cat)
    return cat["total_units"]


def refresh_once(root, ctx):
    if not ctx or not (ctx.get("tokens") or {}).get("shop"):
        return False
    import httpx
    try:
        with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
            refresh(root, ctx, client)
        return True
    except Exception:
        return False


def loop(root, ctx, stop, log):
    import httpx
    last = None
    with httpx.Client(timeout=8, trust_env=False, follow_redirects=False) as client:
        while not stop.is_set():
            try:
                count = refresh(root, ctx, client)
                status = "ready"
            except Exception as exc:
                status = type(exc).__name__
            if status != last:
                log("[stock-sync] " + status)
                last = status
            if stop.wait(30):
                break
