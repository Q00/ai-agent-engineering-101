# MeshKit 모의 결제 레이어 — 13주차 강의의 mock_payment.py를 그대로 따르고,
# 재생 가능성을 위해 (1) 시각을 주입할 수 있게 하고 (2) 환불 함수를 추가했다.
# 강의 원본과 달라진 곳은 "# [추가]" 표시로 구분한다.
import hashlib, hmac, json, time

PLATFORM_SECRET = b"meshkit-demo-key"   # 강의 데모 키. 이 과제 전용 모의 재료다(실서비스 키 아님).
FEE_RATE = 0.03                         # 플랫폼 수수료 3% (강의 값)


def canonical(payload: dict) -> bytes:
    # 해시·HMAC 대상 바이트: 키 정렬, 공백 없음, UTF-8 (7주차 canon 규약)
    return json.dumps(payload, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False).encode("utf-8")


def digest(payload: dict) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def auth_tag(payload: dict) -> str:
    # 플랫폼이 만든 이벤트의 인증·무결성 태그. 부인 방지 전자서명이 아니다.
    return hmac.new(PLATFORM_SECRET, canonical(payload), hashlib.sha256).hexdigest()


class Ledger:
    # append-only 원장 — 잔고는 저장하지 않고 항목의 합으로 계산한다
    def __init__(self, clock=time.time):          # [추가] clock 주입(재생 시 고정 시각)
        self.entries = []
        self.clock = clock

    def post(self, txn_id, moves):
        if sum(moves.values()) != 0:
            raise ValueError("장부 불균형: 항목 합이 0이 아니다")
        for account, delta in moves.items():
            self.entries.append({"txn": txn_id, "acct": account,
                                 "delta": delta, "ts": self.clock()})

    def balance(self, account) -> int:
        return sum(e["delta"] for e in self.entries if e["acct"] == account)


def route_payment(signed_contract, mandate):
    # 결제 라우팅 게이트: 자율 집행 / 인간 확인 / 거절 셋 중 하나 (강의 원본 그대로)
    body = signed_contract["body"]
    amount = body["offer"]["total"]
    seller = body["parties"]["seller"]
    if seller in mandate["blocked"]:
        return "reject"
    if amount <= mandate["auto_limit"] and seller in mandate["trusted"]:
        return "auto"
    return "confirm"


def settle_and_receipt(ledger, signed_contract):
    # 계약은 그대로 두고 contract_id/hash를 참조하는 이벤트를 추가한다 (강의 원본 + 시각 주입)
    body = signed_contract["body"]
    if body["schema"] != "meshkit.transaction-contract/v1":
        raise ValueError("unsupported contract schema")
    if digest(body) != signed_contract["hash"]:
        raise ValueError("contract hash mismatch")
    amount = body["offer"]["total"]
    fee = round(amount * FEE_RATE)
    txn_id = body["contract_id"]
    ledger.post(txn_id, {"user": -amount, "seller": amount - fee, "platform": fee})
    receipt = {
        "schema": "meshkit.transaction-event/v1",
        "event": "settled",
        "contract_id": txn_id,
        "contract_hash": signed_contract["hash"],
        "amount": amount,
        "fee": fee,
        "settled_at": ledger.clock(),             # [추가] time.time() 대신 주입한 시각
    }
    receipt["platform_auth_tag"] = auth_tag(receipt)
    return receipt


class RefundRejected(ValueError):                 # [보완 11/30] 거절된 환불(원장 변화 없음)
    pass


def refund(ledger, settled_event):                # [추가] 과제 제출물 2
    # 원 정산 이벤트의 txn_id·amount·fee를 그대로 읽어 반대 항목을 append한다. 아무것도 지우지 않는다.
    if settled_event["event"] != "settled":
        raise ValueError("settled 이벤트만 환불할 수 있다")
    tag = settled_event["platform_auth_tag"]
    unsigned = {k: v for k, v in settled_event.items() if k != "platform_auth_tag"}
    if not hmac.compare_digest(tag, auth_tag(unsigned)):
        raise ValueError("정산 이벤트 HMAC 불일치")
    txn_id, amount, fee = settled_event["contract_id"], settled_event["amount"], settled_event["fee"]
    # [보완 11/30] 실제 장부에서 이 txn이 정산됐고 아직 환불되지 않았는지 확인한다. 아니면 아무것도 쓰지 않고 거절.
    settled_moves = {"user": -amount, "seller": amount - fee, "platform": fee}
    refund_moves = {"user": +amount, "seller": -(amount - fee), "platform": -fee}
    rows = [{e["acct"]: e["delta"]} for e in ledger.entries if e["txn"] == txn_id]
    groups = [dict(kv for r in rows[i:i + 3] for kv in r.items()) for i in range(0, len(rows), 3)]
    if refund_moves in groups:
        raise RefundRejected("이미 환불된 거래다: " + txn_id)
    if groups != [settled_moves]:
        raise RefundRejected("장부에 이 금액의 정산 3행이 없다: " + txn_id)
    ledger.post(txn_id, refund_moves)
    event = {
        "schema": "meshkit.transaction-event/v1",
        "event": "refunded",
        "contract_id": txn_id,
        "contract_hash": settled_event["contract_hash"],
        "amount": amount,
        "fee": fee,
        "refunds_event_tag": tag,                 # 어떤 정산을 되돌렸는지 연결
        "status": "refunded",
        "refunded_at": ledger.clock(),
    }
    event["platform_auth_tag"] = auth_tag(event)
    return event
