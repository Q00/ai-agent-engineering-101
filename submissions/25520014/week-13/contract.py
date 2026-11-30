"""meshkit.transaction-contract/v1 계약 wrapper.

레포에 meshkit 패키지가 없어서, week-13.html의 mock_payment.py가 읽는 필드
(body.schema, body.contract_id, body.offer.total, body.parties.seller)와
wrapper 모양(body, hash, auth_tags)을 그대로 따른다. 필드 정의는 contract_schema.json.

hash      = sha256(canonical(body))            -- mock_payment.digest
auth_tags = 당사자별 HMAC-SHA256(canonical(body)) -- 실습용 인증 태그, 전자서명 아님

데모 키는 제3자가 태그를 재계산할 수 있게 일부러 공개한다 (강의의 PLATFORM_SECRET과 같은 취급).
실서비스라면 각 당사자의 개인키 서명으로 바꿔야 한다.
"""
import hashlib
import hmac

from mock_payment import canonical, digest

SCHEMA = "meshkit.transaction-contract/v1"

# 실습용 공개 데모 키. 비밀이 아니다.
PARTY_KEYS = {
    "buyer": b"w13-demo-buyer-key",
    "seller": b"w13-demo-seller-key",
}


def party_tag(role: str, body: dict) -> str:
    return hmac.new(PARTY_KEYS[role], canonical(body), hashlib.sha256).hexdigest()


def make_body(contract_id: str, agreement: dict, buyer: str, seller: str,
              created_at: str) -> dict:
    """협상 합의문에서 계약 body를 만든다. 합의 조건을 옮겨 적기만 한다."""
    return {
        "schema": SCHEMA,
        "contract_id": contract_id,
        "created_at": created_at,
        "parties": {"buyer": buyer, "seller": seller},
        "offer": {
            "item": agreement["item"],
            "qty": agreement["qty"],
            "unit_price": agreement["unit_price"],
            "total": agreement["total"],
            "currency": "credits",
        },
        "terms": agreement["terms"],
        "agreement_hash": digest(agreement),
    }


def seal(body: dict) -> dict:
    """body를 봉인한다. 이후 W13 코드는 이 wrapper를 고치지 않는다."""
    return {
        "body": body,
        "hash": digest(body),
        "auth_tags": {role: party_tag(role, body) for role in ("buyer", "seller")},
    }


def check(signed: dict) -> list[str]:
    """wrapper를 검사해 문제 목록을 돌려준다. 빈 목록이면 통과."""
    problems = []
    body = signed["body"]
    if body.get("schema") != SCHEMA:
        problems.append(f"schema {body.get('schema')!r} != {SCHEMA}")
    for key in ("contract_id", "parties", "offer", "terms", "agreement_hash"):
        if key not in body:
            problems.append(f"body.{key} missing")
    offer = body.get("offer", {})
    if offer.get("qty", 0) * offer.get("unit_price", 0) != offer.get("total"):
        problems.append("offer.total != qty * unit_price")
    if digest(body) != signed["hash"]:
        problems.append("contract hash mismatch")
    for role in ("buyer", "seller"):
        if signed.get("auth_tags", {}).get(role) != party_tag(role, body):
            problems.append(f"auth_tags.{role} mismatch")
    return problems
