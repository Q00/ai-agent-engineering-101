"""Private talk() offers and explicit consent for a signed one-unit receipt."""
import hmac
import os
import re
import time
from uuid import uuid4

import psycopg
from psycopg.rows import dict_row

from checkout_service import CheckoutService, Kit
from market_offer import current_offer, negotiate_bid
from market_inventory import inventory_units
from negotiation import canonical, identifier
from talk_prices import price_reply
from stock_inquiry import stock_question, stock_reply
from purchase_conditions import (GRADE, conditional_inquiry, confirmed_terms, matching_skus, read_conditions,
                                 refers_to_offer, selected_item, selection_matches)

LIFETIME = 600
PRIVATE_TASK = re.compile(r"talk-[0-9a-f]{32}")
REQUEST = re.compile(
    r"(?:(?P<command>구매\s*제안)\s+)?(?:SKU\s+)?(?:(?P<item>[\w.:-]+(?:[ \t]+[\w.:-]+){0,5})\s+)?"
    r"(?P<grade>[ABC])\s*(?:등급)?\s*1\s*(?:포|개)"
    r"(?:\s*(?P<intent>구매\s*제안(?:합니다)?|부탁(?:해요|합니다)?|주세요|구매할게요|살게요|원해요))?", re.I)
CONFIRM = re.compile(r"(?:(?:네|예)[, ]*)?(?:(?:이|그)\s*(?:조건|제안|가격)(?:으로|대로)\s*)?"
                     r"(?:구매\s*확정(?:합니다|할게요)?|구매할게요|살게요|구매하겠습니다|결제\s*진행해\s*주세요)[.!~ ]*")
ACCEPT_TERMS = re.compile(r"(?:(?:네[, ]*|좋아요[,. ]*)?(?:(?:그|이|해당)\s*(?:제안|조건|가격)(?:이?면|으로|대로)|(?:기한(?:이)?\s*)?괜찮(?:아요|습니다))[, .]*)?결제서(?:를)?\s*(?:주세요|부탁(?:해요|합니다|드려요))[.!]?")
CLEAR = {"kind": "no_checkout"}


def purchase_request(text):
    """An additional question or check in the same turn can only request a quote."""
    text = text.strip()
    match = REQUEST.match(text)
    if not match:
        return None
    remainder = text[match.end():]
    if remainder and remainder[0] not in " .,!?。！？，\t\n\r":
        return None
    followup = remainder.lstrip(" .,!?。！？，\t\n\r").strip()
    if followup:
        if not (match["command"] or match["intent"] or "결제서" in followup):
            return None
        if re.search(r"취소|말고|대신|변경|안\s*(?:살|사|할)|[0-9]+\s*(?:개|포)", followup):
            return None
        if not re.search(r"(?:[?？]|나요|까요|습니까|궁금합니다|알려\s*주세요|문의)[.!。]?$", followup):
            return None
    return match["item"], match["grade"].upper()


def handles_forum_purchase(msg):
    if not isinstance(msg, dict) or msg.get("role") != "ROLE_USER":
        return False
    parts = msg.get("parts")
    if not isinstance(parts, list) or len(parts) != 1 or not isinstance(parts[0], dict):
        return False
    text = parts[0].get("text")
    if not isinstance(text, str) or "data" in parts[0]:
        return False
    return bool(PRIVATE_TASK.fullmatch(str(msg.get("taskId", ""))) or purchase_request(text)
                or conditional_inquiry(text) or selected_item(text))


def answer(task, text, artifact=None):
    result = {"id": task, "contextId": task, "status": {"state": "TASK_STATE_INPUT_REQUIRED",
              "message": {"role": "ROLE_AGENT", "messageId": uuid4().hex, "parts": [{"text": text}]}}}
    if artifact is not None:
        result["artifacts"] = [{"artifactId": uuid4().hex, "parts": [{"data": artifact}]}]
    return result


def resolve_sku(ctx, item, grade):
    if identifier(item):
        return item
    units = inventory_units(ctx, None, ctx["addresses"]["shop"])
    skus = {u["sku"] for u in units.values() if u["grade"] == grade
            and (not item or item in (u.get("name") or ""))}
    return skus.pop() if len(skus) == 1 else None


def start(ctx, msg, author, item, grade, conditions=None):
    # Bind the private continuation to the exact proposal and conversation.
    terms = ["talk-receipt-v1", ctx["market"], ctx["name"], author, msg.get("taskId"), msg["messageId"], item, grade]
    if conditions is not None:
        terms.append(conditions)
    binding = canonical(terms)
    task = "talk-" + hmac.digest(ctx["tokens"]["shop"].encode(), binding, "sha256").hex()[:32]
    sku = resolve_sku(ctx, item, grade)
    if sku is None:
        return answer(task, "‘참고가’로 재고를 확인한 뒤 ‘구매제안 SKU B등급 1개’처럼 요청해 주세요.", CLEAR)
    action = dict(buyer="talk:" + author, item=sku, taskId=task, contextId=f"talk:{grade}",
                  proofExpiresAt=int((time.time()+LIFETIME)*1000))
    offer = current_offer(ctx, action, grade=grade, ttl=LIFETIME, conditions=conditions)
    if not offer:
        if conditions:
            return answer(task, f"{sku} 1개에 대해 요청한 조건을 모두 확인할 수 있는 판매 재고가 없습니다. "
                          + ("기한이 등록되지 않았거나 요청한 최소 기한을 충족하지 않는 재고는 제외합니다. " if conditions["wants_expiry"] else "") +
                          "상품 등급·예산·최소 남은 기한을 바꾸시려면 새 조건을 알려 주세요.", CLEAR)
        return answer(task, "요청하신 상품·등급으로 제안할 재고가 없습니다. ‘참고가’로 다시 확인해 주세요.", CLEAR)
    return quote_answer(task, sku, offer.get("grade", grade), offer["price"], offer["version"],
                        offer["expiresAt"]/1000, offer.get("conditions"))


def quote_answer(task, sku, grade, price, version, expires, conditions=None):
    facts = ""
    if conditions:
        end = conditions["unit_expires_at"]
        if end is not None:
            minutes = max(0, int((end - time.time()) // 60))
            facts = f"선택한 재고의 남은 기한은 {minutes//1440}일 {minutes//60%24}시간 {minutes%60}분입니다. "
        else:
            facts = "이 재고에는 시장에 등록된 만료 시각이 없습니다. "
        facts += "안내된 상품 조건을 확인한 뒤 결정해 주세요. "

    ttl = max(0, int(expires-time.time()))
    return answer(task, f"{sku} {grade}등급 1개 제안은 {price:,} credits입니다. {facts}제안 유효시간은 {ttl}초입니다. "
                  f"발급 직전에 재고 등급을 다시 확인하고 결제서에 {grade}등급을 표시합니다. "
                  f"제안 ID {version}{confirmed_terms(conditions)}\n"
                  "이 조건으로 구매하시려면 같은 대화에 ‘구매 확정’이라고 보내 주세요.", CLEAR)


def confirm_receipt(db, ctx, row, message_id, mind, accepts_offer):
    task, buyer = row["task_id"], row["buyer"]
    grade = row["context_id"].split(":")[1]
    signer = ctx["signer"]
    service = CheckoutService(db, row["context_id"], Kit({**ctx, "signer": signer.url, "cap": None}, {}, False))
    # A session lock serializes model calls without holding a row lock during approval.
    # This dedicated connection closes on return. Cancellation can still revoke the grant.
    if not db.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 1)) AS acquired",
                      (task,)).fetchone()["acquired"]:
        return answer(task, "구매 확인이 진행 중입니다. 잠시 후 같은 대화에서 다시 확인해 주세요.")

    def mark(stage):
        db.execute("""UPDATE negotiation_grant SET forum_stage=%s,forum_stage_at=clock_timestamp()
                      WHERE trade_id=%s AND revoked_at IS NULL AND customer_receipt IS NULL""",
                   (stage, row["trade_id"]))

    offer = dict(taskId=task, item=row["sku"], price=row["unit_price"], unit=row["inventory_unit"],
                 version=row["offer_version"], expiresAt=row["expires_at"]*1000)
    current = service.grant(offer, buyer)
    if not current or current["context_id"] != f"talk:{grade}":
        return answer(task, "유효한 제안이 없습니다. 다시 제안해 주세요.", CLEAR)
    if not current["customer_receipt"]:
        db.execute("""UPDATE negotiation_grant SET forum_stage='awaiting_model', forum_attempt=forum_attempt+1,
                      forum_stage_at=clock_timestamp() WHERE trade_id=%s AND revoked_at IS NULL""", (row["trade_id"],))
        review = {**offer, "taskId": offer["version"], "grade": grade, "quantity": 1,
                  "conditions": row["offer_conditions"]}
        status, detail = accepts_offer(mind, buyer, review)
        if status != "approved":
            mark(status)
            return answer(task, "상점이 구매 확정을 보류했습니다." if status == "approval_held" else detail, CLEAR)
    cap = signer.checkout_grant()
    try:
        service.kit = Kit({**ctx, "signer": signer.url, "cap": cap}, {}, False)
        artifact = service.customer_receipt(offer, buyer, message_id, grade, service.receipt_binding(row))
    except (psycopg.Error, OSError, KeyError, ValueError):
        mark("issue_failed")
        raise
    finally:
        signer.revoke(cap)
    if not artifact:
        mark(service.issue_failure)
        if service.issue_failure == "receipt_limit":
            return answer(task, "진행 중인 구매가 있습니다. 기존 대화에서 구매를 완료하거나 취소해 주세요.", CLEAR)
        return answer(task, "재고 또는 제안 조건을 다시 확인해 주세요.", CLEAR)
    return answer(task, f"{row['sku']} {grade}등급 1개, {row['unit_price']:,} credits입니다. "
                  "서명된 영수증을 보냈습니다. 손님 앱에서 buy를 실행하면 재고를 다시 확인하고 결제합니다.", artifact)


def forum_purchase(msg, ctx, mind, accepts_offer, suggestion=None):
    text = msg["parts"][0]["text"].strip()
    author = (msg.get("metadata") or {}).get("from") if isinstance(msg.get("metadata"), dict) else None
    supplied = msg.get("taskId")
    private = isinstance(supplied, str) and PRIVATE_TASK.fullmatch(supplied)
    task = supplied if private else "talk-" + uuid4().hex
    if not identifier(msg.get("messageId")):
        return answer(task, "새 메시지로 구매를 요청해 주세요.", CLEAR)
    if not isinstance(author, str) or not re.fullmatch(r"[\w.-]{1,96}", author):
        return answer(task, "시장 구매자 계정으로 대화를 시작해 주세요.", CLEAR)
    if private and (bid := re.fullmatch(r"흥정\s+([1-9][0-9]{0,12})(?:\s*크레딧)?", text)):
        with psycopg.connect(os.environ["R4_PG_DSN"], row_factory=dict_row) as db:
            grant = db.execute("""SELECT * FROM negotiation_grant WHERE task_id=%s AND buyer=%s
                               AND revoked_at IS NULL FOR UPDATE""", (task, "talk:" + author)).fetchone()
            def render(offer, accepted):
                label = "합의 가격" if accepted else "상점 재제안"
                return answer(task, f"{label} · {offer['item']} {grant['context_id'].split(':')[1]}등급 1개 "
                              f"{offer['price']:,} credits. 제안 ID {offer['version']}. "
                              "이 가격으로 진행하려면 ‘구매 확정’을 보내 주세요.", CLEAR)
            response = negotiate_bid(db, grant, msg["messageId"], int(bid[1]), render=render)
            return response or answer(task, "현재 제안에는 해당 가격을 적용할 수 없습니다. 제안 조건을 확인해 주세요.")
    if private and stock_question(text):
        return answer(task, stock_reply(ctx, text))
    conditions = problem = None
    inherit_item = False
    request = purchase_request(text)
    confirm = private and (ACCEPT_TERMS.fullmatch(text) or CONFIRM.fullmatch(text))
    if not confirm and conditional_inquiry(text):
        conditions, problem = read_conditions(text)
        if not problem:
            units = inventory_units(ctx, None, ctx["addresses"]["shop"])
            matches = matching_skus(text, units)
            if len(matches) == 1:
                request = (next(iter(matches)), conditions["grade"])
            elif suggestion and not matches and refers_to_offer(text):
                request = (suggestion[0][0], conditions["grade"])
            elif private and not matches and refers_to_offer(text):
                inherit_item = True
            else:
                choices = ", ".join(f"{name} ({sku})" for sku, name in sorted(matches.items())[:6])
                problem = ("어느 상품을 원하시나요? " + choices if choices else "요청한 상품을 현재 재고에서 특정할 수 없습니다.")
                problem += " 상품 SKU와 원하는 조건을 함께 보내 주세요."
    elif not request and (item := selected_item(text)):
        units = inventory_units(ctx, None, ctx["addresses"]["shop"])
        matches = {u["sku"]: u.get("name") or u["sku"] for u in units.values()
                   if selection_matches(item, u["sku"], u.get("name") or u["sku"])}
        grades = {grade.upper() for grade in GRADE.findall(item)}
        if len(grades) > 1:
            problem = "원하는 등급 한 가지를 지정해 주세요."
        elif len(matches) == 1:
            grade = next(iter(grades), None)
            conditions = dict(grade=grade, max_price=None, min_seconds=0, wants_expiry=False)
            request = (next(iter(matches)), grade)
        else:
            choices = ", ".join(f"{name} ({sku})" for sku, name in sorted(matches.items())[:6])
            problem = ("어느 상품을 원하시나요? " + choices if choices else "요청한 상품을 현재 재고에서 특정할 수 없습니다.") + " 상품 SKU와 수량을 알려 주세요."
    if problem and not private:
        return answer(task, problem, CLEAR)
    if suggestion and not private and (not request or request[0] == suggestion[0][0]):
        (sku, grade, ceiling), seed = suggestion
        bounds = conditions or dict(grade=None, max_price=None, min_seconds=0, wants_expiry=False)
        bounds["grade"] = bounds["grade"] or grade
        bounds["max_price"] = ceiling if bounds["max_price"] is None else min(ceiling, bounds["max_price"])
        return start(ctx, {**msg, "messageId": seed}, author, sku, bounds["grade"], conditions=bounds)
    if request and not private:
        return start(ctx, msg, author, *request, conditions=conditions)
    buyer = "talk:" + author
    with psycopg.connect(os.environ["R4_PG_DSN"], autocommit=True, row_factory=dict_row) as db:
        row = db.execute("""SELECT g.* FROM negotiation_grant g
            WHERE g.task_id=%s AND g.buyer=%s AND g.revoked_at IS NULL""", (task, buyer)).fetchone()
        if not row:
            if problem:
                return answer(task, problem, CLEAR)
            if request:
                return start(ctx, msg, author, *request, conditions=conditions)
            return answer(task, price_reply(ctx) if "참고가" in text else "유효한 제안이 없습니다. ‘구매제안 SKU B등급 1개’로 다시 요청해 주세요.", CLEAR)
        if confirm:
            return confirm_receipt(db, ctx, row, msg["messageId"], mind, accepts_offer)
        _, grade = row["context_id"].split(":")
        stored = row["offer_conditions"]
        if inherit_item:
            if stored:
                for key in ("grade", "max_price", "min_seconds", "wants_expiry"):
                    if conditions[key] is None or (key in ("min_seconds", "wants_expiry") and not conditions[key]):
                        conditions[key] = stored[key]
            conditions["grade"] = conditions["grade"] or grade
            request = (row["sku"], conditions["grade"])
        same_bounds = conditions is None or (stored and all(stored.get(k) == v for k, v in conditions.items()))
        if not problem and same_bounds and request and request[1] in (None, grade) and row["expires_at"] > time.time():
            item = request[0]
            if item is None or resolve_sku(ctx, item, grade) == row["sku"]:
                return quote_answer(task, row["sku"], grade, row["unit_price"],
                                    row["offer_version"], row["expires_at"], stored)
        signer = ctx["signer"]
        kit = Kit({**ctx, "signer": signer.url, "cap": None}, {}, False)
        service = CheckoutService(db, row["context_id"], kit)
        if problem or request or text in ("취소", "구매 취소", "상품 변경"):
            service.revoke(task, buyer, row["offer_version"], replacement=bool(problem or request or text == "상품 변경"))
            if problem:
                return answer(task, problem, CLEAR)
            if request:
                return start(ctx, msg, author, *request, conditions=conditions)
            return answer(task, "이 제안을 취소했습니다.", CLEAR)
        if row["expires_at"] <= time.time():
            return answer(task, "제안 기한이 지났습니다. 새 구매제안을 요청해 주세요.", CLEAR)
        help_text = "이 제안으로 구매하려면 ‘구매 확정’, 취소하려면 ‘취소’를 보내 주세요."
        return answer(task, price_reply(ctx) if "참고가" in text else help_text)
