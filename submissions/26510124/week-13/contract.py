# 협상과 정본 계약 — 결제 레이어(mock_payment.py)에 넘길 wrapper를 만든다.
#
# 협상은 모델 없이 규칙으로만 돈다. 같은 입력이면 같은 합의가 나오므로
# 조교가 API 키 없이 그대로 재생할 수 있다.
import hashlib
import hmac

from mock_payment import PLATFORM_SECRET, canonical, digest

SCHEMA = "meshkit.transaction-contract/v1"

# 데모용 공유키. 실서비스 키가 아니며, 검증 스크립트가 태그를 다시 계산할 수 있도록 공개한다.
# HMAC은 인증·무결성까지만 준다. 양쪽이 같은 키를 알기 때문에 부인 방지는 아니다.
DEMO_KEYS = {
    "user": b"week13-demo-user-key",
    "seller": b"week13-demo-seller-key",
    "platform": PLATFORM_SECRET,
}

# 가게가 파는 물건: 정가와, 가게가 내려갈 수 있는 바닥 가격
CATALOG = {
    "egg-20": {"name": "계란 20구", "list_price": 7900, "floor_price": 7000},
    "tofu-1": {"name": "두부 1모", "list_price": 2400, "floor_price": 2000},
}

STEP = 300  # 한 라운드에 양쪽이 움직이는 폭


def negotiate(item_id, qty, buyer_open, buyer_max):
    """가게는 정가에서 STEP씩 내리고, 손님은 buyer_open에서 STEP씩 올린다.

    가게의 제안가가 손님의 현재 제시가 이하가 되면 그 제안가로 합의한다.
    가게가 바닥에 닿고 손님이 한도에 닿아도 만나지 못하면 결렬이다.
    """
    item = CATALOG[item_id]
    ask, bid = item["list_price"], buyer_open
    turns = []
    while True:
        turns.append({"who": "seller", "says": "offer", "unit_price": ask})
        if ask <= bid:
            turns.append({"who": "user", "says": "accept", "unit_price": ask})
            return {
                "agreed": True,
                "item_id": item_id,
                "item_name": item["name"],
                "qty": qty,
                "unit_price": ask,
                "total": ask * qty,
                "turns": turns,
            }
        turns.append({"who": "user", "says": "counter", "unit_price": bid})
        next_ask = max(item["floor_price"], ask - STEP)
        next_bid = min(buyer_max, bid + STEP)
        if next_ask == ask and next_bid == bid:
            return {"agreed": False, "item_id": item_id, "qty": qty, "turns": turns}
        ask, bid = next_ask, next_bid


def agreement_from_market(market):
    """실제 시장 거래(주문 줄과 정산 줄)를 합의문으로 옮긴다. 흥정 턴은 없다.

    손님이 주문을 열고 5초 뒤 가게의 결제서 가격으로 정산됐다. 대화 원문은 가게 로그에 남아 있지 않다.
    """
    order, settle = market["order"], market["settle"]
    if settle["data"]["order"] != order["data"]["order"] or settle["prev"] != order["hash"]:
        raise ValueError("주문 줄과 정산 줄이 같은 거래로 이어지지 않는다")
    d = settle["data"]
    return {
        "agreed": True,
        "item_id": d["sku"],
        "item_name": f'{d["name"]} ({d["grade"]}등급)',
        "qty": 1,
        "unit_price": d["amount"],
        "total": d["amount"],
        "turns": [
            {"who": "user", "says": "order", "order": d["order"], "market_seq": order["seq"]},
            {"who": "seller", "says": "checkout", "unit_price": d["amount"],
             "checkout_hash": d["checkout_hash"], "market_seq": settle["seq"]},
        ],
        "market_evidence": {"order": d["order"], "buyer": d["buyer"], "settle_hash": settle["hash"],
                            "tx_hash": d["tx_hash"]},
    }


def party_tag(party, body):
    return hmac.new(DEMO_KEYS[party], canonical(body), hashlib.sha256).hexdigest()


def seal(agreement, user, seller, created_at):
    """합의문을 정본 계약 wrapper {body, hash, auth_tags}로 봉인한다."""
    if not agreement["agreed"]:
        raise ValueError("합의가 없으면 계약을 만들 수 없다")
    body = {
        "schema": SCHEMA,
        "parties": {"user": user, "seller": seller},
        "offer": {
            "item_id": agreement["item_id"],
            "item_name": agreement["item_name"],
            "qty": agreement["qty"],
            "unit_price": agreement["unit_price"],
            "total": agreement["total"],
            "currency": "KRW-mock",
        },
        "negotiation_hash": digest(agreement),  # 어떤 협상에서 나온 계약인지 묶는다
        "created_at": created_at,
    }
    # contract_id는 내용에서 나온다. 같은 내용이면 같은 id.
    body["contract_id"] = "c-" + digest(body)[:16]
    return {
        "body": body,
        "hash": digest(body),
        "auth_tags": {p: party_tag(p, body) for p in ("user", "seller", "platform")},
    }
