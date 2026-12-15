"""Compute observed outcomes for actions in comparable shop states."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
import json
from pathlib import Path
import re

from harness import episodes
from harness.metrics import DAY, GROUP, HOUR, failure, observation, window_spans
from market_metrics import ours
from sealed_ledger import hydrate, is_ours
from harness.shop_stats import (
    cash_delta, mean_summary, sales_events, settled_units, share_summary, unit_margin, unit_result,
)



LOOK_AGE = 300


def state_at(step, prior_look, openings):
    stamp = step["ts"]
    i = bisect_right(openings, stamp) - 1
    opened = i >= 0 and stamp <= openings[i] + 90
    if prior_look is None or not 0 <= stamp - prior_look["ts"] <= LOOK_AGE:
        stock = "재고 미확인"
    else:
        result = observation(prior_look)
        match = re.search(r"재고 (\d+)개", result) if isinstance(result, str) else None
        stock = ("재고 30 미만" if int(match[1]) < 30 else "재고 30 이상") if match else "재고 미확인"
    if not opened and prior_look and stamp - prior_look["ts"] <= LOOK_AGE:
        result = observation(prior_look)
        supply = "창 열림" if opened else "창 닫힘" if isinstance(result, str) and "공급 닫힘" in result else "창 미확인"
    else:
        supply = "창 열림" if opened else "창 미확인"
    return f"{supply}·{stock}"


def between(sorted_rows, times, start, end):
    return sorted_rows[bisect_left(times, start):bisect_left(times, end)]


def existing_outcomes(data, root, now, forged=()):
    ledger = data["ledger"]
    if not ledger:
        return {}, {}, {}
    coverage = (ledger[0]["ts"], ledger[-1]["ts"])
    sales = [(ts, row) for ts, row, _ in sales_events(
        ledger, root / "agent", {"is_ours": is_ours, "hydrate": hydrate}, own_only=True
    )]
    supply = sorted(((event["ts"], event["data"]) for event in ledger
                     if event.get("kind") == "supply" and ours(event["data"])), key=lambda row: row[0])
    actual = settled_units(sales)
    unknown_times = [ts for ts, row in sales if not row.get("unit")]
    costs = {u["unit"]: u.get("cost") for row in data["book"] for u in row.get("bought", [])
             if isinstance(u, dict) and u.get("unit")}
    demand = sorted((r for r in data["demand"] if type(r.get("ts")) is int), key=lambda row: row["ts"])
    demand_times = [r["ts"] for r in demand]
    sales_times = [ts for ts, _ in sales]
    supply_times = [ts for ts, _ in supply]
    moves = [x for x in data["react"] if coverage[0] <= x.get("ts", 0) <= now]
    openings = window_spans(data, coverage[0], now)
    books = data["book"]
    book_times = [r["ts"] for r in books]
    buy_times = [r["ts"] for r in moves if GROUP.get(r["action"]) == "buy"]
    table = defaultdict(list)
    last_look = None
    measured = {}
    for index, step in enumerate(moves):
        name, ts = step["action"], step["ts"]
        if name == "look":
            last_look = step
            episode = step.get("_episode", {})
            if episode and index + 1 < len(moves):
                measured[episode["id"]] = {"next_action": moves[index + 1]["action"]}
            continue
        result = observation(step)
        args = step.get("args") or {}
        episode = step.get("_episode", {})
        state = episode.get("state") or state_at(step, last_look, openings)
        group = GROUP.get(name) or name
        cash = cash_delta(books, book_times, ts, now)
        row = {} if cash is None else {"cash_1h": cash}
        if name in ("buy", "restock"):
            other = bisect_left(buy_times, ts) != bisect_left(buy_times, ts - 180)
            offers = [] if other else between(supply, supply_times, ts - 180, ts + 1)
            units = [(when, u if isinstance(u, str) else u.get("unit"))
                     for when, offer in offers for u in offer.get("units") or []]
            if units and all(unit for _, unit in units) and coverage[1] >= ts + DAY:
                classified = [(unit, *unit_result(unit, when, actual, unknown_times)) for when, unit in units]
                known = [(unit, sold, revenue) for unit, sold, revenue in classified if sold is not None]
                if known:
                    row["bought"] = len(known)
                    row["sold_24h"] = sum(sold for _, sold, _ in known)
                    row["margins"] = [margin for unit, sold, revenue in known if sold
                                      if (margin := unit_margin(revenue, costs.get(unit))) is not None]
            table[state, "buy"].append(row)
        elif name == "price" and args.get("sku") and args.get("grade") and not failure(result):
            sku, grade = args["sku"], args["grade"]
            same_change = any(other["action"] == "price" and other.get("args", {}).get("sku") == sku
                              and other.get("args", {}).get("grade") == grade
                              for other in moves if ts < other["ts"] < ts + HOUR)
            subsequent = between(sales, sales_times, ts, ts + HOUR)
            if not same_change and coverage[1] >= ts + HOUR and all(d.get("sku") for _, d in subsequent):
                row["sales_1h"] = sum(d.get("sku") == sku and d.get("grade") == grade for _, d in subsequent)
            table[state, "price"].append(row)
        elif name in ("forum_post", "forum") and (name == "forum_post" or args.get("mode") == "post"):
            published = (isinstance(result, dict) and result.get("status") == 200 and result.get("post")) or (
                isinstance(result, str) and bool(re.search(r"게시 1건, ID \d+", result)))
            if published:
                if demand_times and coverage[1] >= ts + HOUR and ts >= demand_times[0]:
                    row["inquiries_1h"] = len(between(demand, demand_times, ts, ts + HOUR))
                table[state, "forum"].append(row)
        if name in forged:
            following = [r for r in moves if ts < r["ts"] <= ts + 300]
            action = next((r["action"] for r in following if r["action"] in {"buy", "price", "forum", "look", "sleep"}), None)
            if action:
                row["decision_followed"] = int(action in {"buy", "price", "forum"})
            table[state, name].append(row)
        if episode:
            outcome = row if group in GROUP.values() or name in forged else {}
            if index + 1 < len(moves):
                outcome["next_action"] = moves[index + 1]["action"]
            if outcome:
                measured[episode["id"]] = outcome
    return table, coverage, measured


def summarize(table):
    lines = []
    observations = []
    for (state, name), records in sorted(table.items(), key=lambda pair: (-len(pair[1]), pair[0])):
        n = len(records)
        outcomes = {}
        if name == "buy":
            bought = sum(r.get("bought", 0) for r in records)
            sold = sum(r.get("sold_24h", 0) for r in records)
            margins = [m for r in records for m in r.get("margins", [])]
            outcomes["24h 판매율"] = share_summary(sold, bought)
            outcomes["단위 마진"] = mean_summary(margins, "크레딧", signed=True)
        elif name in {"price", "forum"}:
            key, label = ("sales_1h", "1h 판매") if name == "price" else ("inquiries_1h", "1h 문의")
            samples = [r[key] for r in records if key in r]
            outcomes[label] = mean_summary(samples, "건", precision=1)
        else:
            samples = [r["decision_followed"] for r in records if "decision_followed" in r]
            if samples:
                outcomes["후속 판단"] = share_summary(sum(samples), len(samples))
        cash = [r["cash_1h"] for r in records if r.get("cash_1h") is not None]
        if name in {"buy", "price", "forum"} or cash:
            outcomes["1h 현금 변화"] = mean_summary(cash, "크레딧", signed=True)
        detail = ", ".join(f"{k} {v}" for k, v in outcomes.items()) or "아직 모름"
        lines.append({"state": state, "tool": name, "n": n, "outcomes": outcomes})
        observations.append(f"{state} {name} {n}건 · {detail}")
    return lines, observations


def recent_outcomes(data, root, now):
    last_purchase = next((r for r in reversed(data["book"]) if r.get("bought")), None)
    if not last_purchase:
        return []
    cache = root / "agent/data/archive/sealed"
    units = {u["unit"] for u in last_purchase["bought"] if u.get("unit")}
    bought_at = last_purchase["ts"]
    settled = set()
    checked = 0
    for event in data["ledger"]:
        if event.get("kind") != "settle" or event["ts"] < bought_at - 300 or not ours(event["data"]):
            continue
        row = hydrate(event, cache)["data"]
        if row.get("unit") is None:
            checked += 1
        elif row["unit"] in units:
            settled.add(row["unit"])
    minutes = int(max(0, now - bought_at) // 60)
    label = f"{minutes}분 전 장부 입고 {len(units)}개 중 확인 판매 {len(settled)}개"
    if checked:
        label += f" (같은 기간 단위 미상 거래 {checked}건)"
    return [label]


def publish(data, root, now, forged=()):
    episodes.collect(root, data, now)
    table, coverage, measured = existing_outcomes(data, root, now, {r["name"] for r in forged})
    episodes.outcomes(root, measured, now)
    lines, options = summarize(table)
    transitions = episodes.transition_rows(data, measured, summarize)
    follow = episodes.path_counts(data, now - 6 * HOUR, now)
    lessons = [
        f"최근 6h look 직후 매입·가격·포럼 {follow['direct']}/{follow['n']}회",
        f"같은 구간 look 뒤 손님 조회 후 휴면 {follow['customers_sleep']}/{follow['n']}회",
    ] if follow["n"] else ["현재 하네스의 관측 표본을 모으는 중입니다."]
    result = {"ts": now, "coverage": coverage, "table": lines, "observations": options,
              "recent": recent_outcomes(data, root, now), "forged": list(forged), "transitions": transitions,
              "look_follow_through": dict(follow, decisions=follow["direct"]), "lessons": lessons,
              "basis": "행동 뒤 관측한 값. 다른 행동의 영향이 포함될 수 있습니다."}
    path = root / "agent/data/tool_experience.v3.json"
    tmp = path.with_suffix(".pending")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n")
    tmp.replace(path)
    return result
