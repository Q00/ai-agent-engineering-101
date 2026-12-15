"""Week 13: the trade record, an append-only JSONL file with a hash chain.

Each line: {"seq", "type", "at", "state", "data", "prev", "entry_hash"}; entry_hash = sha256 of the canonical JSON of
the other fields, prev = the entry_hash of the line before ("" for the first). Lines are only ever added: a re-run
writes a new file, a refund adds lines to the end of the file of the trade it refunds.
"""
import hashlib
import json
import time
from pathlib import Path

from mock_payment import canonical

# what may follow what
STATES = {None: {"negotiated"}, "negotiated": {"contracted"}, "contracted": {"authorized", "rejected"},
          "authorized": {"settled"}, "settled": {"refunded"}, "refunded": set(), "rejected": set()}


def entry_hash(e):
    return hashlib.sha256(canonical({k: e[k] for k in ("seq", "type", "at", "state", "data", "prev")})).hexdigest()


def read(path):
    p = Path(path)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def append(path, kind, data, state, at=None):
    """Adds one line; the file is opened for appending only."""
    rows = read(path)
    last = rows[-1] if rows else None
    cur = last["state"] if last else None
    if state != cur and state not in STATES.get(cur, set()):
        raise ValueError(f"state {cur} cannot go to {state}")
    e = {"seq": (last["seq"] + 1) if last else 1, "type": kind, "at": round(time.time() if at is None else at, 3),
         "state": state, "data": data, "prev": last["entry_hash"] if last else ""}
    e["entry_hash"] = entry_hash(e)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
    return e
