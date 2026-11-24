"""Validate the official Round 4 quote and preserve its confirmation identifier."""

from dataclasses import dataclass
from hashlib import sha256
import re

from .restock import quote_can_pay


ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
TX_HASH = re.compile(r"0x[0-9a-fA-F]{64}")


@dataclass(frozen=True)
class SupplyTransfer:
    quote_id: str
    to: str
    wei: int
    digest: str

    def confirmation(self, tx_hash):
        if not isinstance(tx_hash, str) or not TX_HASH.fullmatch(tx_hash):
            raise ValueError("expected the hash of the existing supply transfer")
        return {"quote": self.quote_id, "tx_hash": tx_hash}


def transfer_for_quote(body, *, observed_at, now, p95_seconds, expected_to, max_wei):
    """Build payment inputs from a trusted 402 response, with a cap and expiry check."""
    ident, lifetime, pay = body.get("quote"), body.get("expires_in"), body.get("pay")
    if (not isinstance(ident, str) or not 1 <= len(ident) <= 128 or type(lifetime) is not int
            or observed_at > now or not isinstance(pay, dict) or not quote_can_pay(
                now=now, expires_at=observed_at + lifetime, p95_seconds=p95_seconds,
            )):
        raise ValueError("missing or stale supply quote")
    to, raw_wei = pay.get("to"), pay.get("wei")
    digest = "0x" + sha256(ident.encode("utf-8")).hexdigest()
    if (not isinstance(to, str) or not ADDRESS.fullmatch(to) or to.casefold() != expected_to.casefold()
            or not isinstance(raw_wei, str) or not re.fullmatch(r"[0-9]{1,78}", raw_wei)
            or not 0 < int(raw_wei) <= max_wei or pay.get("data") != digest):
        raise ValueError("supply quote destination, amount or identifier does not match")
    return SupplyTransfer(ident, to, int(raw_wei), digest)
