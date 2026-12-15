import json
import time
from collections import Counter
from pathlib import Path
import runpy


def _supply_context(text):
    source = Path("toolsrc/look/logic.py")
    if source.is_file():
        return runpy.run_path(str(source))["append_supply"](text, source="stats", limit=600)
    marker = "공급 시각 자료 없음"
    return text[:599 - len(marker)] + "\n" + marker


def _standing_dispatch(kit):
    module_path = Path("../meta/agent/harness/standing_buy.py")
    if module_path.is_file():
        try:
            standing = runpy.run_path(str(module_path))
            start = time.time()
            standing["record_start"]("tool", stamp=start)
            return standing["execute"](kit, deadline=start + 145)
        except (OSError, ValueError) as exc:
            return f"예약 조회 {type(exc).__name__}"
    return None


def _standing_result(value, receipt):
    if not receipt:
        return value
    body = value.rsplit("\n", 1)[0]
    return _supply_context(body + "\n예약 집행 " + receipt)


def overview(agent):
    try:
        snapshot = json.loads((agent / "data/look.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        snapshot = {}
    cash, revenue = snapshot.get("cash"), snapshot.get("revenue_24h")
    credit = lambda n: f"{n:,}크레딧" if isinstance(n, (int, float)) else "미확인"
    stock = Counter()
    for sku, grade, count in snapshot.get("units", []):
        stock[sku, grade] += count
    items = " · ".join(f"{sku} {grade} {n}개" for (sku, grade), n in stock.most_common(3))
    return (f"OK\n최근 관찰 현금 {credit(cash)} · 24h 매출 {credit(revenue)}"
            f"\n재고 {snapshot.get('stock_units', '미확인')}개" + (f" · {items}" if items else "")
            + "\n상세 통계는 sku 또는 action을 지정합니다.")


def price_options(args=None):
    source = Path("toolsrc/look/logic.py")
    if not source.is_file():
        return []
    return runpy.run_path(str(source))["current_price_choices"](args)


def market_detail(args):
    source = Path("toolsrc/look/logic.py")
    if not source.is_file():
        return "OK\n시장 관찰 자료 미수집"
    views = runpy.run_path(str(source))
    snapshot = views["market_snapshot"]()
    if not snapshot.get("goal"):
        return "OK\n시장 관찰 자료 미수집"
    action, sku = args.get("action") or args.get("mode"), args.get("sku")
    as_of = views["market_clock"](snapshot["as_of"])
    age = max(0, int(time.time() - snapshot["as_of"]) // 60)
    lines = ["OK", f"24h 장부 기준 {as_of} ({age}분 전)"
             + (" · 부분 자료" if not snapshot["coverage"] else "")]
    if action == "market":
        if not sku and not args.get("sort"):
            lines.extend(views["throughput_lines"](snapshot, detailed=True))
        rows = snapshot["demand"]
        if sku:
            rows = [row for row in rows if row["sku"] == sku]
        group = args.get("sort")
        if group == "buy":
            rows = sorted(rows, key=lambda row: -row["market_bought"])
        elif group == "sale":
            rows = sorted(rows, key=lambda row: -row["market_sales"])
        lines.append(f"시장 정산 SKU 비공개 {snapshot['ledger_sale_sku_missing']}건 · 시세는 확인된 정산 중간값")
        lines.extend(views["demand_observation"](row, detailed=True) for row in rows[:3])
    elif action == "turnover":
        rows = [row for row in snapshot["turnover"] if not sku or row["sku"] == sku]
        lines.extend(views["turnover_observation"](row, detailed=True) for row in rows[:6])
        if sku and rows:
            for unit in rows[0]["units"][:5]:
                state = {"sold": "판매", "held": "보유", "expired": "만료", "unresolved": "미확인"}[unit["status"]]
                lines.append(f"{unit['unit']} · {state} {views['market_age'](unit['hours'])}"
                             f" · 실현 마진 {views['measured_number'](unit['margin'])}")
    elif action == "share":
        share = views["share_percent"](args.get("share_pct"))
        basis = f"24h 시장 판매의 {share:g}%" if share else "시장 전체 판매 속도"
        lines.append(basis + " 기준 재고시간 · 시장/우리/보유 · 시세/우리가/원가/하한차")
        rows = views["market_share_candidates"](snapshot, share, sku)
        lines.extend(views["market_share_observation"](row, share, detailed=bool(sku)) for row in rows[:10])
        if not rows:
            lines.append("비교 가능한 품목 자료 없음")
    elif action == "windows":
        window_rows = snapshot["windows"]
        slept = sum(bool(row["sleep_s"]) for row in window_rows)
        lines.append(f"최근 6h 알려진 창 {len(window_rows)}개 · 휴면 겹침 {slept}창 · 공급 종료 시각 기준")
        lines.extend(views["supply_resource_observation"]([row]) for row in reversed(window_rows[-5:]))
    if sku and len(lines) <= 3:
        lines.append(f"{sku} 확인된 표본 없음")
    return views["compact"](lines)


def run(args, kit):
    receipt = _standing_dispatch(kit)
    agent = Path.cwd()
    resolver=agent/"toolsrc/buy/logic.py"
    if args.get("sku") is not None and resolver.is_file():
        sku,reason=runpy.run_path(str(resolver))["resolve_sku"](args["sku"])
        if reason:
            return _standing_result(_supply_context("FAIL: "+reason),receipt)
        args=dict(args,sku=sku)
    action = args.get("action") or args.get("mode")
    if action == "buy":
        try:
            data = json.loads((agent / "data/next_tools.json").read_text())
        except (OSError, ValueError):
            data = {}
        buy = data.get("aggregate",{}).get("buy",{})
        n, successes = buy.get("n",0),buy.get("success",0)
        lines = ["OK", f"비교가 수정 이후 매입 확정 {successes}/{n}회 · 확정 {buy.get('units',0)}개"]
        if buy.get("matured"):
            lines.append(f"24h 확인 판매 {buy['sold']}/{buy['matured']}개")
        if buy.get("margin_n"):
            lines.append(f"판매 개당 실현 마진 {buy['margin_total']/buy['margin_n']:,.0f}크레딧 (n={buy['margin_n']})")
        return _standing_result(_supply_context("\n".join(lines)),receipt)
    if action == "price":
        options = price_options(args)
        body = "\n".join(["OK", *(options[:3] or ["해당 미가격 재고 없음"])])
        return _standing_result(_supply_context(body), receipt)
    if action in {"market", "turnover", "windows", "share"}:
        return _standing_result(_supply_context(market_detail(args)), receipt)
    if args.get("sku") is None and action in (None, "all"):
        summary = overview(agent)
        options = price_options()
        if options:
            summary = "\n".join(["OK", *options[:2], *summary.splitlines()[1:]])
        return _standing_result(_supply_context(summary), receipt)
    module = runpy.run_path(str(agent.parent / "meta/agent/harness/shop_stats.py"))
    return _standing_result(_supply_context(module["render"](agent, args)), receipt)
