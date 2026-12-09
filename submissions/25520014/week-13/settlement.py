"""라우팅 앞단, 거래 상태 기계, 환불.

결제·정산 자체는 강의 mock_payment.py(route_payment, settle_and_receipt, Ledger)를
그대로 부른다. 이 파일이 더하는 것은 세 가지다.
  1. route(): mandate 만료 검사 뒤 route_payment 호출
  2. 상태 기계: created -> paid -> settled -> refunded, created -> cancelled
  3. refund(): 원 정산의 반대 항목을 같은 txn_id로 append하고 refunded 이벤트를 만든다
"""
import time
from datetime import datetime

from mock_payment import FEE_RATE, auth_tag, digest, route_payment

TRANSITIONS = {
    "created": {"paid", "cancelled"},
    "paid": {"settled", "refunded"},
    "settled": {"refunded"},
    "refunded": set(),
    "cancelled": set(),
}


class IllegalTransition(Exception):
    pass


def transition(current: str | None, new: str) -> str:
    if current is None:
        if new != "created":
            raise IllegalTransition(f"(none) -> {new}")
        return new
    if new not in TRANSITIONS[current]:
        raise IllegalTransition(f"{current} -> {new}")
    return new


def route(signed_contract: dict, mandate: dict, now: datetime) -> dict:
    """mandate 만료면 reject, 아니면 강의 route_payment의 판정을 그대로 쓴다."""
    expires = datetime.fromisoformat(mandate["expires_at"])
    if now >= expires:
        return {"decision": "reject", "reason": f"mandate expired at {mandate['expires_at']}"}
    decision = route_payment(signed_contract, mandate)
    body = signed_contract["body"]
    amount, seller = body["offer"]["total"], body["parties"]["seller"]
    reason = {
        "reject": f"seller {seller} is in mandate.blocked",
        "auto": f"{amount} <= auto_limit {mandate['auto_limit']} and seller {seller} is trusted",
        "confirm": (f"{amount} > auto_limit {mandate['auto_limit']}"
                    if amount > mandate["auto_limit"] else f"seller {seller} not in trusted"),
    }[decision]
    return {"decision": decision, "reason": reason}


def settle_moves(amount: int) -> dict:
    fee = round(amount * FEE_RATE)
    return {"user": -amount, "seller": amount - fee, "platform": fee}


def refund_moves(amount: int) -> dict:
    fee = round(amount * FEE_RATE)
    return {"user": amount, "seller": -(amount - fee), "platform": -fee}


def refund(ledger, signed_contract: dict, settled_event: dict, reason: str) -> dict:
    """원 정산을 지우지 않고 반대 항목을 같은 txn_id로 덧붙인다."""
    body = signed_contract["body"]
    if digest(body) != signed_contract["hash"]:
        raise ValueError("contract hash mismatch")
    if settled_event["contract_hash"] != signed_contract["hash"]:
        raise ValueError("settled event does not point at this contract")
    amount = settled_event["amount"]
    fee = settled_event["fee"]
    moves = {"user": amount, "seller": -(amount - fee), "platform": -fee}
    ledger.post(body["contract_id"], moves)
    event = {
        "schema": "meshkit.transaction-event/v1",
        "event": "refunded",
        "contract_id": body["contract_id"],
        "contract_hash": signed_contract["hash"],
        "amount": amount,
        "fee": fee,
        "refund_of": digest(settled_event),
        "reason": reason,
        "refunded_at": time.time(),
    }
    event["platform_auth_tag"] = auth_tag(event)
    return event
