# 거래 기록(append-only JSONL)과 거래 상태 기계.
# trade.py, refund.py, verify.py가 함께 쓴다. mock_payment.py는 건드리지 않는다.
import hashlib, hmac, json, os

from mock_payment import canonical

GENESIS = "0" * 64

# 계약 당사자의 HMAC 키. 실습용 공개 값이라 조교가 그대로 재계산할 수 있다.
# HMAC은 인증·무결성 태그일 뿐 부인 방지 서명이 아니다(REPORT.md 참고).
PARTY_KEYS = {"buyer": b"w13-demo-buyer-key", "seller": b"w13-demo-seller-key"}

# 허용되는 상태 전이. 이 밖의 전이는 예외를 던진다.
TRANSITIONS = {
    None: {"created"},
    "created": {"paid", "cancelled"},
    "paid": {"settled", "refunded"},
    "settled": {"refunded"},
    "cancelled": set(),
    "refunded": set(),
}


def party_tag(role: str, body: dict) -> str:
    return hmac.new(PARTY_KEYS[role], canonical(body), hashlib.sha256).hexdigest()


def line_hash(line: dict) -> str:
    return hashlib.sha256(canonical({k: v for k, v in line.items() if k != "hash"})).hexdigest()


class Record:
    """append-only 거래 기록. 각 줄은 앞 줄의 hash를 prev로 물어 사슬을 이룬다."""

    def __init__(self, path):
        self.path = path
        self.lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.lines = [json.loads(l) for l in f if l.strip()]

    def append(self, kind, txn, data):
        line = {
            "seq": len(self.lines) + 1,
            "kind": kind,
            "txn": txn,
            "data": data,
            "prev": self.lines[-1]["hash"] if self.lines else GENESIS,
        }
        line["hash"] = line_hash(line)
        with open(self.path, "a", encoding="utf-8") as f:   # 'a' 모드만 쓴다. 덮어쓰지 않는다.
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        self.lines.append(line)
        return line

    def of(self, kind, txn=None):
        return [l for l in self.lines if l["kind"] == kind and (txn is None or l["txn"] == txn)]

    def state(self, txn):
        states = self.of("state", txn)
        return states[-1]["data"]["to"] if states else None

    def transition(self, txn, to, why):
        frm = self.state(txn)
        if to not in TRANSITIONS[frm]:
            raise ValueError(f"illegal transition {frm} -> {to} for {txn}")
        return self.append("state", txn, {"from": frm, "to": to, "why": why})

    def contract(self, txn):
        rows = self.of("contract", txn)
        return rows[0]["data"] if rows else None


def ledger_entries(record):
    """기록에 남은 ledger_post 줄에서 원장 항목을 순서대로 꺼낸다."""
    out = []
    for l in record.of("ledger_post"):
        out.extend(l["data"]["entries"])
    return out


def balances(entries, accounts=("user", "seller", "platform")):
    b = {a: 0 for a in accounts}
    for e in entries:
        b[e["acct"]] = b.get(e["acct"], 0) + e["delta"]
    return b
