"""Refund of a settled contract: the opposite entries under the same contract id, and an event that says so.

Nothing is deleted. The settlement's three entries stay in the ledger; three more with the signs turned are appended,
so each account is back where it was before the trade and the ledger still sums to zero. The contract itself is not
touched: the refund is a meshkit.transaction-event/v1 event that points at the contract id and hash, like the settlement.
"""
import time

from mock_payment import auth_tag, digest


def refund_and_receipt(ledger, signed_contract, settled_event):
    """Post the reverse of the settlement and return the "refunded" event. The caller checks the state first (record.py)."""
    body = signed_contract["body"]
    if digest(body) != signed_contract["hash"]:
        raise ValueError("contract hash mismatch")
    if settled_event.get("event") != "settled" or settled_event.get("contract_hash") != signed_contract["hash"]:
        raise ValueError("this settlement does not belong to the contract")
    amount, fee = settled_event["amount"], settled_event["fee"]
    txn_id = body["contract_id"]
    ledger.post(txn_id, {"user": +amount,
                         "seller": -(amount - fee),
                         "platform": -fee})
    event = {
        "schema": "meshkit.transaction-event/v1",
        "event": "refunded",
        "contract_id": txn_id,
        "contract_hash": signed_contract["hash"],
        "amount": amount,
        "fee": fee,
        "refunds": settled_event["platform_auth_tag"],      # which settlement this undoes
        "refunded_at": time.time(),
    }
    event["platform_auth_tag"] = auth_tag(event)
    return event
