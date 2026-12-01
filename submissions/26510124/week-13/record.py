# 거래 기록 — 한 거래가 한 개의 JSONL 파일이다. 줄은 덧붙이기만 한다.
#
# 각 줄은 바로 앞 줄의 해시(prev)를 품는다. 중간 줄을 고치거나 빼면 그 뒤의 prev가 어긋난다.
# (맨 끝 줄들을 통째로 잘라내는 것은 이 사슬만으로는 못 잡는다. verify.py가 상태와 장부의 짝을 따로 본다.)
import json

from mock_payment import digest

# 거래 상태 기계. 여기에 없는 전이는 전부 거부한다.
ALLOWED = {
    None: {"created"},
    "created": {"paid", "cancelled"},
    "paid": {"settled", "refunded"},
    "settled": {"refunded"},
    "refunded": set(),
    "cancelled": set(),
}


class IllegalTransition(Exception):
    pass


def check_transition(current, to):
    if to not in ALLOWED[current]:
        raise IllegalTransition(f"허용되지 않는 전이: {current} -> {to}")


class TradeLog:
    def __init__(self, path):
        self.path = path
        self.records = []
        try:
            with open(path, encoding="utf-8") as f:
                self.records = [json.loads(line) for line in f if line.strip()]
        except FileNotFoundError:
            pass

    def append(self, kind, data):
        rec = {
            "seq": len(self.records),
            "kind": kind,
            "prev": digest(self.records[-1]) if self.records else None,
            "data": data,
        }
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
        self.records.append(rec)
        return rec

    def of_kind(self, kind):
        return [r["data"] for r in self.records if r["kind"] == kind]

    @property
    def state(self):
        states = self.of_kind("state")
        return states[-1]["to"] if states else None

    def move(self, to, reason):
        check_transition(self.state, to)
        self.append("state", {"from": self.state, "to": to, "reason": reason})
