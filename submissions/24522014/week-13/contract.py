"""meshkit.transaction-contract/v1 계약 wrapper: {"body", "hash", "auth_tags"}.

표준 라이브러리만 쓴다. 필드 설명은 PLAN.md의 2단계 표에 있다.
"""
import copy
import hashlib
import hmac
import json
import os

SCHEMA = "meshkit.transaction-contract/v1"
CURRENCY = "KRW"
# 정수 상한. 다른 언어의 JSON에서도 값이 바뀌지 않는 범위이고, 이보다 큰 정수는
# 문자열 변환이나 부동소수 변환에서 ContractError가 아닌 예외를 낸다.
MAX_INT = 2**53 - 1
ROLES = ("buyer", "seller")

# 강의(week-13.html 672줄)에 공개된 데모 값. 비밀이 아니며 실습에만 쓴다.
DEMO_KEY = b"meshkit-demo-key"
KEY_ENV = "MESHKIT_DEMO_SECRET"

BODY_KEYS = {"schema", "contract_id", "created_at", "negotiation_hash",
             "parties", "offer"}
PARTY_KEYS = {"buyer", "seller"}
OFFER_KEYS = {"item", "quantity", "unit_price", "currency", "total"}


class ContractError(Exception):
    """계약을 거부한 이유를 문장으로 담는다."""


# canonical, digest는 week-13.html 675~681줄과 같은 규칙이다.
def canonical(payload: dict) -> bytes:
    body = json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")
    return body


def digest(payload: dict) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def load_key() -> bytes:
    """환경 변수가 있고 비어 있지 않으면 그 값, 아니면 공개 데모 키."""
    value = os.environ.get(KEY_ENV, "")
    return value.encode("utf-8") if value else DEMO_KEY


# 같은 공유키로 만드는 HMAC이다. 키를 아는 쪽이 이 역할로 해시를 인증했고 그 뒤
# 바뀌지 않았다는 것만 보인다. 전자서명이 아니며, 키를 아는 누구나 어느 역할의
# 태그든 만들 수 있으므로 부인 방지가 되지 않는다 (week-13.html 420, 430줄).
def party_tag(contract_hash: str, role: str, key: bytes) -> str:
    message = canonical({"contract_hash": contract_hash, "party": role})
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def _refuse(reason):
    raise ContractError(reason)


def _keys(value, expected, where):
    if type(value) is not dict:
        _refuse(f"{where}: not an object")
    for name in expected:
        if name not in value:
            _refuse(f"{where}: missing key {name!r}")
    for name in value:
        if type(name) is not str:  # 큰 정수 키는 repr에서 다른 예외를 낸다
            _refuse(f"{where}: key is not a string")
        if name not in expected:
            _refuse(f"{where}: unknown key {name!r}")


def _text(value, where):
    if type(value) is not str or not value.strip():
        _refuse(f"{where}: not a non-empty string")
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        _refuse(f"{where}: not encodable as utf-8")


def _positive_int(value, where):
    if type(value) is not int:  # bool은 int의 하위 타입이라 type으로 비교한다
        _refuse(f"{where}: not an integer")
    if value <= 0:
        _refuse(f"{where}: not positive")
    if value > MAX_INT:
        _refuse(f"{where}: too large")


def _hex64(value, where):
    if type(value) is not str or len(value) != 64 \
            or any(c not in "0123456789abcdef" for c in value):
        _refuse(f"{where}: not 64 lowercase hex characters")


def check_body(body):
    """body의 스키마, 필드, 타입, 총액을 확인한다. 어기면 ContractError."""
    if type(body) is not dict:
        _refuse("body: not an object")
    if body.get("schema") != SCHEMA:
        _refuse("body.schema: unsupported contract schema")
    _keys(body, BODY_KEYS, "body")
    _text(body["contract_id"], "body.contract_id")
    created = body["created_at"]
    if type(created) not in (int, float) or not 0 < created <= MAX_INT:
        _refuse("body.created_at: not a positive number in range")
    _hex64(body["negotiation_hash"], "body.negotiation_hash")

    parties = body["parties"]
    _keys(parties, PARTY_KEYS, "body.parties")
    for role in ROLES:
        _text(parties[role], f"body.parties.{role}")
    if parties["buyer"] == parties["seller"]:
        _refuse("body.parties: buyer and seller are the same")

    offer = body["offer"]
    _keys(offer, OFFER_KEYS, "body.offer")
    _text(offer["item"], "body.offer.item")
    for name in ("quantity", "unit_price", "total"):
        _positive_int(offer[name], f"body.offer.{name}")
    if offer["currency"] != CURRENCY:
        _refuse("body.offer.currency: unsupported currency")
    if offer["total"] != offer["quantity"] * offer["unit_price"]:
        _refuse("body.offer.total: not quantity * unit_price")


def seal(body: dict, key: bytes) -> dict:
    """body를 확인하고 wrapper를 만든다. body는 바꾸지 않고 복사본을 담는다."""
    check_body(body)
    contract_hash = digest(body)
    return {
        "body": copy.deepcopy(body),
        "hash": contract_hash,
        "auth_tags": {role: party_tag(contract_hash, role, key)
                      for role in ROLES},
    }


def verify(wrapper: dict, key: bytes) -> dict:
    """맞으면 body의 복사본을 돌려주고, 아니면 이유를 담은 ContractError."""
    _keys(wrapper, {"body", "hash", "auth_tags"}, "wrapper")
    body = wrapper["body"]
    check_body(body)
    _hex64(wrapper["hash"], "hash")
    if not hmac.compare_digest(digest(body), wrapper["hash"]):
        _refuse("hash: contract hash mismatch")
    tags = wrapper["auth_tags"]
    _keys(tags, set(ROLES), "auth_tags")
    for role in ROLES:
        _hex64(tags[role], f"auth_tags.{role}")
        if not hmac.compare_digest(party_tag(wrapper["hash"], role, key),
                                   tags[role]):
            _refuse(f"auth_tags.{role}: tag mismatch")
    return copy.deepcopy(body)
