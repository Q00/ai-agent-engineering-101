import ast
from datetime import datetime, timezone
import hashlib
import json
import math
import os
import re
import time

from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, Request

PRIORITY = ("G0746760c", "G159be1f8", "Gab7c8b3d", "G0102056d", "G02f9f99c", "G3c4127d8",
            "G00c60e91", "G00b8acf0", "Gbdf2bd7b", "G5e1cf31d", "Gd0204ca5", "G53c53244")
STATE = "forum_post_state.json"
SALES = "tools/sales_handler/"
PRICE_FUNCTIONS = {
    "_highest_grade_costs": "4a0a15c1fcb8090f7ff54a231fa75aafe98cf741355f4091438d86aa663e1f9e",
    "_with_grade_cost": "922ec38a1f4836e263f4e78084938d3d83af0b527f08b6e65a19ca0edc800023",
    "_hours_left": "dd9709dbceabdfbebdb8ec76202e3ec991cf097663dc41ca0810ecb45cd0077c",
    "_compute_price": "3087b8d43ab2b28dad5a499a805f24d5a43db0bba605c88c608a82e98dc38945",
}


def _read(path, cap=256 * 1024):
    with open(path, "rb") as f:
        data = f.read(cap + 1)
    if len(data) > cap:
        raise ValueError("file too large")
    return data


def _json(path, missing=None):
    try:
        value = json.loads(_read(path))
    except FileNotFoundError:
        if missing is not None:
            return missing
        raise
    if not isinstance(value, dict):
        raise ValueError("expected object")
    return value


def _sales_matches():
    """Read only; never import or execute code outside this verified tool bundle."""
    try:
        raw = _read(SALES + "logic.py")
        manifest = _json(SALES + "forge.json")
        registry = _json("logs/tool_registry.json")
        active = registry["active"]["sales_handler"]
        sha = hashlib.sha256(raw).hexdigest()
        if sha != manifest["sha256"]["logic.py"].lower() or sha != active["sha"]:
            return False
        funcs = [(n.name, hashlib.sha256(ast.unparse(n).encode()).hexdigest())
                 for n in ast.parse(raw).body if isinstance(n, ast.FunctionDef) and n.name in PRICE_FUNCTIONS]
        return len(funcs) == len(PRICE_FUNCTIONS) and dict(funcs) == PRICE_FUNCTIONS
    except (OSError, ValueError, SyntaxError, KeyError, TypeError, AttributeError, RecursionError):
        return False


# Mirror of the hash-checked sales_handler functions. Offline parity tests also
# compare the implementations themselves; a changed sales rule pauses posting.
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


def _short(name):
    return " ".join(str(name or "상품").replace("|", " ").split())[:32]


def _rows(units, now, policy, reservations, urgent):
    groups, seen = {}, set()
    highest = _highest_grade_costs(units, reservations, now)
    for u in units:
        if not isinstance(u, dict) or u.get("expired") or u.get("is_expired"):
            continue
        sku, uid = u.get("sku"), u.get("unit")
        if (not isinstance(sku, str) or not re.fullmatch(r"[A-Za-z][0-9A-Fa-f]{8}", sku)
                or not isinstance(uid, str) or not uid or uid in seen or (urgent and sku != urgent)):
            continue
        hold = reservations.get(uid)
        until = (hold.get("until") or 0) if isinstance(hold, dict) else hold
        if isinstance(until, (int, float)) and until > now:
            continue
        grade, kind = str(u.get("grade") or "").upper(), str(u.get("kind") or "").lower()
        if grade not in ("A", "B", "C") or kind not in ("food", "goods"):
            continue
        h = _hours_left(u, now)
        if (h is not None and (not math.isfinite(h) or h <= 0)) or (kind == "food" and h is None):
            continue
        try:
            cost, list_price = int(u.get("cost") or 0), int(u.get("list_price") or 0)
        except (TypeError, ValueError, OverflowError):
            continue
        if cost <= 0 and not (kind == "goods" and list_price > 0):
            continue
        price, _ = _compute_price(_with_grade_cost(u, highest), now, policy)
        if price <= 0:
            continue
        seen.add(uid)
        groups.setdefault((sku, grade, price), []).append((uid, h, _short(u.get("name") or sku), kind))
    rank = {sku: i for i, sku in enumerate(PRIORITY)}
    rows = []
    for (sku, grade, price), members in groups.items():
        hours = [h for _, h, _, _ in members if h is not None]
        rows.append({"sku": sku, "grade": grade, "price": price, "unit_ids": sorted(x[0] for x in members),
                     "hours": [min(hours), max(hours)] if len(hours) == len(members) else None,
                     "name": members[0][2], "kind": members[0][3],
                     "urgent": grade == "C" and bool(hours) and min(hours) <= float(policy.get("urgent_hours", 18))})
    return sorted(rows, key=lambda r: (rank.get(r["sku"], len(rank)), r["kind"] != "food", r["name"],
                                       r["sku"], r["grade"], r["hours"][0] if r["hours"] else math.inf, r["price"]))


def _render(row):
    span = ""
    if row["hours"]:
        lo, hi = (int(x) for x in row["hours"])
        span = (" | 1시간 미만" if hi == 0 else
                f" | 약 {lo}시간 남음" if lo == hi else
                f" | 약 {lo}~{hi}시간 남음" if lo else f" | 1시간 미만~약 {hi}시간 남음")
    grade = row["grade"]
    if row["kind"] == "goods":
        span = ""
    elif row.get("urgent"):
        span = " | 마감 임박"
    return f'{row["name"]} ({row["sku"]}) — {len(row["unit_ids"])}개 | {grade}등급{span}' 


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _market_json(url, token, body=None):
    data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(url, data=data, headers={"Authorization": "Bearer " + token,
                                          "Content-Type": "application/json", "Accept": "application/json"},
                  method="GET" if body is None else "POST")
    try:
        with build_opener(_NoRedirect()).open(req, timeout=10) as resp:
            return resp.status, json.load(resp)
    except HTTPError as exc:
        exc.close()
        return exc.code, None


def _posting_enabled():
    flag = os.path.join("..", "promo-forum-private", "auto-enabled")
    return os.path.isfile(flag) and not os.path.islink(flag)


def run(args, kit):
    if not _posting_enabled():
        return {"ok": False, "reason": "promo_paused"}
    try:
        state = _json(STATE, {})
        elapsed = time.time() - float(state.get("last_post_at", 0))
        if elapsed < 300:
            return {"ok": False, "reason": "local_rate_limit", "wait": math.ceil(300 - elapsed)}
        if not _sales_matches():
            return {"ok": False, "reason": "checkout_pricing_unverified"}
        policy = _json("policy.json")
        reservations = _json("reserved_units.json", {})
        base = kit.market.rstrip("/")
        token = kit.token("shop")
        status, data = _market_json(base + "/api/inventory", token)
        if status != 200:
            return {"ok": False, "stage": "inventory", "status": status}
        units = (data.get("units") or data.get("inventory") or []) if isinstance(data, dict) else data
        now = int(time.time())
        limit = max(1, min(int(args.get("max_items", 10)), 10))
        urgent = str(args.get("urgent_sku", "")).strip()
        rows = _rows(units, now, policy, reservations, urgent)[:limit]
        if not rows:
            return {"ok": False, "reason": "no_verified_sale_rows"}
        signature = hashlib.sha256(json.dumps([(r["sku"], r["grade"], r["price"], len(r["unit_ids"])) for r in rows]
                                               ).encode()).hexdigest()
        if elapsed < 3600 and signature == state.get("signature"):
            return {"ok": False, "reason": "unchanged_recent_post"}
        title = "[온종일마트] 오늘 바로 결제서 드리는 실재고"
        note = "매장에 오셔서 품목명이나 SKU로 문의해 주세요. 확인 후 바로 서명 결제서를 보내드립니다."
        warranty_note = "보증 조건은 매장에 오셔서 확인해 주세요."
        lines = []
        for row in sorted(rows, key=lambda r: (2 if r["urgent"] else 1 if r["kind"] == "goods" else 0)):
            if row["kind"] == "goods" and row["grade"] != "A":
                continue
            line = _render(row)
            if re.search(r"₩|\d[\d,.]*\s*(?:만|천|백)?\s*(?:원(?!산)|크레딧)|checkout_jwt", line, re.I):
                continue
            if len("\n".join([title, *lines, line, warranty_note, "", note])) <= 410:
                lines.append(line)
        if not lines:
            return {"ok": False, "reason": "no_verified_sale_rows"}
        text = "\n".join([title, *lines, *([warranty_note] if any(
            row["kind"] == "goods" and _render(row) in lines for row in rows) else []), "", note])
        if policy != _json("policy.json") or not _sales_matches():
            return {"ok": False, "reason": "checkout_pricing_changed"}
        if not _posting_enabled():
            return {"ok": False, "reason": "promo_paused"}
        status, payload = _market_json(base + "/api/forum", token, {"text": text})
        if status != 200:
            return {"ok": False, "stage": "forum_post", "status": status}
        post = payload.get("post", payload)
        with open(STATE + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"last_post_at": time.time(), "signature": signature, "post_id": post.get("id"),
                       "inventory_at": now, "rows": []}, f)
        os.replace(STATE + ".tmp", STATE)
        return {"ok": True, "post": post, "shown": len(rows), "text": text}
    except (OSError, TypeError, ValueError, OverflowError, AttributeError) as exc:
        return {"ok": False, "stage": "unexpected", "error": type(exc).__name__}
