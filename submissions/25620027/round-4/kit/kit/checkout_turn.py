# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Render customer responses from the same resolved request used to issue tickets."""

from collections import Counter, defaultdict
import re

from checkout_policy import PURCHASE, _terms_match
from checkout_scope import compile_lines


def build_current_lines(text, catalog, intent, *, task, now, previous=(), history=(), bound_scope=None, review=None,
                        verified_reason=None):
    """The optional reviewer proposes raw evidence spans, never facts or prices."""
    catalog = tuple(catalog)
    compile_current = lambda raw: compile_lines(
        raw, catalog, intent, bound_scope=bound_scope if raw == text else None,
        task=task, now=now, previous=previous, history=history)
    lines = compile_current(text)
    has_issues = any(line["mode"] in PURCHASE for line in lines)
    has_info = any(line["mode"] == "information" for line in lines)
    if verified_reason in ("rule_conflict", "eligibility_reason_unknown"):
        reason = verified_reason
    elif has_issues and has_info and any(not line["skus"] for line in lines):
        reason = "mixed_actions"
    elif any(line.get("reason") == "original_unconfirmed" for line in lines):
        reason = "prior_reference_unresolved"
    elif not lines or any(not line["skus"] for line in lines):
        reason = "subject_unresolved"
    else:
        return lines
    if review is None:
        return lines
    try:
        spans = review(text, reason)
    except (OSError, TypeError, ValueError):
        spans = None
    if not isinstance(spans, (tuple, list)):
        return lines
    # A proposed span may only clarify a full original clause. Cutting off a
    # refusal or a defer condition must not turn part of that clause into an order.
    clarified = []
    original_clauses = {part.strip() for part in intent["turn_clauses"](text)}
    order_held = (intent["EXPLICIT_CHECKOUT_HOLD"].search(text)
                  or intent["NO_CHECKOUT_YET_84"].search(text) or intent["TURN_DEFER"].search(text))
    for span in spans[:8]:
        if (not isinstance(span, str) or not 3 <= len(span) <= 300 or span not in text
                or "\n" in span or not re.search(r"[가-힣]", span)):
            continue
        possible = [line for line in compile_current(span) if line["skus"]
                    and line["mode"] in ("information", "issue")]
        if len(possible) != 1:
            continue
        item = possible[0]
        if any(set(item["skus"]) & set(line["skus"]) for line in (*lines, *clarified)):
            continue
        subject = item.get("subject") or "이 품목"
        if (span.strip() in original_clauses and not intent["TURN_DECLINE"].search(span)
                and (item["mode"] == "information" or not order_held and intent["SEND_CHECKOUT"].search(span))):
            clarified.append({**item, "id": f"review-{len(clarified)}"})
        else:
            clarified.append({"id": f"review-{len(clarified)}", "mode": "defer", "skus": item["skus"],
                              "subject": subject, "reason": "subject_unresolved"})
    return (*lines, *clarified)


def _quote_line(offer, now):
    name = " ".join(offer["name"].split())
    grade, price = offer["grade"], offer["price"]
    expiry = offer.get("item_expires_at")
    if type(expiry) is int and expiry > now:
        hours, minutes = divmod((expiry - now) // 60, 60)
        life = f" · 남은 기한 {hours}시간 {minutes}분"
    else:
        life = ""
    return f"{name} · {grade}등급 · {price:,}원{life}"


def _confirm_previous(line):
    grade, price = line["previous_grade"], line["previous_price"]
    return f"앞서 전달한 결제서는 {line['subject']} {grade}등급 {price:,}원입니다."


def _unfilled(line, candidates, checked_skus, now):
    name = line.get("subject") or "요청하신 품목"
    if line.get("reason") == "original_unconfirmed":
        return f"{name}의 이전 결제서와 현재 조건을 확인하지 못했습니다."
    if line.get("reason") == "previous_offer_unconfirmed":
        return f"{name}의 브랜드와 포장을 확인하지 못했습니다. 원하시는 상품명을 말씀해 주세요."
    if line.get("reason") == "subject_unresolved":
        return f"{name}은 재고만 확인할까요, 결제서도 보내드릴까요?"
    if not line["skus"] or not checked_skus.issuperset(line["skus"]):
        return f"{name}의 지금 재고와 조건을 확인하지 못했습니다."
    if not candidates:
        return f"{name} · 지금 재고가 없습니다."
    if any(row.get("available") is True and _terms_match(line, row, now) for row in candidates):
        if line["mode"] == "reissue":
            return f"{name}의 기존 결제·송금 상태를 먼저 확인해야 새 결제서를 드릴 수 있습니다."
        return f"{name}의 재고는 확인했지만 결제서 발급 여부는 확인하지 못했습니다."
    if any(row.get("reason") == "reserved" and _terms_match(line, row, now) for row in candidates):
        return f"{name}는 지금 다른 손님이 결제 대기 중입니다."
    if line.get("require_certificate_grade") and any(
            row.get("certificate_grade") != row.get("grade") for row in candidates):
        return f"{name}의 시장 인증서에서 요청하신 등급을 확인하지 못했습니다."
    if any(row.get("reason") == "price_block" for row in candidates):
        return f"{name}는 재고가 있지만 현재 결제 가격을 확인하지 못했습니다."
    grade = line.get("grades")
    wanted = f" {grade[0]}등급" if grade and len(grade) == 1 else ""
    price = f" {line['price']:,}원" if "price" in line else ""
    if "max_price" in line:
        price = f" {line['max_price']:,}원 이하"
    if min_life := line.get("min_remaining_s"):
        days, remainder = divmod(min_life, 86400)
        minimum = f"{days}일" if days and not remainder else f"{min_life / 3600:g}시간"
        if not any(type(row.get("item_expires_at")) is int and row["item_expires_at"] - now >= min_life
                   for row in candidates):
            return f"{name}는 남은 기한 {minimum} 이상인 재고가 지금 없습니다."
        other_terms = {field: value for field, value in line.items() if field != "min_remaining_s"}
        comparable = [row for row in candidates if _terms_match(other_terms, row, now)]
        if comparable and not any(_terms_match(line, row, now) for row in comparable):
            return f"{name}{wanted}{price}에 남은 기한이 {minimum} 이상인 재고가 지금 없습니다."
    return f"{name}{wanted}{price} 조건에 맞는 재고를 확인하지 못했습니다."


def render_current_turn(turn, quotes, checked_skus, matched, approved, *,
                        include_order_lines=True, recovery_states=None):
    """Use authenticated quote/stock facts and only the confirmed current attachments."""
    by_sku = defaultdict(list)
    for quote in quotes:
        by_sku[quote["sku"]].append(quote)
    checkout_by_line = defaultdict(list)
    for offer in approved:
        if line_id := matched.get(offer.get("digest")):
            checkout_by_line[line_id].append(offer)
    lines = []
    for line in turn.lines:
        if line["mode"] == "reject":
            continue
        payment = (recovery_states or {}).get(line.get("previous_checkout"), {})
        if line["mode"] == "reissue" and payment.get("state") == "settled":
            lines.append(f"{line['subject']} 주문은 이미 정산됐습니다. 영수증은 시장 원장 #{payment['seq']}입니다.")
            continue
        if line["mode"] == "reissue" and payment.get("state") == "pending":
            lines.append(f"{line['subject']} 주문의 송금 상태를 확인 중입니다. 확인될 때까지 추가 송금하지 말아 주세요.")
            continue
        candidates = [quote for sku in line["skus"] for quote in by_sku[sku]]
        if line["mode"] == "information":
            if line.get("previous_checkout"):
                lines.append(_confirm_previous(line))
                if line.get("previous_document_only"):
                    continue
            options = [quote for quote in candidates if quote.get("available") is True
                       and _terms_match(line, quote, turn.now)]
            if options:
                displayed = [_quote_line(quote, turn.now) for quote in options]
                if line.get("show_quantity"):
                    displayed = [f"{label} · 재고 {count}개" for label, count in Counter(displayed).items()]
                lines.extend("재고 안내 · " + label for label in displayed)
                continue
        if line["mode"] in PURCHASE and (orders := checkout_by_line[line["id"]]):
            if include_order_lines:
                lines.extend(_quote_line(offer, turn.now) for offer in orders)
            continue
        lines.append(_unfilled(line, candidates, checked_skus, turn.now))
    if turn.lines and not approved:
        lines.append("새 결제서는 보내지 않았습니다.")
    return "\n".join(dict.fromkeys(lines))
