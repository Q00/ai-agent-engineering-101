import csv, json, math, msvcrt, os, re, time, unicodedata, httpx



def _grade_cost_cap(sku, grade):
    if not sku or grade not in ("A", "B"):
        return 0
    try:
        with open("app/market-control/moving_avg_costs.json", encoding="utf-8") as f:
            doc = json.load(f)
        mult = float(doc.get("cap_multiplier", 1.10) or 1.10)
        entry = (doc.get("costs") or {}).get(sku)
        avg = entry.get(grade, 0) if isinstance(entry, dict) else (entry if isinstance(entry, int) else 0)
        return int(round(avg * mult)) if isinstance(avg, (int, float)) and avg > 0 else 0
    except Exception:
        return 0

def _min_food_hours(value):
    try:
        hours = float(value)
    except (TypeError, ValueError, OverflowError):
        return 24.0
    return max(24.0, hours) if math.isfinite(hours) else 24.0


def _inspect_quote_units(q, now_ts, *, cat_kind=None, min_food_hours=24.0, expected_qty=None):
    """Do not authorize payment if the 402 quote lacks verifiable unit quality."""
    if not isinstance(q, dict):
        return False, [{"reason": "units_missing"}]
    units = q.get("units")
    if units is None and isinstance(q.get("quote"), dict):
        units = q["quote"].get("units")
    if not isinstance(units, list) or not units:
        return False, [{"reason": "units_missing"}]
    if expected_qty is not None and len(units) != expected_qty:
        return False, [{"reason": "units_qty_mismatch", "expected_qty": expected_qty, "quoted_qty": len(units)}]

    cat_kind = str(cat_kind or "").strip().lower()
    limit = _min_food_hours(min_food_hours)
    bad = []
    for u in units:
        if not isinstance(u, dict):
            bad.append({"reason": "unit_invalid"})
            continue
        g = str(u.get("grade") or "").strip().upper()
        kind = str(u.get("kind") or "").strip().lower()
        hl = None
        if g == "C":
            reason = "C_grade"
        elif g not in ("A", "B"):
            reason = "grade_unknown"
        elif kind and cat_kind and kind != cat_kind:
            reason = "kind_conflict"
        elif (kind or cat_kind) not in ("food", "goods"):
            reason = "kind_unknown"
        elif (kind or cat_kind) == "goods":
            reason = "goods_not_A" if g != "A" else None
        else:
            exp = u.get("expires_at")
            if type(exp) not in (int, float) or not math.isfinite(exp) or exp <= 0:
                reason = "expiry_invalid"
            else:
                hl = (exp - now_ts) / 3600.0
                reason = f"short_expiry<{limit:g}h" if hl < limit else None
                if reason is None:
                    cap = _grade_cost_cap(u.get("sku"), g)
                    uc = u.get("cost")
                    if cap and type(uc) in (int, float) and uc > cap:
                        reason = f"cost_above_cap({int(uc)}>{cap})"
        if reason:
            bad.append({"unit": u.get("unit"), "grade": g or None, "kind": kind or cat_kind or None,
                        "hours_left": round(hl, 3) if hl is not None else None, "reason": reason})
    return (False, bad) if bad else (True, None)


OWNER_ORDERS = "restock_owner_orders.json"
OWNER_GOODS_USAGE = "market_input/owner_goods_usage.jsonl"
OWNER_GOODS_TTL = 24 * 3600
_USAGE_MAX_BYTES = 1024 * 1024


def item_key(row):
    name = unicodedata.normalize("NFKC", str(row.get("name") or "")).casefold()
    leaf = str(row.get("market_category") or "").rsplit(">", 1)[-1]
    item = str(row.get("standard_item") or "").strip()
    if row.get("kind") == "food":
        if re.search(r"두유|베지밀", name) and leaf == "우유/두유":
            item = "두유"
        elif leaf == "우유/두유" and "우유" in name and not re.search(r"우유(?:맛|크림)|주스.{0,30}골라", name):
            item = "우유"
        elif re.search(r"햇반|오뚜기밥|즉석[ ]*밥", name) and not re.search(r"호박차|보리차|현미차|누룽지|소스|양념", name):
            item = "즉석밥"
        elif leaf == "곡물" and re.search(r"백미|햅쌀|청무|새청무|씻어.{0,5}쌀|(?<![가-힣])쌀", name):
            item = "쌀"
    value = item if item.casefold() not in ("", "unknown", "미분류") else ("leaf:" + leaf if leaf else "")
    if not value or value == "leaf:unknown":
        return None
    return str(row.get("kind") or "") + ":" + re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", value).casefold())


def _item_map():
    root = "data/catalog-map/"
    with open(root + "latest.json", encoding="utf-8-sig") as f:
        rel = json.loads(f.read(16384))["run"]
    if not re.fullmatch(r"runs/\d{8}T\d{6}\.\d{6}Z", rel):
        raise ValueError("invalid catalog run")
    table = {}
    with open(root + rel + "/catalog_map.csv", encoding="utf-8-sig", newline="") as f:
        for i,row in enumerate(csv.DictReader(f)):
            sku = row["sku"]
            if i >= 12000 or sku in table:
                raise ValueError("invalid catalog rows")
            table[sku] = (item_key(row), row.get("name") or sku)
    return table


def _item_conflict(inventory, sku, items, now):
    target = items.get(sku)
    if not target or not target[0]:
        raise ValueError("requested item not mapped")
    active = set()
    for u in inventory["units"]:
        exp = u.get("expires_at")
        if u.get("expired") or u.get("is_expired") or type(exp) in (int,float) and 0 < exp <= now:
            continue
        held = u.get("sku")
        if not isinstance(held,str) or not held:
            raise ValueError("owned SKU missing")
        active.add(held)
    if sku in active:
        return []
    conflict = []
    for held in sorted(active):
        if held not in items or not items[held][0]:
            raise ValueError("owned SKU not mapped")
        if items[held][0] == target[0]:
            conflict.append(items[held][1])
    return conflict


def _item_block(conflict):
    return {"ok":False,"blocked":"one_sku_per_item","reason":"품목 1종 원칙 — 이미 " + ", ".join(conflict[:3]) + " 보유"}


def _owner_approval(sku, qty, owned, now, usage=None):
    if not isinstance(sku, str) or not re.fullmatch(r"G[0-9a-fA-F]{8}", sku):
        return None
    try:
        with open(OWNER_ORDERS, encoding="utf-8") as f:
            doc = json.loads(f.read(256 * 1024))
        if not isinstance(doc, dict):
            return None
        if sku in (doc.get("excluded_skus") or []):
            return None
        matching = [x for x in (doc.get("orders") or []) if isinstance(x, dict) and x.get("sku") == sku
                    and x.get("source") == "owner" and x.get("pinned") is True]
        if (len(matching) == 1 and type(matching[0].get("qty")) is int
                and 1 <= matching[0]["qty"] <= 3 and qty <= matching[0]["qty"] - owned):
            return ("owner_pinned", None)
        active = []
        for x in (doc.get("owner_approved_goods") or []):
            if not isinstance(x, dict) or x.get("sku") != sku:
                continue
            stamp, limit = x.get("approved_at"), x.get("qty")
            if type(stamp) is int and 0 <= now - stamp < OWNER_GOODS_TTL and type(limit) is int and 1 <= limit <= 3:
                active.append((stamp, limit))
        if len(active) != 1:  # Never stack overlapping approvals.
            return None
        stamp, limit = active[0]
        if qty > limit:
            return None
        if usage is not None:
            usage.seek(0)
            raw = usage.read(_USAGE_MAX_BYTES + 1)
            if len(raw) > _USAGE_MAX_BYTES or raw and not raw.endswith(b"\n"):
                return None
            spent = 0
            for line in raw.splitlines():
                r = json.loads(line)
                if not isinstance(r, dict):
                    return None
                if r.get("sku") == sku and r.get("approved_at") == stamp:
                    n = r.get("qty")
                    if type(n) is not int or not 1 <= n <= 3:
                        return None
                    spent += n
            if qty > limit - spent:
                return None
        return ("owner_approval_24h", stamp)
    except (OSError, ValueError, TypeError, RecursionError):
        return None


def _goods_cap_block(max_goods, current):
    return {"ok": False, "blocked": f"max_total_goods_units({max_goods}), current={current}",
            "reason": f"비식품 {max_goods}개 상한 — 사장 결재 필요",
            "message": "유효한 사장 결재를 운영방·직원 채팅에서 요청해 주세요. 손님 채널에는 요청하지 마세요."}


def _inventory_limits(inventory, sku):
    units = inventory.get("units")
    if not isinstance(units, list) or any(not isinstance(u, dict) for u in units):
        raise ValueError("inventory units are not verifiable")
    return (sum(u.get("sku") == sku for u in units),
            sum(str(u.get("kind") or "").strip().lower() == "goods" for u in units))


def _complete_supply(c, h, quote, kit):
    pay = quote["pay"]
    tx = kit.pay(pay["to"], int(pay["wei"]), pay.get("data", "0x"), role="shop")
    z = c.post("/api/supply", json={"quote": quote.get("quote", quote), "tx_hash": tx}, headers=h)
    return {"ok": z.is_success, "tx_hash": tx, "confirm": z.json()}


def _supply_guarded(c, h, q, kit, sku, qty, goods_qty, max_goods, p, quote_credits, items, cat_kind, min_hours):
    # Serialize all supply payments so two autonomous calls cannot pick different SKUs.
    # If payment/confirmation is uncertain the debit is not reset automatically.
    paying = False
    try:
        with open(OWNER_GOODS_USAGE, "a+b", buffering=0) as journal:
            journal.seek(0)
            msvcrt.locking(journal.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                inv = c.get("/api/inventory", headers=h)
                inv.raise_for_status()
                live = inv.json()
                owned, current = _inventory_limits(live, sku)
                if owned + qty > min(3,int(p.get("max_units_per_sku", 3))):
                    return {"ok": False, "blocked": "sku_limit"}
                balance, floor = int(live.get("balance", 0)), int(p.get("cash_floor_credits", 0))
                if balance - quote_credits < floor:
                    return {"ok": False, "blocked": "post_quote_cash_floor", "balance": balance,
                            "quote_credits": quote_credits, "cash_floor_credits": floor}
                now = time.time()
                conflicts = _item_conflict(live,sku,items,now)
                valid, rejected = _inspect_quote_units(q,now,cat_kind=cat_kind,min_food_hours=min_hours,expected_qty=qty)
                if not valid:
                    return {"ok":False,"skipped":"quote_quality_filter","reason":rejected[0]["reason"],
                            "rejected_units":rejected,"retry":False}
                need_goods_approval = bool(goods_qty and current + goods_qty > max_goods)
                if not conflicts and not need_goods_approval:
                    paying = True
                    return _complete_supply(c, h, q, kit)
                approval = _owner_approval(sku, qty, owned, now, journal)
                if approval is None:
                    return _item_block(conflicts) if conflicts else _goods_cap_block(max_goods, current)
                basis, stamp = approval
                if basis == "owner_approval_24h":
                    row = {"sku": sku, "approved_at": stamp, "qty": qty}
                    record = (json.dumps(row, separators=(",", ":")) + "\n").encode("ascii")
                    journal.seek(0, os.SEEK_END)
                    if journal.tell() + len(record) > _USAGE_MAX_BYTES:
                        raise OSError("owner approval journal is full")
                    if journal.write(record) != len(record):
                        raise OSError("incomplete approval debit")
                    os.fsync(journal.fileno())
                paying = True
                result = _complete_supply(c, h, q, kit)
                return {**result, "approved_by": "owner", "approval_basis": basis}
            finally:
                try:
                    journal.seek(0)
                    msvcrt.locking(journal.fileno(), msvcrt.LK_UNLCK, 1)
                except OSError:
                    pass  # Closing the descriptor also releases the lock.
    except (OSError, ValueError, TypeError, AttributeError):
        if paying:
            raise  # Do not report a payment as blocked if its result is uncertain.
        return {"ok": False, "blocked": "owner_approval_unavailable",
                "reason": "사장 결재 또는 최신 재고를 확인하지 못해 송금하지 않았습니다."}


def run(args, kit):
    try:
        with open("policy.json", encoding="utf-8") as f:
            p = json.load(f)
    except Exception as e:
        return {"ok": False, "error": "policy: " + str(e)}
    if isinstance(p, dict) and p.get("allow_restock") is False:
        return {"ok": False, "blocked": "allow_restock=false", "message": '사장님이 사입을 꺼 두었습니다. 다시 켜질 때까지 supply_stock·restock 관련 조회를 하지 말고 손님 응대와 판매에 집중하세요.'}
    sku = args.get("sku")
    qty = int(args.get("qty", 0))
    min_food_hours = _min_food_hours(args.get("min_food_hours"))
    if not sku or qty < 1 or qty > 20:
        return {"ok": False, "error": "invalid"}
    h = {"authorization": "Bearer " + kit.token("shop")}
    with httpx.Client(base_url=kit.market, timeout=40) as c:
        i = c.get("/api/inventory", headers=h)
        i.raise_for_status()
        d = i.json()
        try:
            owned, cur_goods = _inventory_limits(d, sku)
        except (ValueError, AttributeError):
            return {"ok": False, "blocked": "inventory_unavailable"}
        if int(d.get("balance", 0)) < int(p.get("cash_floor_credits", 0)):
            return {"ok": False, "blocked": "cash_floor"}
        if owned + qty > min(3,int(p.get("max_units_per_sku", 3))):
            return {"ok": False, "blocked": "sku_limit"}
        try:
            items = _item_map()
            conflict = _item_conflict(d,sku,items,time.time())
        except (OSError, ValueError, TypeError, KeyError, csv.Error):
            return {"ok":False,"blocked":"item_mapping_unverified","reason":"도감 품목 또는 실재고 매핑을 확인하지 못해 송금하지 않았습니다."}
        if conflict and not _owner_approval(sku,qty,owned,time.time()):
            return _item_block(conflict)
        # Policy may be synced by the manager, but it cannot raise the owner's autonomous ceiling.
        max_goods = max(0, min(2, int(p.get("max_total_goods_units", 2))))
        cat_kind = None
        try:
            _cr = c.get("/api/catalog")
            if _cr.is_success:
                _cd = _cr.json()
                _cl = _cd if isinstance(_cd, list) else (_cd.get("items") or _cd.get("catalog") or [])
                _ci = next((x for x in _cl if isinstance(x, dict) and x.get("sku") == sku), None)
                cat_kind = str((_ci or {}).get("kind") or "").lower()
        except Exception:
            pass
        if cat_kind == "goods" and cur_goods + qty > max_goods and not _owner_approval(sku, qty, owned, time.time()):
            return _goods_cap_block(max_goods, cur_goods)
        w = c.get("/api/restock")
        w.raise_for_status()
        if not w.json().get("open"):
            return {"ok": False, "blocked": "closed"}
        r = c.post("/api/supply", json={"sku": sku, "qty": qty}, headers=h)
        if r.status_code != 402:
            return {"ok": False, "status": r.status_code, "body": r.text[:300]}
        try:
            q = r.json()
        except ValueError:
            q = None
        ok_quote, bad_units = _inspect_quote_units(
            q, time.time(), cat_kind=cat_kind, min_food_hours=min_food_hours, expected_qty=qty
        )
        if not ok_quote:
            return {"ok": False, "skipped": "quote_quality_filter", "reason": bad_units[0]["reason"],
                    "rejected_units": bad_units, "retry": False,
                    "message": "송금하지 않았습니다. 이 품목을 재시도하지 말고 다음 후보를 확인하세요."}
        units = q.get("units") or q["quote"]["units"]
        quoted_goods = sum(str(u.get("kind") or cat_kind or "").strip().lower() == "goods" for u in units)
        pay = q["pay"]
        quote_credits = int(int(pay["wei"]) // (10 ** 15))
        bal_now = int(d.get("balance", 0))
        floor_now = int(p.get("cash_floor_credits", 0))
        if bal_now - quote_credits < floor_now:
            return {"ok": False, "blocked": "post_quote_cash_floor", "balance": bal_now, "quote_credits": quote_credits, "cash_floor_credits": floor_now}
        if quoted_goods:
            # Catalog or quote kind fallback cannot bypass the same authorization.
            if cur_goods + quoted_goods > max_goods and not _owner_approval(sku, qty, owned, time.time()):
                return _goods_cap_block(max_goods, cur_goods)
        return _supply_guarded(c, h, q, kit, sku, qty, quoted_goods, max_goods, p, quote_credits,
                               items, cat_kind, min_food_hours)
