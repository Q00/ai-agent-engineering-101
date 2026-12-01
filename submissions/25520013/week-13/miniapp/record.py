"""Append-only, hash-chained JSONL transaction record.

Each line is {"seq", "step", "kind", "payload", "prev_hash", "record_hash"} where
record_hash = sha256(canonical({seq, step, kind, payload, prev_hash})). Changing any line breaks
its own record_hash and the prev_hash of the next line.
"""

import json
from pathlib import Path

from .common import digest

GENESIS = "0" * 64


class Recorder:
    def __init__(self, path: Path, prev_hash: str = GENESIS, start_seq: int = 1):
        self.path = path
        self.prev = prev_hash
        self.seq = start_seq
        self.lines = []

    def append(self, step: str, kind: str, payload) -> dict:
        rec = {
            "seq": self.seq,
            "step": step,
            "kind": kind,
            "payload": payload,
            "prev_hash": self.prev,
        }
        rec["record_hash"] = digest(rec)
        self.lines.append(rec)
        self.prev = rec["record_hash"]
        self.seq += 1
        return rec

    def write(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8") as f:
            for rec in self.lines:
                f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
