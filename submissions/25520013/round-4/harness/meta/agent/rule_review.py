"""Evidence and status for rules in the brief and the shop playbook."""
import datetime
import hashlib
import re

KST = datetime.timezone(datetime.timedelta(hours=9))
BRIEF = re.compile(r"^- \[(R\d+) ([^;]+);([^;]+);([^\]]+)\] (.+)$", re.M)
RANK_CLAIM = re.compile(r"(?:(?<!\d)1위\s*(?:유지\s*중|다|입니다)|currently (?:rank(?:ed)? )?(?:1|first)\b|(?:we are|still) (?:number |no\. |rank )?(?:1|first)\b)", re.I)
REFUND_CLAIM = "이번 환불 검증에서 신규 승인·검토 건이 없"
STATES = {"유지", "폐기"}


def digest_key(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def entries(brief, playbook):
    for id_, date, window, revisit, rule in BRIEF.findall(brief):
        yield dict(id=id_, text=rule, date=date, window=window, revisit=revisit)
    for item in playbook.get("items", []):
        if not all(isinstance(item.get(key), str) for key in ("id", "text")):
            continue
        result = item.get("result") if playbook.get("scoring") == "book_outcomes_v1" else None
        start = (result or {}).get("start")
        stamp = start or item.get("added")
        date = datetime.datetime.fromtimestamp(stamp, KST).date().isoformat() if stamp else "?"
        if not start and stamp:
            date += " 등록"
        window = "적용 후 3 h" if start else "미기록"
        yield dict(id=item["id"], text=item["text"], date=date, window=window,
                   revisit="새 적용의 장부 현금·재고·정산, 같은 시간대 기준선", result=result)


def check(rule, tick, observed_at, refunds):
    if RANK_CLAIM.search(rule["text"]):
        rank = tick.get("rank")
        if type(rank) is not int or not 0 <= observed_at - (tick.get("ts") or 0) <= 1200:
            return "state.jsonl 최신 순위 없음"
        if rank != 1:
            return f"state.jsonl 최신 순위 {rank}위"
    if REFUND_CLAIM in rule["text"]:
        pending, review = refunds.get("pending"), refunds.get("review")
        if isinstance(pending, int) and isinstance(review, int) and (pending or review):
            return f"현재 환불 대기 {pending}, 검토 {review}"
    result = rule.get("result") or {}
    actual, baseline = result.get("after"), result.get("baseline")
    if actual and baseline and result.get("baseline_n", 0) >= 2:
        cash, sales = [a - b for a, b in zip(actual, baseline)]
        if cash <= 0 and sales <= 0 and (cash or sales):
            return f"적용 후 3 h 같은 시간대 기준선 대비 장부 현금+재고 {cash:+g}, 정산 {sales:+g}"
    if rule["id"] in {"R03", "R17", "R18", "R19", "R20", "R21", "R25"} and (
        rule["window"] == "?" or rule["date"] == "?"
    ):
        return "과거 실측의 날짜 또는 비교 창 미확인"
    return None


def inspect(brief, playbook, tick, observed_at, refunds, resolutions):
    results = []
    for rule in entries(brief, playbook):
        problem = check(rule, tick, observed_at, refunds)
        fingerprint = digest_key("\n".join(rule[key] for key in ("text", "revisit")))
        source_ts = (rule.get("result") or {}).get("start")
        if RANK_CLAIM.search(rule["text"]) or REFUND_CLAIM in rule["text"]:
            source_ts = tick.get("ts")
        evidence = digest_key(f"{problem}\n{source_ts}") if problem else None
        previous = resolutions.get(rule["id"]) or {}
        matching = previous.get("fingerprint") == fingerprint
        status = previous.get("status") if matching else None
        if status != "폐기":
            status = "확인 필요" if problem and (not matching or previous.get("evidence") != evidence) else (
                "유지" if status == "유지" else "관찰"
            )
        results.append(dict(rule, fingerprint=fingerprint, evidence=evidence, problem=problem,
                            status=status, basis=previous.get("basis") if matching else None))
    return results


def apply(edits, current, resolutions):
    """Apply decisions to pending rules only, matched to the reviewed rule and evidence."""
    applied = []
    if not isinstance(edits, list):
        return applied
    pending = {rule["id"]: rule for rule in current if rule["status"] == "확인 필요"}
    for edit in edits[:24]:
        if not isinstance(edit, dict):
            continue
        id_, state, basis = edit.get("id"), edit.get("status"), edit.get("basis")
        if not isinstance(id_, str) or not isinstance(state, str) or state not in STATES:
            continue
        rule = pending.get(id_)
        if not rule or edit.get("evidence") != rule["evidence"]:
            continue
        if not isinstance(basis, str) or not (10 <= len(basis.strip()) <= 240):
            continue
        resolutions[id_] = {key: rule[key] for key in ("fingerprint", "evidence")}
        resolutions[id_].update(status=state, basis=" ".join(basis.split()))
        pending.pop(id_)
        applied.append(id_)
    return applied


def active_brief(brief, rules):
    discarded = {rule["id"] for rule in rules if rule["status"] == "폐기"}
    return BRIEF.sub(lambda match: "" if match[1] in discarded else match[0], brief)
