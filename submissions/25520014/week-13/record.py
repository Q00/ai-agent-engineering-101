"""append-only 거래 기록 (JSONL, 해시 체인).

한 줄 = {"seq", "ts", "kind", "data", "prev", "hash"}
hash = sha256(canonical({"seq", "ts", "kind", "data", "prev"})), prev = 직전 줄의 hash.
파일은 "a" 모드로만 연다. 이 기록이 장부의 단일 진실 원천이다:
잔고는 저장하지 않고 kind == "ledger_post" 줄의 항목을 합해서 계산한다.

해시 체인은 중간 줄 변조를 잡지만, 파일 전체를 새로 쓰는 것은 막지 못한다.
그래서 README에 마지막 줄의 hash(head)를 적어 둔다. 전자서명은 쓰지 않았다.
"""
import json
import os
import time

from mock_payment import Ledger, canonical, digest

GENESIS = "0" * 64


def line_hash(line: dict) -> str:
    return digest({k: line[k] for k in ("seq", "ts", "kind", "data", "prev")})


class Record:
    def __init__(self, path: str):
        self.path = path
        self.lines = []
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                self.lines = [json.loads(x) for x in f if x.strip()]

    def append(self, kind: str, data: dict) -> dict:
        prev = self.lines[-1]["hash"] if self.lines else GENESIS
        line = {"seq": len(self.lines) + 1, "ts": time.time(), "kind": kind,
                "data": data, "prev": prev}
        line["hash"] = line_hash(line)
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(canonical(line).decode("utf-8") + "\n")
        self.lines.append(line)
        return line

    # ---- 기록에서 다시 계산하는 파생 뷰 ----
    def ledger(self) -> Ledger:
        led = Ledger()
        for line in self.lines:
            if line["kind"] == "ledger_post":
                led.entries.extend(line["data"]["entries"])
        return led

    def state(self, contract_id: str) -> str | None:
        st = None
        for line in self.lines:
            d = line["data"]
            if line["kind"] == "state" and d["contract_id"] == contract_id:
                st = d["to"]
        return st

    def find(self, line_kind: str, contract_id: str, **match) -> dict | None:
        for line in self.lines:
            d = line["data"]
            if line["kind"] != line_kind:
                continue
            cid = d.get("contract_id") or d.get("body", {}).get("contract_id")
            if cid == contract_id and all(d.get(k) == v for k, v in match.items()):
                return line
        return None
