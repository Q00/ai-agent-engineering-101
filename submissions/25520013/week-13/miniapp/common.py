"""Canonical JSON, digests, HMAC tags and a deterministic clock (shared by every step)."""

import datetime as dt
import hashlib
import hmac
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))


def canonical(payload) -> bytes:
    """Same canonical form as week-13 mock_payment.py."""
    return json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest(payload) -> str:
    return hashlib.sha256(canonical(payload)).hexdigest()


def tag(key: str, payload) -> str:
    """HMAC-SHA256 authentication tag. Not a non-repudiation signature."""
    return hmac.new(key.encode("utf-8"), canonical(payload), hashlib.sha256).hexdigest()


def load_json(rel: str):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def demo_keys() -> dict:
    return load_json("config/demo_keys.json")


class Clock:
    """Logical clock so the logs are byte-identical across runs; ticks come from the seeded RNG."""

    def __init__(self, start_iso: str, rng):
        self.now = dt.datetime.fromisoformat(start_iso)
        self.rng = rng

    def tick(self) -> str:
        self.now += dt.timedelta(seconds=self.rng.randint(2, 40))
        return self.now.isoformat()
