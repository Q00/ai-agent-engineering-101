"""The transaction record: one JSON object per line, appended and never rewritten.

Every line carries the hash of the line before it ("prev"), so a line that was changed, dropped or reordered later shows
up when the chain is recomputed (verify.py does that without importing this file). The ledger is not stored as balances:
the "ledger" lines hold the entries, and a balance is the sum of an account's entries, as in mock_payment.Ledger.

Line: {"seq", "ts", "kind", "contract_id", "state", "data", "prev"}
kind:  negotiation | contract | routing | ledger | event      state: the contract's state after this line
States: negotiated -> contracted -> routed -> settled -> refunded, or routed -> declined / rejected (nothing is paid).
"""
import json
import time
from pathlib import Path

from mock_payment import Ledger, digest

GENESIS = "0" * 64
NEXT = {None: {"negotiated"}, "negotiated": {"contracted"}, "contracted": {"routed", "declined", "rejected"},
        "routed": {"settled"}, "settled": {"refunded"}, "refunded": set(), "declined": set(), "rejected": set()}


class Record:
    def __init__(self, path):
        self.path = Path(path)
        self.lines = []
        if self.path.exists():
            self.lines = [json.loads(x) for x in self.path.read_text(encoding="utf-8").splitlines() if x.strip()]

    def state(self, contract_id):
        """The state a contract is in now: the state on its last line (None when the record has never seen it)."""
        mine = [x for x in self.lines if x["contract_id"] == contract_id]
        return mine[-1]["state"] if mine else None

    def append(self, kind, contract_id, state, data):
        """Add one line. A state change that the state machine does not allow is refused before anything is written."""
        now = self.state(contract_id)
        if state != now and state not in NEXT[now]:
            raise ValueError(f"{contract_id}: {now} -> {state} is not allowed")
        line = {"seq": len(self.lines) + 1, "ts": round(time.time(), 3), "kind": kind, "contract_id": contract_id,
                "state": state, "data": data, "prev": digest(self.lines[-1]) if self.lines else GENESIS}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as f:          # append only: the file is never opened for writing
            f.write(json.dumps(line, ensure_ascii=False, sort_keys=True) + "\n")
        self.lines.append(line)
        return line

    def ledger(self):
        """A mock_payment.Ledger holding every entry the record has, in order."""
        led = Ledger()
        for x in self.lines:
            if x["kind"] == "ledger":
                led.entries.extend(x["data"]["entries"])
        return led

    def find(self, contract_id, kind, event=None):
        for x in self.lines:
            if x["contract_id"] == contract_id and x["kind"] == kind and (event is None or x["data"].get("event") == event):
                return x["data"]
        return None


def balances(ledger):
    b = {a: ledger.balance(a) for a in ("user", "seller", "platform")}
    b["sum"] = sum(b.values())
    return b
