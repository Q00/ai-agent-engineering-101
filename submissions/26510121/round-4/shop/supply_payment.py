"""Validate the official Round 4 quote and preserve its confirmation identifier."""

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isfinite
import re

from .restock import quote_can_pay
from .store import Conflict


ADDRESS = re.compile(r"0x[0-9a-fA-F]{40}")
TX_HASH = re.compile(r"0x[0-9a-fA-F]{64}")
SIGNER_DENIAL = re.compile(
    r"PermissionError: (?:no wallet capability for this call|permission\.wallet does not include 'pay'|"
    r"permission\.identity does not include 'shop'|[0-9]+ wei is above permission\.pay_limit \([0-9]+ credits\))"
)
RECEIPT_TIMEOUT = re.compile(r"TimeoutError: transfer (0x[0-9a-fA-F]{64}) has no receipt after [0-9]+ s")
FAILED_RECEIPT = re.compile(r"RuntimeError: transfer 0x[0-9a-fA-F]{64} failed on chain")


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


def transfer_for_quote(body, *, observed_at, now, p95_seconds, expected_to, max_wei, credit_wei):
    """Build payment inputs from a trusted 402 response, with a cap and expiry check."""
    ident, lifetime, pay = body.get("quote"), body.get("expires_in"), body.get("pay")
    if (not isinstance(ident, str) or not 1 <= len(ident) <= 128 or type(lifetime) is not int
            or observed_at > now or not isinstance(pay, dict) or not quote_can_pay(
                now=now, expires_at=observed_at + lifetime, p95_seconds=p95_seconds,
            )):
        raise ValueError("missing or stale supply quote")
    to, raw_wei = pay.get("to"), pay.get("wei")
    digest = "0x" + sha256(ident.encode("utf-8")).hexdigest()
    total, goods, storage, forum_fees = (body.get(name) for name in ("total", "goods", "storage", "forum_fees"))
    if (not isinstance(to, str) or not ADDRESS.fullmatch(to) or to.casefold() != expected_to.casefold()
            or not isinstance(raw_wei, str) or not re.fullmatch(r"[0-9]{1,78}", raw_wei)
            or type(credit_wei) is not int or credit_wei <= 0
            or any(type(value) is not int or value < 0 for value in (total, goods, storage, forum_fees))
            or total != goods + storage + forum_fees or int(raw_wei) != total * credit_wei
            or not 0 < int(raw_wei) <= max_wei or pay.get("data") != digest):
        raise ValueError("supply quote destination, amount or identifier does not match")
    return SupplyTransfer(ident, to, int(raw_wei), digest)


def begin_supply_transfer(store, body, *, shop, now, pay, **checks):
    """Persist the operation before payment and return the original confirmation on retries."""
    if not isinstance(shop, str) or not shop:
        raise ValueError("shop identity required")
    quote_id = body.get("quote")
    if not isinstance(quote_id, str) or not 1 <= len(quote_id) <= 128:
        raise ValueError("invalid quote")
    op_id = f"supply:{quote_id}"
    state = store.operation_status(op_id)
    if state in {"pending", "settled"}:
        saved = store.observation("4", "supply_transfer", op_id, now)
        if not saved or saved["shop"] != shop:
            return {"action": "reconcile", "operation_id": op_id}
        return {"action": "settled" if state == "settled" else "confirm",
                "operation_id": op_id, "confirmation": saved["confirmation"]}
    transfer = transfer_for_quote(body, now=now, **checks)
    deadline = checks["observed_at"] + body["expires_in"]
    store.expire_unsigned(now)
    state = store.open_operation(op_id, "4", "supply", shop, quote_id, deadline, now)
    if state != "reserved":
        return {"action": "reconcile", "operation_id": op_id}
    envelope = {"status": 402, "observed_at": checks["observed_at"], "body": body}
    store.observe("4", "supply_quote", op_id, checks["observed_at"], now, envelope)
    if not store.pending(op_id, now):
        return {"action": "reconcile", "operation_id": op_id}
    try:
        tx_hash = pay(transfer.to, transfer.wei, transfer.digest)
    except PermissionError as error:
        # The kit wraps every signer exception in PermissionError, including failures after broadcast.
        message = str(error)
        if SIGNER_DENIAL.fullmatch(message) or message == "permission.wallet is empty: this tool may not use the wallet":
            store.release(op_id, remote_terminal=True)
            return {"action": "wallet_refused_before_send", "operation_id": op_id}
        if FAILED_RECEIPT.fullmatch(message):
            store.release(op_id, remote_terminal=True)
            return {"action": "wallet_transfer_failed", "operation_id": op_id}
        timeout = RECEIPT_TIMEOUT.fullmatch(message)
        if not timeout:
            error_type = re.match(r"([A-Za-z]+Error): ", message)
            cause = error_type[1] if error_type else "PermissionError"
            store.observe("4", "supply_wallet_error", op_id, now, now, {"type": cause})
            return {"action": "transfer_hash_unknown", "operation_id": op_id, "wallet_error": cause}
        tx_hash = timeout[1]
        action = "await_receipt"
    else:
        action = "confirm"
    confirmation = transfer.confirmation(tx_hash)
    store.observe("4", "supply_transfer", op_id, now, now,
                  {"shop": shop, "total": body["total"], "confirmation": confirmation})
    return {"action": action, "operation_id": op_id, "confirmation": confirmation}


def resume_supply(store, operation, shop, now):
    """Use only the locally recorded confirmation for this shop and operation."""
    saved = store.observation("4", "supply_transfer", operation, now)
    if not saved or saved["shop"] != shop:
        return None
    confirmation = saved["confirmation"]
    if (not isinstance(confirmation, dict) or set(confirmation) != {"quote", "tx_hash"}
            or operation != f"supply:{confirmation['quote']}"
            or not isinstance(confirmation["tx_hash"], str) or not TX_HASH.fullmatch(confirmation["tx_hash"])):
        return None
    return confirmation


def record_supply_delivery(store, *, operation_id, shop, tx_hash, total, verified_at):
    """Complete payment after an authenticated delivery or matching public supply event."""
    saved = store.observation("4", "supply_transfer", operation_id, verified_at)
    if (not saved or saved["shop"] != shop or saved["confirmation"]["tx_hash"] != tx_hash
            or type(total) is not int or saved["total"] != total):
        raise Conflict("supply delivery does not match the recorded transfer")
    return store.complete(operation_id, f"supply-tx:{tx_hash.casefold()}", -total, verified_at)


def pending_deliveries(store, shop):
    pending = {}
    for operation, at, raw in store.pending_supply_transfers(shop):
        row = json.loads(raw)
        pending[row["confirmation"]["tx_hash"]] = (operation, row["total"], at)
    return pending


def reconcile_deliveries(store, shop, pending, events):
    """Recover confirmation when supply succeeded but the HTTP reply was lost."""
    completed = 0
    for event in events:
        if event.get("round") != 4 or event.get("kind") != "supply":
            continue
        data, stamp = event.get("data"), event.get("ts")
        if (not isinstance(data, dict) or data.get("shop") != shop
                or not isinstance(data.get("tx_hash"), str) or type(stamp) not in (int, float) or not isfinite(stamp)):
            continue
        tx_hash = data["tx_hash"]
        original = pending.get(tx_hash)
        if original is None:
            continue
        operation, total, observed_at = original
        charges = (data.get("total"), data.get("storage"), data.get("fees"))
        if stamp < observed_at or any(type(value) is not int or value < 0 for value in charges) or sum(charges) != total:
            continue
        completed += record_supply_delivery(store, operation_id=operation, shop=shop, tx_hash=tx_hash,
                                            total=total, verified_at=int(stamp))
    return completed
