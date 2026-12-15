"""Read-only observations and uncertainty estimates for the shop and meta harness."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path
from random import Random
import re
import runpy
import time

HOUR = 3600
DAY = 24 * HOUR
MIN_SAMPLE = 5
ACTIONS = ("buy", "price", "forum")
GRADES = ("A", "B", "C")
STATES = tuple(f"창 {window}·재고 {stock}" for window in ("열림", "닫힘")
               for stock in ("30 미만", "30 이상"))
KST = timezone(timedelta(hours=9))


def rows(path):
    try:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    yield row
    except FileNotFoundError:
        return


def wilson(successes, n):
    if not n:
        return None
    value = successes / n
    z = 1.959964
    scale = 1 + z * z / n
    center = (value + z * z / (2 * n)) / scale
    side = z * math.sqrt((value * (1 - value) + z * z / (4 * n)) / n) / scale
    return value, max(0, center - side), min(1, center + side)


def block_interval(blocks):
    """Percentile bootstrap over observed units or time blocks."""
    if len(blocks) < MIN_SAMPLE:
        return None
    numerator, denominator = map(sum, zip(*blocks))
    if denominator == 0:
        return None
    rng = Random(453)
    sampled = []
    for _ in range(399):
        total, size = map(sum, zip(*rng.choices(blocks, k=len(blocks))))
        if size:
            sampled.append(total / size)
    sampled.sort()
    return numerator / denominator, sampled[int(.025 * len(sampled))], sampled[int(.975 * len(sampled))]


def unknown(n):
    return f"아직 모름 (n={n})"


def mean_summary(samples, unit, scale=1, precision=0, signed=False):
    interval = block_interval([(v * scale, 1) for v in samples])
    if interval is None:
        return unknown(len(samples))
    value, lo, hi = interval
    spec = f"{'+' if signed else ''},.{precision}f"
    return f"{value:{spec}}{unit} (n={len(samples)}, 95% {lo:{spec}}~{hi:{spec}})"


def share_summary(successes, n):
    if n < MIN_SAMPLE:
        return unknown(n)
    value, lo, hi = wilson(successes, n)
    return f"{successes}/{n} {value:.0%} (n={n}, 95% {lo:.0%}~{hi:.0%})"


def balance_sample(book, times, ts, max_age=900):
    i = bisect_right(times, ts) - 1
    return book[i] if i >= 0 and ts - times[i] <= max_age else None


def balance_at(book, times, ts, max_age=900):
    entry = balance_sample(book, times, ts, max_age)
    return entry["balance"] if entry is not None else None


def cash_delta(book, times, ts, now):
    if now < ts + HOUR:
        return None
    before, after = (balance_at(book, times, t) for t in (ts, ts + HOUR))
    return after - before if before is not None and after is not None else None


def sales_events(ledger, agent, helper, own_only=False):
    ours, hydrate = helper["is_ours"], helper["hydrate"]
    cache = agent / "data/archive/sealed"
    result = []
    for event in ledger:
        if event.get("kind") != "settle":
            continue
        own = ours(event["data"])
        if own or not own_only:
            data = hydrate(event, cache)["data"] if own else event["data"]
            result.append((event["ts"], data, own))
    return sorted(result, key=lambda event: event[0])


def settled_units(sales):
    result = {}
    for ts, row in sales:
        if row.get("unit"):
            result.setdefault(row["unit"], (ts, row.get("amount")))
    return result


def unit_result(unit, purchased, sales_by_unit, unknown_times):
    settled, amount = sales_by_unit.get(unit, (None, None))
    if settled is not None and purchased <= settled <= purchased + DAY:
        return True, amount
    if bisect_right(unknown_times, purchased + DAY) > bisect_left(unknown_times, purchased):
        return None, None
    return False, None


def unit_margin(amount, cost):
    if isinstance(amount, (int, float)) and isinstance(cost, (int, float)):
        return amount * .99 - 210 - cost
    return None


def sales_rate(sales, sku, grade, start, hours, covered):
    if not covered:
        return unknown(0)
    counts = [0] * hours
    end = start + hours * HOUR
    if any(start <= ts < end and row.get("sku") is None for ts, row in sales):
        return unknown(0) + " · 품목 미확인 거래 있음"
    for ts, row in sales:
        if start <= ts < end and row.get("sku") == sku:
            if row.get("grade") is None:
                return unknown(0) + " · 등급 미확인 거래 있음"
            if row["grade"] == grade:
                counts[int((ts - start) // HOUR)] += 1
    return mean_summary(counts, "건/h", precision=2) + (f" · 총 {sum(counts)}건" if hours >= MIN_SAMPLE else "")


def price_effect(agent, sku, grade, sales, begin, end):
    moves = []
    for row in rows(agent / "logs/react.jsonl"):
        if row.get("action") != "price":
            continue
        args = row.get("args") or {}
        if args.get("sku") != sku or args.get("grade") not in GRADES or type(args.get("credits")) is not int:
            continue
        try:
            obs = json.loads(row.get("observation") or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(obs, dict) and obs.get("ok") is True and str(obs.get("result", "")).startswith("OK\n"):
            moves.append((int(row["ts"]), args["grade"], args["credits"]))
    changes = defaultdict(list)
    for ts, level, amount in sorted(moves):
        if not changes[level] or changes[level][-1][1] != amount:
            changes[level].append((ts, amount))
    last = max(((items[-1][0], level) for level, items in changes.items() if grade is None or level == grade),
               default=None)
    if last is None:
        return [f"가격 전후 {grade or '등급'} · {unknown(0)}"]
    ts, level = last
    previous = changes[level][-2][0] if len(changes[level]) >= 2 else begin
    available = max(0, min(6, int((ts - max(begin, previous)) // HOUR), int((end - ts) // HOUR)))
    return [f"마지막 가격 변경 {level} {datetime.fromtimestamp(ts, KST):%m-%d %H:%M} KST",
            f"전 {sales_rate(sales, sku, level, ts - available * HOUR, available, begin <= ts <= end)}",
            f"후 {sales_rate(sales, sku, level, ts, available, begin <= ts <= end)}"]


def buy_outcome(book, sku, grade, sales, begin, end):
    actual = settled_units(sales)
    unknown_times = [ts for ts, row in sales if not row.get("unit")]
    observed = defaultdict(list)
    seen = set()
    for row in book:
        for stock in row.get("bought") or []:
            unit, level = stock.get("unit"), stock.get("grade")
            if stock.get("sku") != sku or not unit or unit in seen or level not in GRADES:
                continue
            ts = stock.get("supplied_at") or row.get("ts")
            if not isinstance(ts, (int, float)) or not begin <= ts <= end - DAY:
                continue
            seen.add(unit)
            sold, value = unit_result(unit, ts, actual, unknown_times)
            if sold is not None:
                observed[level].append((sold, unit_margin(value, stock.get("cost"))))
    result = []
    for level in (grade,) if grade else GRADES:
        items = observed[level]
        margins = [margin for _, margin in items if margin is not None]
        result.append(f"{level} 24h 판매 {share_summary(sum(sold for sold, _ in items), len(items))}"
                      f" · 실현 마진 {mean_summary(margins, '크레딧', signed=True)}")
    return result


def demand_outcome(agent, sku, sales, end, now):
    start = now - 6 * HOUR
    demand_class = runpy.run_path(str(Path(__file__).with_name("assortment.py")))["demand_class"]
    asked, missed, held = [0] * 12, [0] * 12, [0] * 12
    covered = False
    for row in rows(agent / "data/demand.jsonl"):
        ts, q = row.get("ts"), row.get("q")
        if not isinstance(ts, (int, float)):
            continue
        covered |= ts <= start
        if not start <= ts < now or not isinstance(q, dict) or sku not in q or type(q[sku]) is not int:
            continue
        index = int((ts - start) // 1800)
        state = demand_class(row, sku)
        asked[index] += state in {"offered", "stockout"}
        missed[index] += state == "stockout"
        held[index] += state == "held"
    found = [(ts, row, own) for ts, row, own in sales if end - 6 * HOUR <= ts <= end]
    share_rows = [own for _, row, own in found if row.get("sku") == sku]
    return [
        f"6h SKU 문의 {mean_summary(asked, '건', scale=12) if covered else unknown(0)}"
        f" · 품절 {mean_summary(missed, '건', scale=12) if covered else unknown(0)}"
        f" · 보유 미제안 {mean_summary(held, '건', scale=12) if covered else unknown(0)}",
        f"6h 확인 시장 정산 점유 {share_summary(sum(share_rows), len(share_rows))}"
        + (" · 품목 비공개 정산 제외" if any(not row.get("sku") for _, row, _ in found) else ""),
    ]


def action_outcome(agent, action):
    try:
        with (agent / "data/tool_experience.v3.json").open(encoding="utf-8") as stream:
            experience = json.load(stream)
    except FileNotFoundError:
        return [unknown(0)]
    found = {r["state"]: r.get("outcomes", {}).get("1h 현금 변화", unknown(0))
             for r in experience.get("table", []) if r.get("tool") == action}
    lines = []
    for state in STATES:
        sample = found.get(state, "")
        if "95%" not in sample and "아직 모름" not in sample:
            sample = unknown(0)
        lines.append(f"{state} {sample}")
    if isinstance(experience.get("ts"), (int, float)):
        lines.append(f"전이 표 기준 {datetime.fromtimestamp(experience['ts'], KST):%m-%d %H:%M} KST")
    return lines


def valid(args):
    if not isinstance(args, dict):
        return False
    mode = args.get("mode", "action" if "action" in args else "all")
    if mode == "action":
        return args.get("action") in ACTIONS
    return (mode in {"all", "price", "buy", "demand"}
            and isinstance(args.get("sku"), str) and re.fullmatch(r"G[a-fA-F0-9]{8}", args["sku"])
            and args.get("grade") in (None, *GRADES))


def render(agent, args, now=None):
    if not valid(args):
        return "FAIL: sku와 A/B/C 등급(선택), mode=all/price/buy/demand 또는 action=buy/price/forum을 지정하세요."
    now = int(time.time() if now is None else now)
    mode = args.get("mode", "action" if "action" in args else "all")
    if mode == "action":
        return "\n".join(["OK", f"{args['action']} 뒤 1h 현금 변화", *action_outcome(agent, args["action"])])
    sku, grade = args["sku"], args.get("grade")
    root = agent.parent / "meta/agent"
    ledger = list(rows(root / "cache/ledger_tail.jsonl"))
    if not ledger:
        return "FAIL: 읽을 수 있는 시장 장부가 없습니다."
    begin, end = ledger[0]["ts"], min(ledger[-1]["ts"], now)
    helper = runpy.run_path(str(root / "sealed_ledger.py"))
    sales = sales_events(ledger, agent, helper)
    mine = [(ts, row) for ts, row, own in sales if own]
    book = list(rows(agent / "data/book.jsonl"))
    catalog = agent / "data/catalog.json"
    try:
        name = next((r["name"] for r in json.loads(catalog.read_text()) if r.get("sku") == sku), sku)
    except FileNotFoundError:
        name = sku
    lines = ["OK", f"{str(name)[:110]} ({sku})", f"시장 장부 기준 {datetime.fromtimestamp(end, KST):%m-%d %H:%M} KST"]
    if mode in {"all", "price"}:
        lines.extend(price_effect(agent, sku, grade, mine, begin, end))
    if mode in {"all", "buy"}:
        lines.extend(buy_outcome(book, sku, grade, mine, begin, end))
    if mode in {"all", "demand"}:
        lines.extend(demand_outcome(agent, sku, sales, end, now))
    output = "\n".join(lines)
    if len(output) <= 800:
        return output
    needed = len(output) - 800
    remaining_name = max(8, len(lines[1]) - needed)
    lines[1] = lines[1][:remaining_name - 1] + "…"
    output = "\n".join(lines)
    if len(output) > 800:
        return "FAIL: 한 결과에 담을 수 있는 길이를 넘겼습니다. 조회 모드 all, price, buy, demand."
    return output
