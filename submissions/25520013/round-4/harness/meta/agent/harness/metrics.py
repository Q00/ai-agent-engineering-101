"""Measure the live loop around each overhaul deployment using existing logs."""
from collections import Counter
import math
import json
from pathlib import Path
import re
import sys
import time

HOUR = 3600
DAY = 24 * HOUR
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "meta"))
sys.path.insert(0, str(ROOT / "meta/agent"))

from market_metrics import ours
import scorecard
from sealed_ledger import hydrate
from harness.shop_stats import balance_sample, block_interval
import watchdog
from harness.supply_clock import buy_starts, missed_calls, sleep_spans


GROUP = {
    "buy": "buy", "restock": "buy",
    "price": "price", "price_rule": "price", "market_trend": "price",
    "forum": "forum", "forum_post": "forum", "forum_watch": "forum", "card_writer": "forum",
    "customers": "customers", "customer_book": "customers", "demand_map": "customers",
    "regular_model": "customers",
}
WINDOW = re.compile(r'"?opens_at"?[: =]+(\d{10})')


def rows(path):
    try:
        with Path(path).open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    value = json.loads(line)
                except ValueError:
                    continue
                if isinstance(value, dict):
                    yield value
    except FileNotFoundError:
        return


def load(root):
    now = int(time.time())
    clock_log = root / "agent/logs/agent-kit.log"
    clock = clock_log.read_bytes().splitlines() if clock_log.is_file() else []
    attempts = list(rows(root / "agent/data/standing_buy/attempts.jsonl"))
    starts = buy_starts(clock, now, now - DAY, attempts)
    return {
        "buy_starts": starts, "sleep_spans": sleep_spans(clock, now, now - DAY, attempts),
        "react": list(rows(root / "agent/logs/react.jsonl")),
        "look": list(rows(root / "agent/data/look_windows.jsonl")),
        "book": [r for r in rows(root / "agent/data/book.jsonl")
                 if isinstance(r.get("balance"), (int, float)) and "ts" in r],
        "ledger": list(rows(root / "meta/agent/cache/ledger_tail.jsonl")),
        "demand": list(rows(root / "agent/data/demand.jsonl")),
    }


def refresh_public_ledger(data, now):
    """Refresh the measurement's in-memory cache using the normal public endpoint."""
    ledger = data["ledger"]
    if not ledger:
        return
    after = ledger[-1]["seq"]
    for _ in range(30):
        page = scorecard.get(f"/api/ledger?after={after}")
        for row in page:
            if row["seq"] != after + 1:
                raise ValueError("the public ledger page is not contiguous")
            after = row["seq"]
            if row.get("round", 4) == 4:
                ledger.append(scorecard.slim(row))
        if len(page) < 500:
            data["ledger_checked_at"] = now
            return
    raise RuntimeError("public ledger did not reach a complete page")


def observation(event):
    raw = event.get("observation") or ""
    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError):
        return raw
    if isinstance(decoded, dict) and "ok" in decoded:
        return decoded.get("result") if decoded["ok"] else "FAIL: " + str(decoded.get("error", "unknown"))
    return decoded


def failure(result):
    if isinstance(result, str):
        return (result.startswith(("FAIL:", "error:"))
                or bool(re.search(r'"skip": "|"code": (?:400|403|404|429|503)', result)))
    if isinstance(result, dict):
        log = result.get("log", [])
        return bool(result.get("error") or result.get("open") is False
                    or isinstance(result.get("status"), int) and result["status"] >= 400
                    or any(row.get("skip") or (row.get("paid") and row.get("code") != 200)
                           or row.get("code") in (400, 403, 404, 429, 503) for row in log))
    return False


def window_spans(data, start, end):
    """Coverage includes windows announced in saved look or old plan/restock observations."""
    openings = {r["opens_at"] for r in data["look"] if type(r.get("opens_at")) is int}
    for event in data["react"]:
        if event.get("action") in ("plan", "restock"):
            obs = event.get("observation") or ""
            # A truncated legacy JSON observation may still contain a valid opens_at.
            match = WINDOW.search(obs.replace('\\"', '"'))
            if match:
                openings.add(int(match[1]))
            result = observation(event)
            if isinstance(result, dict) and type(result.get("opens_at")) is int:
                openings.add(result["opens_at"])
    # Distinct adjacent cached announcements can be grouped by exact opening time.
    return sorted(x for x in openings if start <= x and x + 90 <= end)


def active_buy(event, opening):
    stamp = event.get("ts", 0)
    if GROUP.get(event.get("action")) != "buy" or not opening <= stamp <= opening + 180:
        return False
    result = observation(event)
    if isinstance(result, dict):
        return result.get("open") is not False and bool(result.get("log"))
    if isinstance(result, str):
        if result.startswith('{"ok": true, "result": {'):
            return bool(re.search(r'"quoted": \[\s*"', result))
        return "공급 창 닫힘" not in result and "적격 매입 견적 없음" not in result and "매입 확정" in result
    return False


def band(data, start, end):
    moves = [r for r in data["react"] if start <= r.get("ts", 0) < end]
    decisions = [r for r in moves if r.get("action") in GROUP]
    totals = Counter((r["ts"] - start) // 600 for r in moves)
    decisions_per_block = Counter((r["ts"] - start) // 600 for r in decisions)
    share = len(decisions) / len(moves) if moves else None
    n_blocks = len(totals)
    interval = block_interval([(decisions_per_block[b], size) for b, size in totals.items()])
    share_se = (math.sqrt(n_blocks / (n_blocks - 1) * sum(
        (decisions_per_block[b] - share * size) ** 2 for b, size in totals.items())) / len(moves)
        if n_blocks > 1 else None)
    misses = []
    known = window_spans(data, start, end)
    call_windows, no_call = missed_calls(known, data.get("buy_starts", ([], None)))
    full_sleep = sum(any(left <= opening and opening + 90 <= right for left, right in data.get("sleep_spans", []))
                     for opening in call_windows)
    for opening in known:
        if not any(active_buy(r, opening) for r in moves):
            misses.append(opening)
    failures = ignored = unresolved = 0
    for i, action in enumerate(moves):
        if not failure(observation(action)):
            continue
        failures += 1
        choice = next((r for r in moves[i + 1:] if r.get("action") in
                       {"look", "plan", "sleep", action["action"], *GROUP}), None)
        if choice is None:
            unresolved += 1
        elif choice["action"] not in {"look", "plan", action["action"]}:
            ignored += 1
    from harness.episodes import path_counts
    paths = path_counts(data, start, end)
    return {
        "from": start, "to": end, "model_steps": len(moves), "decisions": len(decisions),
        "look_paths": paths,
        "decision_share": share, "decision_share_block_se": share_se, "blocks_with_steps": n_blocks,
        "decision_share_95": list(interval[1:]) if interval else None,
        "steps_per_decision": len(moves) / len(decisions) if decisions else None,
        "windows_observed": len(known), "windows_missed": len(misses),
        "windows_buy_calls_observed": len(call_windows), "windows_no_buy_call": len(no_call),
        "windows_full_sleep": full_sleep,
        "no_buy_call_opens_at": no_call, "missed_opens_at": misses, "tool_failures": failures, "ignored_failures": ignored,
        "unresolved_failures": unresolved,
    }


def point(data, end, root):
    start = end - DAY
    balances = data["book"]
    times = [r["ts"] for r in balances]
    snapshots = [balance_sample(balances, times, ts, max_age=1800) for ts in (start, end)]
    cash = snapshots[1]["balance"] - snapshots[0]["balance"] if all(snapshots) else None
    cash_samples = [row["ts"] for row in snapshots if row is not None]
    evidence = {"as_of": end, "cash_gain_24h": cash,
                "cash_book_n": len(cash_samples), "cash_book_samples": cash_samples}
    ledger = data["ledger"]
    if not ledger or ledger[0]["ts"] > start or end - data.get("ledger_checked_at", ledger[-1]["ts"]) > 120:
        return dict(evidence, revenue_24h=None, visible_revenue_24h=None, unpriced_sales_24h=None,
                    sales_24h=None, ledger_end=ledger[-1]["ts"] if ledger else None)
    cache = root / "agent/data/archive/sealed"
    amount = [hydrate(r, cache)["data"].get("amount") for r in ledger
              if r.get("kind") == "settle" and start <= r["ts"] < end and ours(r["data"])]
    visible = sum(v for v in amount if isinstance(v, (float, int)))
    unpriced = sum(not isinstance(v, (float, int)) for v in amount)
    return dict(evidence, revenue_24h=None if unpriced else visible, visible_revenue_24h=visible,
                unpriced_sales_24h=unpriced, sales_24h=len(amount), ledger_end=ledger[-1]["ts"])


def deploy_report(data, deploy, now, root, events):
    start = deploy["restarted_at"]
    after = min(start + 6 * HOUR, now)
    before_data = band(data, start - 6 * HOUR, start)
    after_data = band(data, start, after)
    for result in (before_data, after_data):
        result["model_calls"] = watchdog.model_calls(events, result["from"], result["to"])
    return {
        "version": deploy["version"], "started": start, "check10": deploy.get("check10"),
        "status": deploy["status"], "after_complete": after == start + 6 * HOUR,
        "before": before_data, "after": after_data,
        "at_before_start": point(data, start - 6 * HOUR, root),
        "at_deploy": point(data, start, root), "at_after_end": point(data, after, root),
    }


def main():
    now = int(time.time())
    deploys = json.loads((ROOT / "meta/deploys.json").read_text())
    versions = [item for item in sys.argv[1:] if not item.startswith("--")]
    requested = set(versions or ("v1.112", "v1.113", "v1.114"))
    data = load(ROOT)
    events = watchdog.kit_events()
    ledger_error = None
    if "--refresh-ledger" in sys.argv:
        try:
            refresh_public_ledger(data, now)
        except (OSError, ValueError, RuntimeError) as exc:
            ledger_error = str(exc)[:150]
    print(json.dumps({"as_of": now, "ledger_error": ledger_error, "deployments": [
        deploy_report(data, d, now, ROOT, events) for d in deploys if d["version"] in requested
    ]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
