"""모의 결제 레이어: 라우팅 게이트, 결제, 정산, append-only 장부.

강의 mock_payment.py(week-13.html 668~737줄)를 바탕으로 한다. 표준 라이브러리와
contract.py만 쓴다. 강의와 다른 점은 PLAN.md 8절에 적는다.
"""
import copy
import hashlib
import hmac
import json

import contract

EVENT_SCHEMA = "meshkit.transaction-event/v1"
FEE_RATE = 0.03
ACCOUNTS = ("user", "seller", "platform")
MANDATE_KEYS = {"auto_limit", "trusted", "blocked", "valid_until", "revoked"}
TAG = "platform_auth_tag"
BASE_KEYS = {"schema", "event", "contract_id", "contract_hash", "amount", TAG}
EVENT_KEYS = {
    "created": BASE_KEYS | {"created_at"},
    "paid": BASE_KEYS | {"route", "paid_at"},
    "cancelled": BASE_KEYS | {"reason", "cancelled_at"},
    "settled": BASE_KEYS | {"fee", "settled_at"},
    "refunded": BASE_KEYS | {"reason", "reversal_hash", "refunded_at"},
}
MAX_REASON = 200


class PaymentError(Exception):
    """결제 레이어가 거부한 이유를 문장으로 담는다."""


def _refuse(reason):
    raise PaymentError(reason)


def _check(function, *args):
    """contract.py의 검사를 쓰되 예외 종류는 PaymentError 하나로 맞춘다."""
    try:
        return function(*args)
    except contract.ContractError as error:
        raise PaymentError(str(error)) from None


def _int(value, where):
    if type(value) is not int:  # bool 제외
        _refuse(f"{where}: not an integer")


def _time(value, where):
    if type(value) not in (int, float) or not 0 < value <= contract.MAX_INT:
        _refuse(f"{where}: not a positive number in range")


def _account(value):
    # 이유 문장에 값을 넣지 않는다: 아주 큰 정수는 문자열로 바꿀 때 다른 예외를 낸다
    if value not in ACCOUNTS:
        _refuse("ledger: unknown account")


def _key(key):
    if type(key) is not bytes or not key:
        _refuse("key: not non-empty bytes")


def fee_of(amount: int) -> int:
    # week-13.html 722줄과 같은 식 (float 곱, 짝수 쪽 반올림)
    return round(amount * FEE_RATE)


def settlement_moves(amount: int) -> dict:
    # 유저, 판매자, 플랫폼의 세 항목. 합은 0이다 (week-13.html 411, 724~726줄)
    fee = fee_of(amount)
    return {"user": -amount, "seller": amount - fee, "platform": fee}


def reversal_moves(amount: int) -> dict:
    # 원 결제의 반대 항목 (week-13.html 760줄)
    return {name: -delta for name, delta in settlement_moves(amount).items()}


def reversal_hash(entries: list) -> str:
    """refunded 이벤트가 가리키는 반대 항목들의 해시. 항목이 없으면 빈 목록의 해시."""
    return contract.digest({"entries": entries})


# ---------- mandate ----------

def check_mandate(mandate):
    _check(contract._keys, mandate, MANDATE_KEYS, "mandate")
    _check(contract._positive_int, mandate["auto_limit"], "mandate.auto_limit")
    for name in ("trusted", "blocked"):
        sellers = mandate[name]
        if type(sellers) is not list:
            _refuse(f"mandate.{name}: not a list")
        for seller in sellers:
            _check(contract._text, seller, f"mandate.{name}")
        if len(set(sellers)) != len(sellers):
            _refuse(f"mandate.{name}: duplicate seller")
    if set(mandate["trusted"]) & set(mandate["blocked"]):
        _refuse("mandate: a seller is both trusted and blocked")
    _check(contract._positive_int, mandate["valid_until"],
           "mandate.valid_until")
    if type(mandate["revoked"]) is not bool:
        _refuse("mandate.revoked: not a boolean")
    return mandate


def _no_duplicate_keys(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            _refuse(f"mandate: duplicate key {name!r}")
        result[name] = value
    return result


def load_mandate(path):
    try:
        with open(path, encoding="utf-8") as handle:
            mandate = json.load(handle, object_pairs_hook=_no_duplicate_keys)
    except (OSError, ValueError, RecursionError) as error:
        _refuse(f"mandate: cannot read ({type(error).__name__})")
    return check_mandate(mandate)


# ---------- 장부 ----------

class Ledger:
    """append-only 장부. 잔고는 저장하지 않고 항목의 합으로 계산한다.

    항목은 바꿀 수 없는 튜플로 두고 밖에는 복사본만 준다. 파이썬에서는 밑줄
    이름에 직접 접근하는 코드까지 막을 수는 없다.
    """

    def __init__(self):
        self._entries = []  # (txn, acct, delta, ts)

    @property
    def entries(self):
        return [{"txn": txn, "acct": acct, "delta": delta, "ts": ts}
                for txn, acct, delta, ts in self._entries]

    def post(self, txn_id, moves, ts):
        _check(contract._text, txn_id, "ledger.txn")
        _time(ts, "ledger.ts")
        if type(moves) is not dict or not moves:
            _refuse("ledger: moves is empty or not an object")
        for account, delta in moves.items():
            _account(account)
            _int(delta, f"ledger.{account}")
        if sum(moves.values()) != 0:
            _refuse("ledger: unbalanced, the sum is not 0")
        self._entries.extend([(txn_id, account, delta, ts)
                              for account, delta in moves.items()])

    def has(self, txn_id):
        return any(entry[0] == txn_id for entry in self._entries)

    def balance(self, account):
        _account(account)
        return sum(entry[2] for entry in self._entries if entry[1] == account)

    @classmethod
    def from_entries(cls, entries):
        """기록된 항목으로 장부를 다시 만든다. 거래마다 합이 0이어야 한다."""
        if type(entries) is not list:
            _refuse("ledger: entries is not a list")
        ledger, sums = cls(), {}
        for entry in entries:
            _check(contract._keys, entry, {"txn", "acct", "delta", "ts"},
                   "ledger.entry")
            _check(contract._text, entry["txn"], "ledger.txn")
            _account(entry["acct"])
            _int(entry["delta"], "ledger.delta")
            _time(entry["ts"], "ledger.ts")
            sums[entry["txn"]] = sums.get(entry["txn"], 0) + entry["delta"]
            ledger._entries.append((entry["txn"], entry["acct"],
                                    entry["delta"], entry["ts"]))
        if any(sums.values()):
            _refuse("ledger: unbalanced, the sum is not 0")
        return ledger


# ---------- 이벤트 ----------

# 플랫폼이 만든 이벤트의 인증·무결성 태그. 부인 방지 전자서명이 아니다.
def event_tag(event: dict, key: bytes) -> str:
    unsigned = {name: value for name, value in event.items() if name != TAG}
    return hmac.new(key, contract.canonical(unsigned),
                    hashlib.sha256).hexdigest()


def _check_form(event):
    """태그 값이 맞는지를 뺀 나머지(키 집합, 타입, 값의 규칙)를 확인한다."""
    if type(event) is not dict:
        _refuse("event: not an object")
    kind = event.get("event")
    if type(kind) is not str or kind not in EVENT_KEYS:
        _refuse("event.event: unknown event kind")
    _check(contract._keys, event, EVENT_KEYS[kind], "event")
    if event["schema"] != EVENT_SCHEMA:
        _refuse("event.schema: unsupported event schema")
    _check(contract._text, event["contract_id"], "event.contract_id")
    _check(contract._hex64, event["contract_hash"], "event.contract_hash")
    _check(contract._positive_int, event["amount"], "event.amount")
    _time(event[f"{kind}_at"], f"event.{kind}_at")
    if kind == "paid":
        if event["route"] not in ("auto", "confirm"):
            _refuse("event.route: not auto or confirm")
    if kind == "settled":
        _int(event["fee"], "event.fee")
        if event["fee"] != fee_of(event["amount"]):
            _refuse("event.fee: not the fee of the amount")
    if kind == "refunded":
        _check(contract._hex64, event["reversal_hash"], "event.reversal_hash")
    if kind in ("cancelled", "refunded"):
        _check(contract._text, event["reason"], "event.reason")
        if len(event["reason"]) > MAX_REASON:
            _refuse("event.reason: too long")
    _check(contract._hex64, event[TAG], f"event.{TAG}")


def verify_event(event, key):
    """형식과 태그를 확인하고 복사본을 돌려준다."""
    _key(key)
    _check_form(event)
    if not hmac.compare_digest(event_tag(event, key), event[TAG]):
        _refuse("event: platform tag mismatch")
    return dict(event)


def _verified(signed_contract, key):
    _key(key)
    body = _check(contract.verify, signed_contract, key)
    return body, contract.digest(body)


def make_event(kind, signed_contract, now, key, **extra):
    """계약의 ID·해시·금액을 담은 이벤트에 태그를 붙이고 형식을 확인한다.

    어떤 순서로 만들 수 있는지는 state.py가 정한다.
    """
    body, contract_hash = _verified(signed_contract, key)
    if type(kind) is not str or kind not in EVENT_KEYS:
        _refuse("event.event: unknown event kind")
    if set(extra) & BASE_KEYS:
        _refuse("event: extra fields cannot replace contract fields")
    event = {
        "schema": EVENT_SCHEMA,
        "event": kind,
        "contract_id": body["contract_id"],
        "contract_hash": contract_hash,
        "amount": body["offer"]["total"],
        **extra,
        f"{kind}_at": now,
        TAG: "0" * 64,
    }
    _time(now, "now")
    _check_form(event)  # 태그를 계산하기 전에 확인한다
    event[TAG] = event_tag(event, key)
    return event


# ---------- 라우팅, 결제, 정산 ----------

def _route(signed_contract, mandate, now, key):
    body, _ = _verified(signed_contract, key)
    check_mandate(mandate)
    _time(now, "now")
    amount = body["offer"]["total"]
    seller = body["parties"]["seller"]
    if mandate["revoked"]:
        return "reject", "mandate revoked"
    if now >= mandate["valid_until"]:  # 딱 valid_until이면 이미 만료
        return "reject", "mandate expired"
    if seller in mandate["blocked"]:
        return "reject", "seller is blocked"
    if seller not in mandate["trusted"]:
        return "confirm", "seller is not trusted"
    if amount > mandate["auto_limit"]:
        return "confirm", "total is over auto_limit"
    return "auto", "trusted and within auto_limit"


def route_payment(signed_contract, mandate, now, key):
    """자율 집행 "auto", 사람 확인 "confirm", 거절 "reject" 중 하나."""
    return _route(signed_contract, mandate, now, key)[0]


def routing_reason(signed_contract, mandate, now, key):
    """route_payment가 그렇게 판정한 이유."""
    return _route(signed_contract, mandate, now, key)[1]


def pay(signed_contract, mandate, now, key, approve):
    """판정을 통과한 계약의 paid 이벤트를 만든다. 장부는 움직이지 않는다."""
    body, _ = _verified(signed_contract, key)
    signed_contract = copy.deepcopy(signed_contract)  # approve가 못 바꾸게
    decision, reason = _route(signed_contract, mandate, now, key)
    if decision == "reject":
        _refuse(f"payment rejected: {reason}")
    if decision == "confirm":
        summary = {
            "contract_id": body["contract_id"],
            "seller": body["parties"]["seller"],
            "item": body["offer"]["item"],
            "quantity": body["offer"]["quantity"],
            "total": body["offer"]["total"],
            "currency": body["offer"]["currency"],
            "reason": reason,
        }
        if approve(summary) is not True:
            _refuse("payment not approved by a person")
    return make_event("paid", signed_contract, now, key, route=decision)


def settle_and_receipt(ledger, signed_contract, paid_event, now, key):
    """paid 이벤트가 있는 계약을 한 번만 정산하고 settled 이벤트를 돌려준다."""
    body, contract_hash = _verified(signed_contract, key)
    paid = verify_event(paid_event, key)
    _time(now, "now")
    amount = body["offer"]["total"]
    txn_id = body["contract_id"]
    if paid["event"] != "paid":
        _refuse("settle: not a paid event")
    if paid["contract_id"] != txn_id:
        _refuse("settle: the paid event names another contract id")
    if paid["contract_hash"] != contract_hash:
        _refuse("settle: the paid event names another contract hash")
    if paid["amount"] != amount:
        _refuse("settle: the paid event names another amount")
    if now < paid["paid_at"]:
        _refuse("settle: earlier than the paid event")
    if ledger.has(txn_id):
        _refuse("settle: this contract is already settled")
    fee = fee_of(amount)
    event = make_event("settled", signed_contract, now, key, fee=fee)
    # 돈은 여기서 한 번에 움직인다
    ledger.post(txn_id, settlement_moves(amount), now)
    return event


def refund_and_receipt(ledger, signed_contract, last_event, reason, now, key):
    """전액 환불. 정산된 거래면 반대 항목을 같은 txn으로 한 번에 더한다.

    아무것도 지우거나 고치지 않는다. 정산 전(paid)이면 움직인 돈이 없어 항목도 없다.
    """
    body, contract_hash = _verified(signed_contract, key)
    last = verify_event(last_event, key)
    _time(now, "now")
    amount = body["offer"]["total"]
    txn_id = body["contract_id"]
    if last["event"] not in ("paid", "settled"):
        _refuse("refund: not a paid or settled event")
    if (last["contract_id"], last["contract_hash"], last["amount"]) \
            != (txn_id, contract_hash, amount):
        _refuse("refund: the event names another contract")
    if now < last[f"{last['event']}_at"]:
        _refuse("refund: earlier than the last event")
    posted = [(e["acct"], e["delta"]) for e in ledger.entries
              if e["txn"] == txn_id]
    if last["event"] == "paid" and posted:
        _refuse("refund: the ledger has entries but there is no settled "
                "event, a person must look")
    if last["event"] == "settled":
        moved = list(settlement_moves(amount).items())
        if posted == moved + list(reversal_moves(amount).items()):
            _refuse("refund: the ledger already has the reversal")
        if posted != moved:
            _refuse("refund: the ledger entries are not the settlement's, "
                    "a person must look")
    reversal = [{"txn": txn_id, "acct": name, "delta": delta, "ts": now}
                for name, delta in reversal_moves(amount).items()] \
        if last["event"] == "settled" else []
    event = make_event("refunded", signed_contract, now, key, reason=reason,
                       reversal_hash=reversal_hash(reversal))
    if reversal:
        ledger.post(txn_id, reversal_moves(amount), now)
    return event
