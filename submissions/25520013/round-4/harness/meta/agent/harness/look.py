"""Show the current shop state and run existing bookkeeping and refund checks."""
from collections import Counter
import json
import math
from pathlib import Path
import re
import runpy
import time

import httpx


WINDOW_SECONDS = 90
DETAIL = Path("data/look.json")


def read(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return default


def tail(path, size=65536):
    try:
        with Path(path).open("rb") as stream:
            offset = max(0, stream.seek(0, 2) - size)
            stream.seek(offset)
            lines = stream.read().splitlines()
            return lines[1:] if offset else lines
    except OSError:
        return ()


def rows(path):
    for line in tail(path):
        try:
            yield json.loads(line)
        except ValueError:
            continue


def call_existing(name, kit):
    run = runpy.run_path(f"toolsrc/{name}/logic.py")["run"]
    return getattr(run, "native", run)({}, kit)


def credit(value):
    return f"{value:,.0f}크레딧" if isinstance(value, (int, float)) else "자료 없음"


def get(kit, endpoint):
    response = httpx.get(kit.market + endpoint, timeout=3)
    response.raise_for_status()
    return response.json()


def rolling_revenue(now):
    path = Path("../meta/agent/cache/ledger_tail.jsonl")
    try:
        with path.open(encoding="utf-8") as stream:
            events = [json.loads(line) for line in stream]
        end = min(now, events[-1]["ts"])
        if events[0]["ts"] > end - 86400 or now - end > 10800:
            return None, None, 0
        hydrate = runpy.run_path("../meta/agent/sealed_ledger.py")["hydrate"]
        own = [hydrate(row, "data/archive/sealed")["data"].get("amount") for row in events
               if end - 86400 < row["ts"] <= end and row.get("kind") == "settle"
               and (row["data"].get("shop") == "lee-sungsoo"
                    or "<shop-public-url>" in str(row["data"].get("shop")))]
        return sum(v for v in own if isinstance(v, (int, float))), end, own.count(None)
    except (OSError, ValueError, IndexError, KeyError):
        return None, None, 0


def previous_failures(since):
    failures = []
    for row in rows("logs/react.jsonl"):
        if row.get("ts", 0) < since:
            continue
        obs = row.get("observation", "")
        try:
            result = json.loads(obs)
        except ValueError:
            result = obs
        if isinstance(result, dict):
            result = (result.get("error") if result.get("ok") is False else result.get("result"))
        if isinstance(result, dict):
            result = result.get("error") or (f"HTTP {result['status']}" if
                isinstance(result.get("status"), int) and result["status"] >= 400 else "")
        if isinstance(result, str) and (result.startswith(("FAIL:", "error:")) or
                re.search(r"HTTP (?:4|5)\d\d|timed out|TimeoutError", result, re.I)):
            if row.get("action") != "look":
                failures.append(f"{row.get('action')}: {result.splitlines()[0][:100]}")
    for entry in rows("../meta/alerts.jsonl"):
        if entry.get("ts", 0) >= since:
            failures.append(f"감시 경보 {entry.get('rolled_back') or entry.get('deploy_aborted') or ''}".strip())
    return list(dict.fromkeys(failures))[-5:]


def compact(lines, options):
    # Limit whole lines so an observation cannot hide the next available actions.
    footer = f"선택: {', '.join(dict.fromkeys(options[:3]))}"
    text = "\n".join([*lines, footer])
    if len(text) <= 800:
        return text
    budget = 800 - len(footer) - len("\n상세 data/look.json\n")
    kept = []
    for line in lines:
        if len("\n".join([*kept, line])) <= budget:
            kept.append(line)
    return "\n".join([*kept, "상세 data/look.json", footer])


def run(args, kit):
    dry = args.get("dry") is True
    fx = args.get("fixture", {}) if dry else {}
    now = int(fx.get("now", time.time()))
    previous = fx.get("previous", {}) if dry else read(DETAIL, {})
    failures = list(fx.get("failures", [])) if dry else previous_failures(previous.get("ts", now - 3600))
    window = fx.get("window") if dry else None
    if not dry:
        try:
            window = get(kit, "/api/restock")
        except (httpx.HTTPError, ValueError) as exc:
            failures.append(f"공급 조회: {type(exc).__name__}")
    window = window or {}
    opens = window.get("opens_at")
    closes = window.get("closes_at")
    effective_end = min(opens + WINDOW_SECONDS, closes) if (
        type(opens) is int and type(closes) is int and opens <= closes) else None
    opened = bool(window.get("open") and effective_end and opens <= now < effective_end)
    sleep = max(30, min(3600, opens - now - 30)) if type(opens) is int and opens > now else 30
    # The existing reconciliation can use several network calls. Preserve every second
    # of the buying window by running both checks only with a usable lead time.
    due = not window.get("open") and (opens is None or opens - now > 200)
    check = dict(fx.get("checks", {}))
    if due and not dry:
        for name in ("book_check", "refund_check"):
            try:
                check[name] = call_existing(name, kit)
            except Exception as exc:
                code = getattr(getattr(exc, "response", None), "status_code", None)
                failures.append(f"{name}: HTTP {code}" if code else f"{name}: {type(exc).__name__}")
    board = fx.get("board", [])
    if not dry and not opened:
        try:
            board = get(kit, "/api/board").get("shops", [])
        except (httpx.HTTPError, ValueError) as exc:
            failures.append(f"보드 조회: {type(exc).__name__}")
    rank = next((row.get("rank", i) for i, row in enumerate(board, 1) if row.get("name") == kit.name),
                previous.get("rank"))
    stock = fx.get("stock", {}) if dry else read("data/book_state.json", {})
    units = list(stock.get("units", {}).values())
    available = Counter((u.get("sku"), u.get("grade")) for u in units)
    names = {u.get("sku"): u.get("name") or u.get("sku") for u in units}
    book = check.get("book_check", {})
    cash = book["balance"] - book["start"] if "balance" in book and "start" in book else previous.get("cash")
    revenue, revenue_end, unpriced = fx.get("revenue", (None, None, 0)) if dry else rolling_revenue(now)
    revenue_label = credit(revenue)
    if revenue_end is not None:
        revenue_label += f" ({(now - revenue_end) // 60}분 전 기준"
        revenue_label += f", 금액 미확인 {unpriced}건)" if unpriced else ")"
    comparison = fx.get("comparison", {}) if dry else read("data/competitor_gaps.json", {})
    gap = comparison.get("leader", {}).get("cash_gap") if now - comparison.get("end", 0) <= 14400 else None
    delta = cash - previous["cash"] if cash is not None and previous.get("cash") is not None else None
    asks = fx.get("asks", {}) if dry else read("data/asks.json", {})
    misses = sorted(asks.get("miss", {}).items(), key=lambda item: -item[1].get("6h", 0))
    missing = [(sku, row.get("6h", 0)) for sku, row in misses if row.get("6h", 0)
               and not any(s == sku for s, _ in available)]
    trend = fx.get("trend", {}) if dry else read("data/trend.json", {})
    prices = fx.get("prices", {}) if dry else read("data/prices.json", {})
    spreads = []
    for unit in units:
        sku, grade = unit.get("sku"), unit.get("grade")
        market = (trend.get("prices", {}).get(sku, {}).get(grade) or {}).get("median")
        own = (prices.get(unit.get("unit")) or {}).get("price")
        if isinstance(market, (int, float)) and isinstance(own, (int, float)):
            spreads.append((sku, grade, round(own - market)))
    spreads = sorted(set(spreads), key=lambda row: -abs(row[2]))
    expires = sorted((u for u in units if u.get("expires_at")), key=lambda u: float(u["expires_at"]))
    old_goods = [u for u in units if u.get("kind") == "goods"
                 and now - float(u.get("supplied_at") or now) >= 7 * 86400]
    approved = fx.get("approved", []) if dry else read("data/refunds_approved.json", [])
    done = fx.get("done", []) if dry else read("data/refunds_done.json", [])
    paid = {row.get("id") for row in done if row.get("tx")}
    pending = sum(row.get("id") not in paid for row in approved)
    review = check.get("refund_check", {}).get("review", 0)
    review = len(review) if isinstance(review, list) else review
    reserved = fx.get("reserved", {}) if dry else read("data/reserved.json", {})
    reservations = sum(float(row.get("until", 0)) > now for row in reserved.values())
    consolidated = bool(fx.get("consolidated")) if dry else Path("toolsrc/buy/logic.py").exists()
    buy, price, customers = ("buy", "price", "customers") if consolidated else ("restock", "price_rule", "demand_map")
    if window and type(opens) is int:
        supply = (f"열림 {max(0, effective_end - now)}초 남음 · {buy} 먼저" if opened else
                  f"닫힘 · 다음 시각 {time.strftime('%H:%M:%S %Z', time.localtime(opens))}"
                  if opens > now else "닫힘 · 다음 시각 미정")
    else:
        supply = "상태 미확인"
    stock_top = ", ".join(f"{names[sku]} {grade or '?'} {n}개"
                          for (sku, grade), n in available.most_common(4))
    expiry = ", ".join(f"{u.get('name')} {u.get('grade')} {max(0, math.ceil((float(u['expires_at']) - now) / 3600))}시간"
                       for u in expires[:2])
    lines = [
        f"FAIL: {' / '.join(failures)[0:160]}" if failures else "OK",
        f"공급 {supply} · sleep {sleep}초 후보",
        f"현금 {credit(cash)} (변화 {credit(delta)}), 24시간 매출 {revenue_label}, "
        f"순위 {rank or '?'}위, 선두 현금 차 {credit(gap)}",
        f"재고 {len(units)}개 {stock_top or '·'} / 임박 {expiry or '없음'} / 공산품 7일↑ {len(old_goods)}개",
        "6시간 품절 문의 " + (", ".join(f"{names.get(sku, sku)} {n}건" for sku, n in missing[:4]) or "기록 없음"),
        "시세 대비 " + (", ".join(f"{names.get(sku, sku)} {grade} {diff:+,}크레딧"
                                 for sku, grade, diff in spreads[:3]) or "자료 없음"),
        f"열린 일 승인 환불 {pending}건, 이번 검토 {review}건, 예약 {reservations}개, 메시지는 키트 받은 편지함",
        (f"장부 변화 매입 {book.get('bought_units', 0)}개, 판매 {book.get('sold_units', 0)}개, "
         f"만료 {book.get('expired_units', 0)}개") if book else "장부 새 표본 없음",
    ]
    experience = fx.get("experience", {}) if dry else read("data/tool_experience.json", {})
    if experience.get("observations"):
        lines.append("도구 관측 " + " / ".join(experience["observations"][:2])[:165])
    if not dry:
        snapshot = {
            "ts": now, "cash": cash, "revenue_24h": revenue, "revenue_end": revenue_end,
            "revenue_unpriced": unpriced, "rank": rank, "failures": failures,
            "window": window, "window_open": opened, "effective_end": effective_end,
            "stock_units": len(units), "units": [(sku, grade, n) for (sku, grade), n in available.items()],
            "misses": missing, "spreads": spreads, "check": check, "pending_refunds": pending,
        }
        DETAIL.write_text(json.dumps(snapshot, ensure_ascii=False))
        if type(opens) is int and type(closes) is int:
            with open("data/look_windows.jsonl", "a", encoding="utf-8") as stream:
                stream.write(json.dumps({"ts": now, "opens_at": opens, "closes_at": closes,
                                         "effective_end": effective_end, "opened": opened}) + "\n")
    options = ["refund"] if pending else []
    options = ([buy] if opened else []) + options + [price, customers, "sleep"]
    return compact(lines, options)
