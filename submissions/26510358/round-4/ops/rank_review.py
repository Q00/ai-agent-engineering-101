"""Review an observed fall in the public shop ranking against equal windows of market evidence."""
import json
import math
from pathlib import Path

STATE = ".kit/desk_rank_review.json"
DAY = 86400
SHOP = "Hermes Shop"
URL = "https://shop.hermes-market.shop"


def _load(path, default):
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, type(default)) else default
    except (OSError, ValueError):
        return default


def _number(x):
    return type(x) in (int, float) and math.isfinite(x)


def record(root, now, rnd, name, ranked, legacy=()):
    """Reuse the desk's successful board response. Keep recent rank changes and the before/after order."""
    if type(rnd) is not int:
        return
    order = {r["name"]: r["rank"] for r in ranked if isinstance(r.get("name"), str) and type(r.get("rank")) is int}
    if name not in order:
        return
    path = Path(root) / STATE
    state = _load(path, {})
    rank = order[name]
    old = state.get("points", [])
    if state.get("round") != rnd or state.get("shop") != name:
        old = []
        # Older desk versions kept only (time, rank) in this Round 4 shop. They have no peer evidence.
        if not state and rnd == 4 and name == SHOP:
            for entry in legacy:
                if isinstance(entry, list) and len(entry) == 2 and _number(entry[0]) and type(entry[1]) is int:
                    if 0 <= now - entry[0] <= DAY:
                        old.append({"at": entry[0], "rank": entry[1]})
        state = {}
    if state.get("observed_at", 0) > now:
        return
    points = [p for p in old if isinstance(p, dict) and _number(p.get("at")) and type(p.get("rank")) is int]
    # Keep the earlier point while it is the only evidence of a long stable rank.
    while len(points) > 1 and points[1]["at"] < now - DAY:
        points.pop(0)
    if not points or points[-1]["rank"] != rank:
        points.append({"at": int(now), "rank": rank, "order": order, "previous_order": state.get("order")})
    path.parent.mkdir(parents=True, exist_ok=True)
    update = {"round": rnd, "shop": name, "observed_at": int(now), "order": order, "points": points[-100:]}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(update, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def _episode(points):
    active = latest = None
    for before, after in zip(points, points[1:]):
        if active is None and after["rank"] > before["rank"]:
            active = (before, after, after)
        elif active:
            base, first, low = active
            if after["rank"] <= base["rank"]:
                latest, active = (base, first, low, after), None
            elif after["rank"] > low["rank"]:
                active = (base, first, after)
    return (*active, None) if active else latest


def _window(events, own, costs, skew, start, end, include_end=False):
    """A complete public range is required to report counts, including zero."""
    if not events or events[0][0] + skew > start or events[-1][0] + skew < end:
        return None
    sales = market = expired = income = fees = cogs = known = with_cost = 0
    for ts, kind, data in events:
        at = ts + skew
        if at < start or at > end or (at == end and not include_end):
            continue
        market += kind == "settle"
        if data.get("shop") not in own:
            continue
        if kind == "expire":
            expired += data.get("cost") or 0
        if kind == "settle":
            sales += 1
            price = data.get("amount")
            if type(price) is int:
                income += price
                # The public settle's amount is the checkout price. Round 4 includes the shop's fee.
                fee = data.get("shop_fee")
                fees += fee if type(fee) is int else price // 100 + 210
                known += 1
                if data.get("unit") in costs:
                    cogs += costs[data["unit"]]
                    with_cost += 1
    margin = round(income - fees - cogs) if with_cost == sales else None
    return {"from": start, "until": end, "market_settles": market, "settles": sales, "known_amounts": known,
            "known_sales_total": income, "seller_fees_known": fees, "sales_after_fees_and_cost": margin,
            "expired_cost": expired}


def action(review, report):
    """Give the agent one checkable response to the current state of its own shop."""
    if review.get("status") != "open":
        return ""
    expiring = (report.get("shelf") or {}).get("expiring_full_price") or []
    if expiring:
        return (f"정가로 남은 임박 재고 {expiring[0]}의 기한·손실 한도를 확인해 기존 타임세일을 적용하고, "
                "다음 점검에서 해당 유닛의 정산 또는 폐기를 확인하세요.")
    failures = (report.get("scenarios") or {}).get("fail") or []
    if any(s.startswith("G-5 card_writer") and "게시 카드" in s for s in failures):
        return ("현재 카탈로그 기준으로 card_writer를 실행해 카드 가격을 맞추고 다음 G-5 가격 대조 결과를 확인하세요.")
    during = review.get("during") or {}
    margin = during.get("sales_after_fees_and_cost")
    if margin is not None and during.get("expired_cost", 0) > max(0, margin):
        held = [str(r.get("name") or r.get("item")) for r in report.get("restock") or []
                if r.get("held_now", 0) > 0 and "매입 중지" in str(r.get("verdict", ""))]
        excess = [f"{r['name']} {r['held']}개(목표 {r['target']})" for r in report.get("excess_stock") or []]
        stock = ", ".join((excess or held)[:3]) or "목표를 초과한 상품"
        return (f"폐기 원가가 판매 이익보다 큽니다. {stock}의 추가 매입을 보류하고 보유 재고와 일치하는 문의부터 응대하세요. "
                "다음 점검에서 순위와 함께 정산 건수·판매 이익·폐기 원가 변화를 확인하세요.")
    return "현재 재현되는 첫 고객·진열 문제를 처리하고 다음 점검에서 해당 시나리오와 정산 변화를 확인하세요."


def review(root, now, ledger, clock_skew_s):
    state = _load(Path(root) / STATE, {})
    points = state.get("points")
    if (not isinstance(points, list) or not points or not _number(state.get("observed_at"))
            or type(state.get("round")) is not int or not isinstance(state.get("shop"), str)
            or any(not isinstance(p, dict) or not _number(p.get("at")) or type(p.get("rank")) is not int
                   for p in points)):
        return {"status": "unavailable", "guidance": "공식 순위 관측을 기다리는 중입니다."}
    current = points[-1]["rank"]
    result = {"round": state["round"], "rank": current, "observed_at": state["observed_at"]}
    if not 0 <= now - state["observed_at"] <= 15 * 60:
        return dict(result, status="stale", guidance="공식 순위 관측이 오래됐습니다. 새 관측 뒤에 판단하세요.")
    incident = _episode(points)
    if not incident:
        return dict(result, status="steady", guidance=f"현재 {current}위. 관측 구간에서 하락이 확인되지 않았습니다.")
    base, first, low, recovery = incident
    if recovery and now - recovery["at"] > 3600:
        return dict(result, status="steady", recovered_at=recovery["at"],
                    guidance=f"현재 {current}위. 지난 순위 하락은 회복됐습니다.")
    start, end = base["at"], low["at"]
    status = "recovered" if recovery else "open"
    result.update(status=status, base_rank=base["rank"], worst_rank=low["rank"], places=max(0, current - base["rank"]),
                  from_at=start, detected_at=first["at"], drop_at=end, recovered_at=recovery["at"] if recovery else None)
    older, newer = first.get("previous_order"), low.get("order")
    crossings = None
    if older and newer:
        me = state["shop"]
        crossings = [name for name in newer if name in older and older[name] > older[me] and newer[name] < newer[me]]
    result["overtook"] = crossings
    msg = f"공식 순위 {base['rank']}위→{low['rank']}위, 현재 {current}위."
    if recovery:
        msg += " 하락 전 순위를 회복했습니다."
    if crossings:
        msg += " 같은 두 순위표에서 우리를 앞선 가게: " + ", ".join(crossings[:6]) + "."
    result.update(before=None, during=None, after=None)
    if _number(clock_skew_s) and end > start:
        saved = _load(Path(root) / ".kit/desk_ledger.json", {})
        own = {state["shop"], URL, *saved.get("urls", [])}
        events = sorted(((x["ts"], x.get("kind"), x.get("data") or {}) for x in ledger or ()
                         if isinstance(x, dict) and _number(x.get("ts"))), key=lambda e: e[0])
        costs = {}
        # A public lot gives a total, so multi-unit lots contribute an average cost per unit.
        supplies = [d for _, k, d in saved.get("rows", []) if k == "supply"]
        supplies.extend(d for _, k, d in events if k == "supply" and d.get("shop") in own)
        for d in supplies:
            if _number(d.get("total")) and d.get("qty", 0) > 0:
                costs.update(dict.fromkeys(d.get("units") or [], d["total"] / d["qty"]))
        result["before"] = _window(events, own, costs, clock_skew_s, start - (end - start), start)
        during = result["during"] = _window(events, own, costs, clock_skew_s, start, end)
        if events:
            after_end = min(now, events[-1][0] + clock_skew_s)
            after_start = max(end, after_end - (end - start))
            if after_start < after_end:
                result["after"] = _window(events, own, costs, clock_skew_s, after_start, after_end, include_end=True)
        if during:
            msg += f" 하락 구간 시장 정산 {during['market_settles']}건 중 우리 {during['settles']}건, 폐기 원가 {during['expired_cost']:,}."
            if during["sales_after_fees_and_cost"] is not None:
                msg += f" 판매 수수료·원가 차감 후 {during['sales_after_fees_and_cost']:,}크레딧."
        if result["after"]:
            after = result["after"]
            minutes = (after["until"] - after["from"]) / 60
            msg += f" 하락 이후 최신 관측 {minutes:.0f}분 동안 우리 정산 {after['settles']}건(하락 구간 {(end-start)/60:.0f}분)."
    if not result["during"]:
        msg += " 해당 구간의 시장 원장 또는 시계 보정 자료가 부족합니다."
    result["guidance"] = msg + " 시장의 순위 점수는 비공개입니다."
    return result
