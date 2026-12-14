import httpx, json, math, re, time, unicodedata

def _load_policy():
    try:
        with open("policy.json", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


from datetime import datetime, timezone

# Pricing source: sales_handler v65.
def _hours_left(unit, now_ts):
    hl = unit.get("hours_left")
    if isinstance(hl, (int, float)):
        return float(hl)
    exp = unit.get("expires_at")
    if isinstance(exp, (int, float)):
        return max(0.0, (float(exp) - now_ts) / 3600.0)
    if isinstance(exp, str) and exp:
        try:
            dt = datetime.fromisoformat(exp.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return max(0.0, (dt.timestamp() - now_ts) / 3600.0)
        except Exception:
            return None
    return None

def _highest_grade_costs(units, reservations, now_ts):
    """Only currently sellable, unreserved units contribute to the cost basis."""
    highest = {}
    for u in units:
        if not isinstance(u, dict) or u.get("expired") or u.get("is_expired"):
            continue
        sku, uid = u.get("sku"), u.get("unit")
        grade = str(u.get("grade") or "").upper()
        kind = str(u.get("kind") or "").lower()
        if (not isinstance(sku, str) or not re.fullmatch(r"[A-Za-z][0-9A-Fa-f]{8}", sku)
                or not isinstance(uid, str) or not uid or grade not in ("A", "B", "C")
                or kind not in ("food", "goods")):
            continue
        hold = reservations.get(uid)
        until = hold.get("until") if isinstance(hold, dict) else hold
        if isinstance(until, (int, float)) and until > now_ts:
            continue
        h = _hours_left(u, now_ts)
        if (h is not None and (not math.isfinite(h) or h <= 0)) or (kind == "food" and h is None):
            continue
        try:
            cost = int(u.get("cost") or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if cost > 0:
            key = sku, grade
            highest[key] = max(cost, highest.get(key, 0))
    return highest

def _with_grade_cost(unit, highest):
    key = unit.get("sku"), str(unit.get("grade") or "").upper()
    if key not in highest:
        return unit
    return dict(unit, cost=highest[key])

def _compute_price(unit, now_ts, policy):
    cost = int(unit.get("cost") or 0)
    list_price = int(unit.get("list_price") or 0)
    breakeven = math.ceil((cost + 210) / 0.99) if cost > 0 else 0

    grade = str(unit.get("grade") or "").upper()
    kind = str(unit.get("kind") or "").lower()
    if kind == "goods" and list_price > 0:
        ga_pct = float(policy.get("goods_a_list_pct", 94)) / 100.0
        gb_pct = float(policy.get("goods_b_list_pct", 83)) / 100.0
        gc_pct = float(policy.get("goods_c_list_pct", 70)) / 100.0
        if grade == "A":
            target_p = int(round(list_price * ga_pct))
            floor_p = math.ceil(breakeven * 1.45) if breakeven > 0 else target_p
            price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + 100 else max(target_p, breakeven + 100)
            return int(price), "정가 대비 알뜰가 (보관 포함)"
        elif grade == "B":
            target_p = int(round(list_price * gb_pct))
            floor_p = math.ceil(breakeven * 1.25) if breakeven > 0 else target_p
            price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + 100 else max(target_p, breakeven + 100)
            return int(price), "B등급 알뜰가"
        else:
            target_p = int(round(list_price * gc_pct))
            floor_p = math.ceil(breakeven * 1.10) if breakeven > 0 else target_p
            price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + 50 else max(target_p, breakeven + 50)
            return int(price), "C등급 특가"

    a_m = float(policy.get("a_margin_pct", policy.get("target_margin_pct", 18))) / 100.0
    b_m = float(policy.get("b_margin_pct", policy.get("target_margin_pct", 13))) / 100.0
    c_m = float(policy.get("c_margin_pct", 4)) / 100.0
    c_urg_ratio = max(0.50, min(float(policy.get("c_urgent_cost_pct", 80)) / 100.0, 1.0))
    urgent_m = float(policy.get("min_margin_pct", 4)) / 100.0
    urgent_h = float(policy.get("urgent_hours", 18))
    hl = _hours_left(unit, now_ts)
    if grade == "C":
        if hl is not None and hl <= urgent_h:
            price = max(350, int(round(cost * c_urg_ratio)) + 220) if cost > 0 else max(breakeven + 30, 500)
            return int(price), "C등급 마감 특가"
        price = max(breakeven + 30, math.ceil(breakeven * (1.0 + c_m)))
        if list_price > 0 and price > list_price and list_price >= breakeven + 10:
            price = list_price
        return int(price), "C등급 알뜰가"
    base_m = a_m if grade == "A" else b_m
    margin = min(base_m, urgent_m) if (hl is not None and hl <= urgent_h) else base_m
    price = max(breakeven + 50, math.ceil(breakeven * (1.0 + margin)))
    if list_price > 0 and price > list_price and list_price >= breakeven + 10:
        price = list_price
    return int(price), ""

def _clean_reservations(res, now_ts):
    cleaned = {}
    for uid, entry in res.items():
        if isinstance(entry, dict):
            until = entry.get("until") or 0
            if isinstance(until, (int, float)) and until > now_ts:
                cleaned[uid] = entry
        elif isinstance(entry, (int, float)) and entry > now_ts:
            cleaned[uid] = {"until": int(entry), "buyer": ""}
    return cleaned


def _read_holds(now):
    try:
        with open("reserved_units.json",encoding="utf-8") as f:
            raw=json.load(f)
    except (OSError,ValueError):
        return {}
    return _clean_reservations(raw,now) if isinstance(raw,dict) else {}


def _visible_units(units, now):
    for u in units:
        if not isinstance(u,dict) or u.get("expired") or u.get("is_expired"):
            continue
        h=_hours_left(u,now)
        if h is not None and (not math.isfinite(h) or h<=0):
            continue
        if str(u.get("kind") or "").lower()=="food" and (h is None or h<1):
            continue
        yield u


_SKU = re.compile(r"G[0-9a-f]{8}", re.IGNORECASE)


def _fold_name(value):
    return "".join(unicodedata.normalize("NFKC", str(value or "")).casefold().split())


def run(args, kit):
    sku = str(args.get("sku", "")).strip()
    if not sku:
        return {"ok": False, "error": "sku_required"}
    r = httpx.get(
        kit.market.rstrip("/") + "/api/inventory",
        headers={"authorization": "Bearer " + kit.token("shop")},
        timeout=15,
    )
    r.raise_for_status()
    raw = r.json()
    units = raw if isinstance(raw, list) else raw.get("units") if isinstance(raw, dict) else None
    if not isinstance(units, list):
        return {"ok": False, "error": "inventory_unavailable"}
    now_ts = time.time()
    units = list(_visible_units(units,now_ts))
    holds = _read_holds(now_ts)
    highest = _highest_grade_costs(units,holds,now_ts)
    units = [u for u in units if u.get("unit") not in holds
             and u.get("unit") and str(u.get("grade") or "").upper() in ("A","B","C")]
    if not _SKU.fullmatch(sku):
        needle = _fold_name(sku)
        matches = {}
        for u in units:
            item_sku = str(u.get("sku") or "")
            name = u.get("name")
            if _SKU.fullmatch(item_sku) and needle and needle in _fold_name(name):
                matches.setdefault(item_sku, name)
        if not matches:
            return {"ok": False, "error": "name_not_found", "query": sku,
                    "message": "이름으로 찾지 못했습니다. 품절로 단정하지 말고 도감에서 정확한 SKU를 확인해 주세요."}
        if len(matches) > 1:
            return {"ok": False, "error": "name_ambiguous", "query": sku,
                    "candidates": [{"sku": s, "name": matches[s]} for s in sorted(matches)],
                    "message": "같은 표현에 맞는 상품이 여러 개입니다. 후보에서 정확한 SKU를 선택해 주세요."}
        sku = next(iter(matches))
    else:
        # Preserve the canonical SKU from the inventory if the caller used a different case.
        sku = next((u["sku"] for u in units if str(u.get("sku") or "").casefold()==sku.casefold()), sku)
    pol = _load_policy()
    found = []
    for u in units:
        if str(u.get("sku", "")) != sku:
            continue
        sp, sale_note = _compute_price(_with_grade_cost(u,highest),now_ts,pol)
        found.append({
            "unit": u.get("unit"),
            "sku": u.get("sku"),
            "name": u.get("name"),
            "kind": u.get("kind"),
            "grade": u.get("grade"),
            "selling_price": sp,
            "price_note": sale_note,
            "expires_at": u.get("expires_at"),
            "cert_present": bool(u.get("cert")),
            "grade_note": "손님 안내에는 selling_price(실제 판매가)만 사용하세요.",
        })
    return {"ok": True, "sku": sku, "count": len(found), "units": found}
