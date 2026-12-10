"""Pure Harness sales_handler: deterministic cert, pricing, 120s reservation, and JWT checkout."""
import contextvars
import hashlib
import json
import math
import os
import re
import time
import urllib.request
import uuid

RESERVE_FILE = "reserved_units.json"
RESERVE_TMP = RESERVE_FILE + ".tmp"
CHECKOUT_AUDIT = "logs/checkout_audit.jsonl"
POLICY_FILE = "policy.json"
RESERVE_TTL = 120
QUOTE_PROTOCOL = 1
_SHOP_SNAPSHOT = "app/market-control/sales_inventory_snapshot.json"
_SHOP_SNAPSHOT_TMP = _SHOP_SNAPSHOT + ".tmp"
_SHOP_SNAPSHOT_LOG = "logs/sales_inventory_snapshot.log"
_CHECKOUT_GUIDE = "결제는 가게 이름(온종일마트)만 지정하시면 첨부한 결제서로 진행됩니다."

# Kept literal for Aquarium Tool Forge Worker AST compatibility
SKU_KEYS = [
    ('G59e3e5ff', ('청소기', '싸이킹', 'c40sfht', '진공청소기')),
    ('G0102056d', ('김수미',)),
    ('G02f9f99c', ('한상궁', '총각김치', '김치')),
    ('Gab7c8b3d', ('계란', '달걀', '유정란', '난각')),
    ('G159be1f8', ('취나물',)),
    ('Gd0204ca5', ('연두부', '두부')),
    ('G53c53244', ('두유',)),
    ('G0033fd0a', ('갈비탕',)),
    ('G5e1cf31d', ('그릭요거트', '요거트', '요구르트')),
    ('G3c4127d8', ('백미', '햅쌀', '쌀')),
    ('G0746760c', ('둥굴레차', '둥굴레')),
]

_SKU_RE = re.compile(r"G[0-9a-f]{8}", re.I)
_REFUSE_CHECKOUT_RE = re.compile(
    r"(?:결제서|checkout(?:_jwt)?)[^.!?\n]{0,20}(?:보내지|발급하지|발행하지|첨부하지)\s*(?:마|말)|가격만\s*알려",
    re.I,
)
_EXPLICIT_GRADE_RE = re.compile(r"(?<![A-Za-z])([ABC])\s*등급", re.I)

_REG_BUYER = contextvars.ContextVar("reg_buyer", default=0)
_REG_CACHE = [0.0, {}]
_MAVG_CACHE = [0.0, {}]


def _now() -> int:
    return int(time.time())


def _read_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


def _write_json_atomic(path: str, tmp: str, data) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(raw)
    os.replace(tmp, path)


def _hours_left(unit: dict, now_ts: int):
    hl = unit.get("hours_left")
    if isinstance(hl, (int, float)) and math.isfinite(hl):
        return float(hl)
    exp = unit.get("expires_at")
    if isinstance(exp, (int, float)) and math.isfinite(exp) and exp > 0:
        return (float(exp) - float(now_ts)) / 3600.0
    return None


def _clean_reservations(res: dict, now_ts: int) -> dict:
    if not isinstance(res, dict):
        return {}
    return {
        k: v for k, v in res.items()
        if isinstance(v, dict) and isinstance(v.get("until"), (int, float)) and v["until"] > now_ts
    }


def _highest_grade_costs(units: list, holds: dict, now_ts: int) -> dict:
    out = {}
    for u in units:
        if u.get("unit") in holds:
            continue
        sku = u.get("sku")
        grade = str(u.get("grade") or "").upper()
        cost = u.get("cost")
        if sku and grade in ("A", "B", "C") and isinstance(cost, int) and cost > 0:
            key = (sku, grade)
            if cost > out.get(key, 0):
                out[key] = cost
    return out


def _with_grade_cost(unit: dict, highest: dict) -> dict:
    key = (unit.get("sku"), str(unit.get("grade") or "").upper())
    hc = highest.get(key, 0)
    if hc > int(unit.get("cost") or 0):
        return dict(unit, cost=hc)
    return unit


def _reg_lookup(buyer: str) -> int:
    if not buyer:
        return 0
    t = time.time()
    if t - _REG_CACHE[0] > 60:
        _REG_CACHE[:] = [t, _read_json("app/market-control/regular_buyers.json", {})]
    return int(_REG_CACHE[1].get(buyer, 0) or 0)


def _reg_disc(price: int, grade: str, is_food: bool, cost: int = 0):
    if _REG_BUYER.get() < 1 or grade not in ("A", "B") or not is_food or type(price) is not int:
        return price, 0
    discounted = min(price, max(round(price * 0.97), math.ceil(cost * 1.02) if cost > 0 else 1))
    return discounted, int(discounted < price)


def _mavg_cost(sku: str, grade: str) -> int:
    if not sku or grade not in ("A", "B"):
        return 0
    t = time.time()
    if t - _MAVG_CACHE[0] > 300:
        _MAVG_CACHE[:] = [t, (_read_json("app/market-control/moving_avg_costs.json", {}).get("costs") or {})]
    v = _MAVG_CACHE[1].get(sku)
    if isinstance(v, dict):
        v = v.get(grade, 0)
    return v if type(v) is int and v > 0 else 0


def _baseline_compute_price(unit: dict, now_ts: int, policy: dict):
    cost = int(unit.get("cost") or 0)
    list_price = int(unit.get("list_price") or 0)
    breakeven = math.ceil((cost + 210) / 0.99) if cost > 0 else 0
    grade = str(unit.get("grade") or "").upper()
    kind = str(unit.get("kind") or "").lower()
    if kind == "goods" and list_price > 0:
        pcts = {
            "A": (float(policy.get("goods_a_list_pct", 94)) / 100.0, 1.45, 100, "정가 대비 알뜰가 (보관 포함)"),
            "B": (float(policy.get("goods_b_list_pct", 83)) / 100.0, 1.25, 100, "B등급 알뜰가"),
            "C": (float(policy.get("goods_c_list_pct", 70)) / 100.0, 1.10, 50, "C등급 특가"),
        }
        pct, mult, pad, label = pcts.get(grade, pcts["C"])
        target_p = int(round(list_price * pct))
        floor_p = math.ceil(breakeven * mult) if breakeven > 0 else target_p
        price = min(list_price, max(target_p, floor_p)) if list_price >= breakeven + pad else max(target_p, breakeven + pad)
        return int(price), label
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


def _compute_price(unit: dict, now_ts: int, policy: dict, reg: int = 1):
    kind = str(unit.get("kind") or "").lower()
    grade = str(unit.get("grade") or "").upper()
    if kind == "food" and grade in ("A", "B"):
        mc = _mavg_cost(unit.get("sku"), grade)
        if mc > int(unit.get("cost") or 0):
            unit = dict(unit, cost=mc)
    ordinary = _baseline_compute_price(unit, now_ts, policy)
    gc = policy.get("goods_clearance_prices")
    if kind == "goods" and grade == "C" and isinstance(gc, dict):
        gp = gc.get(unit.get("sku"))
        if type(gp) is int and gp >= 1000:
            return min(gp, ordinary[0]), "C등급 초특가 청산"
    p, ok = _reg_disc(ordinary[0], grade, bool(reg and kind == "food"), int(unit.get("cost") or 0))
    return (p, "단골 할인 3% 적용") if ok else ordinary


def _snapshot_recent(observed_at: int) -> bool:
    try:
        with open(_SHOP_SNAPSHOT, "r", encoding="utf-8") as f:
            obj = json.load(f)
        old = obj.get("observed_at")
        return type(old) is int and observed_at - old < 60
    except Exception:
        return False


def _snapshot_sales_inventory(units: list, observed_at: int) -> None:
    started = time.monotonic()
    created = False
    try:
        if len(units) > 4000 or _snapshot_recent(observed_at):
            return
        policy = _read_json(POLICY_FILE, {})
        holds = _clean_reservations(_read_json(RESERVE_FILE, {}), observed_at)
        visible = []
        for u in units:
            h = _hours_left(u, observed_at)
            if h is not None and (not math.isfinite(h) or h <= 0):
                continue
            if str(u.get("kind") or "").lower() == "food" and (h is None or h < 1):
                continue
            visible.append((u, h))
        highest = _highest_grade_costs([u for u, _ in visible], holds, observed_at)
        items = {}
        seen = set()
        for u, h in visible:
            sku, uid = u.get("sku"), u.get("unit")
            if not isinstance(sku, str) or not _SKU_RE.fullmatch(sku) or not isinstance(uid, str) or uid in seen:
                continue
            seen.add(uid)
            name = str(u.get("name") or "").replace("[농협] ", "").replace("[반찬천국] ", "")[:34]
            row, grades = items.setdefault(
                sku, ({"sku": sku, "name": name, "count": 0, "ABC": None, "min_h": None, "min_price": None}, [0, 0, 0])
            )
            row["count"] += 1
            if h is not None:
                row["min_h"] = int(h) if row["min_h"] is None else min(row["min_h"], int(h))
            grade = str(u.get("grade") or "").upper()
            if grade not in ("A", "B", "C"):
                continue
            grades["ABC".index(grade)] += 1
            if uid not in holds:
                price, _ = _compute_price(_with_grade_cost(u, highest), observed_at, policy, 0)
                row["min_price"] = price if row["min_price"] is None else min(row["min_price"], price)
        out = []
        for _, (row, grades) in sorted(items.items()):
            if sum(grades) == row["count"]:
                row["ABC"] = "/".join(map(str, grades))
            out.append(row)
        data = {"observed_at": observed_at, "total_skus": len(out), "total_units": sum(x["count"] for x in out), "items": out}
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if time.monotonic() - started >= 0.040:
            return
        with open(_SHOP_SNAPSHOT_TMP, "x", encoding="utf-8") as f:
            created = True
            if _snapshot_recent(observed_at):
                return
            f.write(raw)
        if time.monotonic() - started < 0.040:
            os.replace(_SHOP_SNAPSHOT_TMP, _SHOP_SNAPSHOT)
            created = False
    except FileExistsError:
        pass
    except Exception as exc:
        try:
            if time.monotonic() - started < 0.040:
                with open(_SHOP_SNAPSHOT_LOG, "a", encoding="utf-8") as f:
                    f.write(f"{observed_at} snapshot refresh failed: {type(exc).__name__}\n")
        except Exception:
            pass
    finally:
        if created:
            try:
                os.unlink(_SHOP_SNAPSHOT_TMP)
            except OSError:
                pass


def _fetch_inventory(kit, *, snapshot=True) -> list:
    url = f"{kit.market.rstrip('/')}/api/inventory"
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {kit.token('shop')}"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    observed_at = _now()
    raw = data.get("units", data.get("inventory")) if isinstance(data, dict) else data
    units = (data.get("units") or data.get("inventory") or []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
    result = [
        u for u in units
        if isinstance(u, dict) and u.get("sku") and u.get("unit") and not u.get("expired") and not u.get("is_expired")
    ]
    if snapshot and isinstance(raw, list):
        _snapshot_sales_inventory(result, observed_at)
    return result


def _audit_checkout(now_ts, task, buyer, sku, uid, price, token, payload, artifact_data, reissue=False) -> None:
    try:
        os.makedirs(os.path.dirname(CHECKOUT_AUDIT) or ".", exist_ok=True)
        encoded = token.encode("utf-8")
        audit_sha = hashlib.sha256(encoded).hexdigest()
        artifact_token = artifact_data.get("checkout_jwt")
        row = {
            "ts": now_ts, "task": str(task)[:80], "buyer": str(buyer)[:80],
            "sku": sku, "unit": uid, "price": int(price),
            "jwt_sha256": audit_sha, "jwt_len": len(encoded),
            "data_matches": isinstance(artifact_token, str) and hashlib.sha256(artifact_token.encode("utf-8")).hexdigest() == audit_sha,
            "has_cert": "cert" in payload, "reissue": reissue,
        }
        with open(CHECKOUT_AUDIT, "ab", buffering=0) as f:
            f.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8"))
    except Exception:
        pass


def _recent_checkout(buyer: str, task: str, now_ts: int) -> bool:
    res = _clean_reservations(_read_json(RESERVE_FILE, {}), now_ts)
    return any(v.get("buyer") == buyer and v.get("task") == task for v in res.values())


def _resolve_sku_by_query(query: str, units: list):
    q = query.strip().casefold()
    if not q:
        return None
    hits = {u["sku"] for u in units if isinstance(u.get("sku"), str) and q in str(u.get("name") or "").casefold()}
    if len(hits) == 1:
        return next(iter(hits))
    # Token overlap fallback for manager text-only checkout requests (e.g. "집밥장인 가마솥 순살갈비탕 블랙 700g B등급...")
    q_tokens = {tok for tok in q.replace("/", " ").replace("(", " ").replace(")", " ").split() if len(tok) >= 2}
    if not q_tokens:
        return None
    scored = {}
    for u in units:
        sku = u.get("sku")
        if not isinstance(sku, str) or sku in scored:
            continue
        name = str(u.get("name") or "").casefold()
        n_tokens = {tok for tok in name.replace("/", " ").replace("(", " ").replace(")", " ").split() if len(tok) >= 2}
        score = sum(1 for t in n_tokens if t in q or t in q_tokens)
        if score >= 2:
            scored[sku] = score
    if not scored:
        return None
    best = max(scored.values())
    top = [s for s, sc in scored.items() if sc == best]
    return top[0] if len(top) == 1 else None


def _fail(reason: str) -> dict:
    return {"ok": False, "error": reason, "reason": reason}


def _is_manager_call(args: dict, kit) -> bool:
    return (
        getattr(kit, "waiting_manager", False) is True
        or (isinstance(args.get("_waiting_text"), str) and isinstance(args.get("_waiting_from"), str))
    )


def _parse_checkout_args(args: dict, *, quote_only=False):
    mgr_text = str(args.get("text") or "").strip()
    grade = str(args.get("grade") or "").upper()
    if grade not in ("A", "B", "C") and mgr_text:
        mg = _EXPLICIT_GRADE_RE.findall(mgr_text)
        if len({x.upper() for x in mg}) == 1:
            grade = mg[0].upper()
    qty, ask = args.get("quantity", 1), args.get("price")
    if not quote_only and (type(ask) is not int or ask < 1):
        return None, None, None, None, "합의한 가격(price)을 양의 정수로 지정해 주세요."
    if grade not in ("A", "B", "C") or type(qty) is not int or qty != 1:
        return None, None, None, None, "등급/수량 오류: sku, grade(A/B/C), quantity(1)를 지정해 주세요."
    raw_sku, raw_item = args.get("sku"), args.get("item")
    sku = (
        raw_sku.strip() if isinstance(raw_sku, str) and _SKU_RE.fullmatch(raw_sku.strip())
        else raw_item.strip() if isinstance(raw_item, str) and _SKU_RE.fullmatch(raw_item.strip())
        else None
    )
    if not sku and mgr_text:
        ms = _SKU_RE.findall(mgr_text)
        if len({x.casefold() for x in ms}) == 1:
            sku = ms[0]
    query = (
        args.get("query")
        or (raw_sku.strip() if not sku and isinstance(raw_sku, str) and raw_sku.strip() else None)
        or (raw_item.strip() if not sku and isinstance(raw_item, str) and raw_item.strip() else None)
        or (mgr_text if not sku else None)
    )
    if not (sku or query):
        return None, None, None, None, "SKU/상품명 필요: sku(Gxxxxxxxx), grade(A/B/C), quantity(1)를 지정해 주세요."
    return sku, query, grade, ask, None


def _issue_checkout(args: dict, kit) -> dict:
    task = args.get("task_id")
    text = args.get("_waiting_text")
    buyer = args.get("_waiting_from")
    if not isinstance(task, str) or not task.strip():
        return _fail("Waiting A2A task required.")
    if (
        not _is_manager_call(args, kit)
        or not isinstance(text, str) or not 0 < len(text.strip()) <= 4000
        or not isinstance(buyer, str) or not buyer.strip()
        or (args.get("claimed_from") is not None and buyer != args.get("claimed_from"))
    ):
        return _fail("대기원문 없음")

    mode = args.get("mode", "issue")
    if mode not in ("issue", "quote"):
        return _fail("지원하지 않는 판매 도구 모드입니다.")
    if mode == "quote":
        if args.get("reissue"):
            return _fail("가격 조회와 재발급은 동시에 요청할 수 없습니다.")
        return _price_or_issue(args, kit, order_path=None)
    if _REFUSE_CHECKOUT_RE.search(text):
        return _fail("손님 발급 거절")

    # All verified runner processes share this lock. The OS releases it even when
    # a timed-out runner is killed. No wallet material is written to disk.
    directory = "logs/sales_choices"
    os.makedirs(directory, exist_ok=True)
    with open(directory + "/checkout.lock", "a+b") as lock:
        try:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return _fail("다른 발급을 처리 중입니다. 다시 요청해 주세요.")
        key = hashlib.sha256(json.dumps([buyer, task]).encode()).hexdigest()
        return _price_or_issue(args, kit, directory + "/" + key + ".json")


def _read_book(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            book = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(book, dict):
        raise ValueError("invalid checkout book")
    return book


def _price_or_issue(args, kit, order_path):
    task, buyer, text = args["task_id"], args["_waiting_from"], args["_waiting_text"]
    quote_only = order_path is None
    prior = {} if quote_only else _read_book(order_path)
    retry = args.get("reissue") is True
    if retry and not prior:
        return _fail("이 구매 내역을 확인할 수 없습니다. 원래 결제서를 받은 대화에서 요청해 주세요.")
    if retry:
        args = dict(args)
        if not any(args.get(k) for k in ("sku", "query", "item")):
            args["sku"] = prior["sku"]
        args.setdefault("grade", prior["grade"])
        args.setdefault("price", prior["price"])
    sku, query, grade, ask, err = _parse_checkout_args(args, quote_only=quote_only)
    if err:
        return _fail(err)
    try:
        units = _fetch_inventory(kit, snapshot=False) if quote_only else _fetch_inventory(kit)
    except Exception:
        return _fail("현재 재고를 확인하지 못했습니다.")

    policy = _read_json(POLICY_FILE, {})
    now_ts = _now()
    holds = _clean_reservations(_read_book(RESERVE_FILE), now_ts)
    own = [] if quote_only else [k for k, v in holds.items() if v.get("buyer") == buyer and v.get("task") == task]
    if len(own) > 1 or (own and own[0] != prior.get("unit")):
        return _fail("기존 예약을 하나로 확인하지 못해 추가 발급하지 않았습니다.")
    existing_uid = prior.get("unit")
    highest = _highest_grade_costs(units, holds, now_ts)
    units = [_with_grade_cost(u, highest) for u in units]

    if sku:
        known = {u["sku"] for u in units if isinstance(u.get("sku"), str)}
        sku = next((s for s in known if s.casefold() == sku.casefold()), sku)
    elif query:
        sku = _resolve_sku_by_query(query, units)
        if not sku:
            return _fail("지정한 상품명으로 실물 SKU를 하나로 특정할 수 없습니다.")

    if prior and (prior["sku"], prior["grade"], prior["price"]) != (sku, grade, ask):
        return _fail("이 구매 건의 기존 상품·등급·가격과 일치하지 않습니다.")
    if prior and not own and (not retry or now_ts < prior["until"]):
        return _fail("이 구매 건은 처리된 적이 있습니다. 유효한 예약 없이 중복 발급하지 않습니다.")

    explicit_grades = {g.upper() for g in _EXPLICIT_GRADE_RE.findall(text)}
    if explicit_grades and grade not in explicit_grades:
        return _fail("손님 원문과 지정 등급이 일치하지 않습니다.")

    candidates = []
    for u in units:
        if u.get("sku") != sku or str(u.get("grade") or "").upper() != grade:
            continue
        if existing_uid and u.get("unit") != existing_uid:
            continue
        if (u.get("unit") in holds and u.get("unit") not in own) or u.get("cert") is None or u.get("expired"):
            continue
        hl = _hours_left(u, now_ts)
        if str(u.get("kind") or "").lower() == "food" and (hl is None or hl < 1):
            continue
        candidates.append(u)

    if not candidates:
        return _fail("지정 상품·등급의 판매 가능 실물이 없습니다.")

    if own:
        held = holds[existing_uid]
        if any(held.get(k) != prior[k] for k in ("sku", "grade", "price", "until", "checkout_id")):
            return _fail("기존 결제서와 예약이 일치하지 않습니다.")
        return {"reuse_checkout": prior, "reply": "기존 결제서를 다시 첨부합니다.", "state": "input_required"}

    candidates.sort(key=lambda u: (0 if u.get("unit") == existing_uid else 1, _hours_left(u, now_ts) if _hours_left(u, now_ts) is not None else math.inf, str(u["unit"])))
    chosen = None
    price = 0
    price_note = ""
    for u in candidates:
        p, note = _compute_price(u, now_ts, policy)
        if not quote_only and ask != p:
            continue
        chosen, price, price_note = u, p, note
        break

    if chosen is None:
        return _fail("요청하신 가격 조건과 현재 판매가가 일치하는 실물이 없습니다.")

    if quote_only:
        return {"ok": True, "quote": {"sku": sku, "grade": grade, "quantity": 1, "price": price},
                "note": "현재 견적입니다. 결제서를 발급하거나 재고를 예약하지 않았습니다."}

    uid = str(chosen["unit"])
    name = str(chosen.get("name") or sku)
    hl = _hours_left(chosen, now_ts)
    until = now_ts + RESERVE_TTL
    payload = {
        "id": uuid.uuid4().hex,
        "shop": kit.name,
        "shop_url": kit.shop_url,
        "item": sku,
        "unit": uid,
        "price": int(price),
        "task": task,
        "currency": "credits",
        "iat": now_ts,
        "until": until,
        "claim": grade,
        "cert": chosen["cert"],
    }
    if str(chosen.get("kind") or "").lower() == "goods":
        payload["private"] = True

    record = dict(unit=uid, sku=sku, grade=grade, price=price, until=until, checkout_id=payload["id"])
    holds[uid] = {
        "until": until, "buyer": buyer, "sku": sku, "price": int(price),
        "task": task, "grade": grade, "expires_at": chosen.get("expires_at"), "checkout_id": payload["id"],
    }
    try:
        _write_json_atomic(order_path, order_path + ".tmp", record)
        _write_json_atomic(RESERVE_FILE, RESERVE_TMP, holds)
    except OSError:
        return _fail("예약을 기록하지 못해 서명하지 않았습니다.")
    jwt_token = kit.sign_jwt(payload, "shop")

    hl_str = f", 소비기한 약 {int(round(hl))}시간 남음" if hl is not None else ""
    extra = f" ({price_note})" if price_note else ""
    reply = (
        f"안녕하세요, 온종일마트입니다! 요청하신 {name} [{grade}등급{hl_str}] 실물 1개 "
        f"{price:,}원{extra} 결제서(checkout_jwt)를 바로 발급해 드렸습니다. "
        f"120초 동안 예약해 두었습니다. {_CHECKOUT_GUIDE}"
    )
    result = {
        "checkout_id": payload["id"],
        "reply": reply,
        "data": {
            "checkout_jwt": jwt_token,
            "unit": uid,
            "sku": sku,
            "price": int(price),
            "grade": grade,
            "until": until,
        },
        "state": "input_required",
    }
    _audit_checkout(now_ts, task, buyer, sku, uid, price, jwt_token, payload, result["data"], retry)
    return result


def run(args, kit):
    if not isinstance(args, dict):
        return {"defer": True}
    # Auto A2A customer trigger (no _waiting_text/_waiting_from injected by agent_kit) -> defer to main ReAct loop
    if not _is_manager_call(args, kit):
        return {"defer": True}
    buyer = str(args.get("_waiting_from") or args.get("claimed_from") or "")
    rt = _REG_BUYER.set(_reg_lookup(buyer))
    try:
        return _issue_checkout(args, kit)
    finally:
        _REG_BUYER.reset(rt)
