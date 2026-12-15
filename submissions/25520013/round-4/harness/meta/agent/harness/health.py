"""Evidence for the meta agent's health and outcome decisions."""
from collections import Counter
import fcntl
from pathlib import Path
import json
import re

from harness import assortment, market_observation, metrics, window_wake


def rows(path):
    try:
        with path.open() as stream:
            for line in stream:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict) and isinstance(row.get("ts"), (int, float)):
                    yield row
    except FileNotFoundError:
        return


def in_band(items, start, end):
    return [r for r in items if start <= r.get("ts", 0) < end]


COVER = re.compile(r'\(([A-Za-z0-9_-]+)\) ([ABC]) (\d+)개 · 최근 24h 판매 (\d+)개 · 약 (\d+)시간분')
FILLED = re.compile(r'(G[0-9a-fA-F]{8})\s+((?:[ABC] \d+개(?:\s+|$))+)')


def coverage_seen(text):
    return {(sku, grade): (int(held), int(sales), int(hours))
            for sku, grade, held, sales, hours in COVER.findall(text)}


def decision_repetitions(steps):
    """Relate the actual look displayed to the later observed inventory and sales."""
    visible = {}
    viewed_at = None
    repeated = {}
    for row in sorted(steps, key=lambda event: event['ts']):
        action = row.get('action')
        text = str(metrics.observation(row) or '')
        if action == 'look':
            visible = coverage_seen(text)
            viewed_at = row["ts"]
            continue
        if action == "sleep":
            visible = {}
        if action != 'buy' or not visible or viewed_at is None or row["ts"] - viewed_at > 300:
            continue
        after = coverage_seen(text)
        filled_text = re.search(r'확정 등급 ([^/\n]+)', text)
        if not filled_text:
            continue
        for sku, grade_text in FILLED.findall(filled_text.group(1).strip()):
            for grade, quantity in re.findall(r'([ABC]) (\d+)개', grade_text):
                key = (sku, grade)
                old, new = visible.get(key), after.get(key)
                if not old or not new or new[0] <= old[0] or new[1] > old[1] or new[2] <= old[2]:
                    continue
                repeated.setdefault(key, []).append(dict(ts=row['ts'], look_ts=viewed_at, before=old, after=new,
                                                          confirmed=int(quantity), args=row.get("args", {})))
    return [{"action": "confirmed_buy", "sku": sku, "grade": grade, "intervals": events[-5:], "n": len(events)}
            for (sku, grade), events in repeated.items() if len(events) >= 2]


PROJECTED_COVER = re.compile(r'(G[0-9a-fA-F]{8})(?: ([ABC])등급)? 보유 (\d+)개 = 약 (\d+(?:\.\d+)?)시간분')
FORUM_ID = re.compile(r'(?<!\d)(\d+)번')
POST_ID = re.compile(r'\s*([1-9][0-9]{0,9})(?:\s*번)?\s*')


def confirmations(text):
    found = re.search(r'확정 등급 ([^/\n]+)', text)
    if not found:
        return {}
    return {(sku, grade): int(quantity) for sku, values in FILLED.findall(found[1].strip())
            for grade, quantity in re.findall(r'([ABC]) (\d+)개', values)}


def repeated_failures_after_observation(steps):
    stock, visible_posts, groups = {}, {}, {}
    for row in sorted(steps, key=lambda event: event["ts"]):
        action, stamp = row.get("action"), row["ts"]
        args = row.get("args") or {}
        result = str(metrics.observation(row) or "")
        recorded = dict(coverage_seen(result))
        recorded.update({(sku, grade or None): (int(units), None, float(hours))
                         for sku, grade, units, hours in PROJECTED_COVER.findall(result)})
        if action == "buy" and args.get("mode") in (None, "buy") and "매입 확정" in result:
            filled = confirmations(result)
            for item in args.get("items", []):
                if not isinstance(item, dict) or type(item.get("qty")) is not int:
                    continue
                key = item.get("sku"), item.get("grade")
                if key[1] not in {"A", "B", "C"}:
                    continue
                quantity = item["qty"]
                observed = stock.get(key)
                after = recorded.get(key)
                actual = filled.get(key, 0)
                if actual >= quantity or not (observed or after):
                    continue
                source = observed or dict(ts=stamp, tool=action, stock=after)
                if source["stock"][0] <= 0:
                    continue
                group = "buy", *key, quantity
                groups.setdefault(group, []).append(dict(ts=stamp, observed=source,
                                                          earlier_observation=source["ts"] < stamp,
                                                          confirmed=actual, requested=quantity))
        if action in {"look", "buy"}:
            stock.update({key: dict(ts=stamp, tool=action, stock=value) for key, value in recorded.items()})
        if action == "look" or action == "forum" and args.get("mode", "read") == "read":
            visible_posts.update({int(post_id): dict(ts=stamp, tool=action)
                                  for post_id in FORUM_ID.findall(result) if int(post_id) > 1000})
        if action == "forum" and args.get("mode") == "reply":
            match = POST_ID.fullmatch(str(args.get("id", "")))
            if match and (seen := visible_posts.get(int(match[1]))) and result.startswith("FAIL:"):
                key = "forum", int(match[1])
                groups.setdefault(key, []).append(dict(ts=stamp, observed=seen, earlier_observation=True,
                                                        error=result.splitlines()[0][:150]))
    return [dict(action=key[0], sku=key[1], grade=key[2], requested=key[3], n=len(events), intervals=events[-6:])
            if key[0] == "buy" else dict(action="forum", post_id=key[1], n=len(events), intervals=events[-6:])
            for key, events in groups.items()
            if len(events) >= 2 and any(event["earlier_observation"] for event in events[1:])]


def price_coverage(stock, prices):
    missing = Counter(u["sku"] for u in assortment.grades_and_units(stock)
                      if u.get("sku") and u.get("unit") and
                      not (isinstance(prices.get(u["unit"]), dict)
                           and type(prices[u["unit"]]["price"]) is int
                           and prices[u["unit"]].get("price") > 0))
    return dict(missing)


def evaluate_evidence(steps):
    observed = [row for row in steps if row.get("observation") is not None]
    errors = [(row, str(metrics.observation(row))) for row in observed
              if str(metrics.observation(row)).startswith("FAIL:")]
    failures = Counter(str(row.get("action") or "미확인") for row, _ in errors)
    examples = [dict(ts=row["ts"], tool=row.get("action"), args=row.get("args", {}),
                     reason=error.splitlines()[0][:140]) for row, error in errors[-6:]]
    repeats = decision_repetitions(observed) + repeated_failures_after_observation(observed)
    return {
        "decision_repeated_with_observation": {"flag": bool(repeats), "cases": repeats},
        "tool_failure": {"flag": bool(failures), "count": sum(failures.values()),
                         "by_tool": dict(failures), "observations": len(observed), "examples": examples},
    }


def replay(root, start, end):
    return evaluate_evidence(in_band(rows(root / "agent/logs/react.jsonl"), start, end))


def active_cutover(root):
    releases = assortment.read(root / "meta/deploys.json", [])
    active = next((r for r in reversed(releases) if r["status"] in {"watch", "kept"}), {})
    return active.get("restarted_at") or active.get("ts") or 0


def classify_reason(value):
    reason = str(value or "")
    if "시장 비교 가격 없음" in reason:
        return "비교가 없음"
    if re.search(r"margin|마진|바닥가|식품 견적 기준|food quote|판가", reason):
        return "마진·가격·등급 기준"
    if "동일 견적" in reason:
        return "직전 거절 견적과 동일"
    return reason or "적격 견적 없음"


def evaluate(root, now):
    agent = root / "agent"
    stock = assortment.read(agent / "data/stock.json", {})
    prices = assortment.read(agent / "data/prices.json", {})
    missing = price_coverage(stock, prices)
    start = now - 21600
    since_release = max(start, active_cutover(root))
    signals = replay(root, start, now + 1)
    if since_release > start:
        signals["tool_failure"] = replay(root, since_release, now + 1)["tool_failure"]
    observation = assortment.read(agent / "data/look.json", {})
    shown = observation.get("stock_unpriced")
    stock_path = agent / "data/stock.json"
    try:
        same_snapshot = observation.get("ts", 0) >= int(stock_path.stat().st_mtime)
    except OSError:
        same_snapshot = False
    wrong = same_snapshot and type(shown) is int and shown != sum(missing.values())
    absent = bool(missing) and type(shown) is not int
    signals["observation_wrong_or_missing"] = {
        "flag": wrong or absent, "stock_unpriced": sum(missing.values()),
        "look_unpriced": shown, "same_snapshot": same_snapshot, "by_sku": missing,
    }
    market = assortment.read(agent / market_observation.OBSERVATION, {})
    signals["throughput_gap_with_observed_behavior"] = market_observation.diagnose(market, now)
    return {"ts": now, "active_cases": [name for name, signal in signals.items() if signal["flag"]],
            "signals": signals}


def quote_history(agent, start):
    history = {}
    for event in assortment.recent_rows(agent / "data/standing_buy/evidence.jsonl", start):
        for sku, row in event.get("items", {}).items():
            history.setdefault(sku, []).append(row)
    old = {}
    for row in assortment.recent_rows(agent / "data/standing_buy/quote_rejections.jsonl", start):
        if row.get("sku") and row["sku"] not in history:
            old.setdefault(row["sku"], []).append({"quoted": len(row.get("units") or ()), "bought": 0,
                                                   "reason": " · ".join(row.get("rejected_by") or ())})
    return dict(old, **history)


def environment_followups(root, state):
    source = root / "agent/toolsrc/look/logic.py"
    available = source.is_file() and "EVIDENCE_FEEDBACK = True" in source.read_text(encoding="utf-8")
    found = state["signals"].get("decision_repeated_with_observation", {}).get("cases", [])
    notes = []
    for case in found:
        if not case.get("intervals"):
            continue
        last = case["intervals"][-1]
        if case.get("action") == "buy":
            units, _, hours = last["observed"]["stock"]
            confirmations = "/".join(str(row["confirmed"]) for row in case["intervals"])
            subject = f"{case['sku']} {case['grade']}등급"
            line = (f"{subject} {case['requested']}개 요청 {case['n']}회 · 앞서 표시한 보유 {units}개 약 {hours:g}시간분"
                    f" · 확인된 매입 {confirmations}개")
        elif case.get("action") == "confirmed_buy":
            units, sales, hours = last["before"]
            after = last["after"]
            subject = f"{case['sku']} {case['grade']}등급"
            line = (f"{subject} 보유 {units}개 약 {hours}시간분 확인 뒤 매입 {case['n']}회"
                    f" · 최근 확인 당시 {after[0]}개 약 {after[2]}시간분, 판매 {sales}개로 같음")
        elif case.get("action") == "forum":
            subject = f"포럼 {case['post_id']}번"
            line = f"{subject} 답글 실패 {case['n']}회 · 최근 사유 {last['error'].removeprefix('FAIL: ')}"
        else:
            continue
        identity = f"{subject}:{case.get('requested', '')}:{last['ts']}"
        notes.append(dict(id=identity, subject=subject, line=line, observed_at=last["ts"],
                          case="decision_repeated_with_observation",
                          action="publish_look_observation", status="published" if available else "prepared"))
    recent = {}
    for note in sorted(notes, key=lambda row: row["observed_at"], reverse=True):
        if note["subject"] not in recent:
            recent[note["subject"]] = note
    notes = list(recent.values())
    focus = next((note for note in notes if note["subject"].endswith("등급")), None)
    if focus:
        notes = [focus, *[note for note in notes if note is not focus]]
    notes = notes[:3]
    activity = state["signals"].get("throughput_gap_with_observed_behavior", {})
    if activity.get("flag"):
        subject = "처리량과 공급 창"
        own = activity["own"]
        rival = activity["peers"][0]
        line = (f"24h 판매 {own['sales']}건·매입 {own['breadth']}종, {rival['rank']}위 {rival['sales']}건·{rival['breadth']}종"
                f" · 최근 {activity['windows']}창 중 휴면 겹침 {activity['sleep_windows']}창"
                + (f" · 요청한 창의 품목수 중앙 {activity['median_requested_skus']:g}종"
                   if activity["median_requested_skus"] is not None else ""))
        market_on = available and "MARKET_OBSERVATIONS = True" in source.read_text(encoding="utf-8")
        notes.append(dict(id=f"{subject}:{state['ts'] // 3600}", subject=subject, line=line,
                          case="throughput_gap_with_observed_behavior",
                          observed_at=state["ts"], action="publish_look_market_observations",
                          status="published" if market_on else "prepared"))
    return notes


def _tick(root, now):
    """Publish evidence and journal incident transitions once. Reuse the normal meta model for triage."""
    folder = root / "meta/agent"
    cache = folder / "cache/harness_health.json"
    old = assortment.read(cache, {})
    review = old.get("reviews", {})
    current = evaluate(root, now)
    active = current["active_cases"]
    next_review = []
    for name in active:
        first = name not in (old.get("active_cases") or [])
        last = review.get(name) or {}
        if first or not last.get("started") or (now - last["started"] >= 3600 and not last.get("resolved")):
            next_review.append(name)
        if first:
            review.pop(name, None)
    for name in set(review) - set(active):
        review.pop(name, None)
    current["reviews"] = review
    current["review_pending"] = next_review
    current["environment_followups"] = environment_followups(root, current)
    prior_actions = {(row["id"], row["status"]) for row in old.get("environment_followups", [])}
    updates = [row for row in current["environment_followups"] if (row["id"], row["status"]) not in prior_actions]
    if active != (old.get("active_cases") or []):
        event = {"ts": now, "action": "health_detection", "ok": True, "active": active,
                 "evidence": {name: current["signals"][name] for name in active}}
        with (folder / "decisions.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")
    save(cache, current)
    if updates:
        with (folder / "decisions.jsonl").open("a", encoding="utf-8") as stream:
            for update in updates:
                stream.write(json.dumps({"ts": now, "action": "health_environment_followup",
                                         "case": update["case"], "followup": update,
                                         "ok": True}, ensure_ascii=False) + "\n")
    return current


def save(path, evidence):
    temporary = path.with_suffix(".next")
    temporary.write_text(json.dumps(evidence, ensure_ascii=False, indent=1) + "\n")
    temporary.replace(path)


def tick(root, now):
    cache = root / "meta/agent/cache"
    cache.mkdir(parents=True, exist_ok=True)
    if root.resolve() == metrics.ROOT:
        try:
            window_wake.arm(root, now)
        except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
            print("supply wake:", type(exc).__name__, str(exc)[:120])
    with (cache / "harness_health.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = _tick(root, now)
    try:
        if root.resolve() == metrics.ROOT:
            market_observation.refresh(root, now)
    except (OSError, KeyError, TypeError, ValueError, RuntimeError) as exc:
        # Keep the last complete snapshot and make stale evidence visible by its timestamp.
        print("market observations:", type(exc).__name__, str(exc)[:150])
    return state


def review(root, evidence, result, now):
    cache = root / "meta/agent/cache"
    drafts = [row.get("version") for row in result.get("queue_ops", [])
              if row.get("ok") and row.get("op") == "draft"]
    with (cache / "harness_health.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        latest = assortment.read(cache / "harness_health.json", evidence)
        for name in evidence.get("review_pending", []):
            if name not in latest["active_cases"]:
                continue
            claimed = (result.get("incident_actions") or {}).get(name)
            published = name in {"decision_repeated_with_observation", "throughput_gap_with_observed_behavior"} and any(
                row["status"] == "published" and row.get("case", "decision_repeated_with_observation") == name
                for row in latest.get("environment_followups", []))
            handled = claimed in drafts or published
            latest["reviews"][name] = {"started": now, "run": result.get("run"),
                                      "resolved": handled, "drafts": drafts}
        save(cache / "harness_health.json", latest)
