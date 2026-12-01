"""Step 2: seal the agreement into a meshkit.transaction-contract/v1 wrapper {body, hash, auth_tags}.

The payment layer (mock_payment.py) only reads this wrapper; it never edits a contract field.
"""

import datetime as dt

from .common import digest, tag

FEE_RATE = 0.03
PLATFORM = "platform:meshkit-superapp"


def seal(
    agreement: dict,
    mandate: dict,
    keys: dict,
    created_at: str,
    refund_window_hours: int,
) -> dict:
    created = dt.datetime.fromisoformat(created_at)
    body = {
        "schema": "meshkit.transaction-contract/v1",
        "contract_id": "ctr-" + agreement["agreement_hash"][:16],
        "parties": {
            "buyer": agreement["buyer"],
            "seller": agreement["seller"],
            "platform": PLATFORM,
        },
        "item": agreement["item"],
        "offer": {
            "unit_price": agreement["agreed_unit_price"],
            "qty": agreement["qty"],
            "total": agreement["agreed_total"],
            "currency": "credits",
        },
        "terms": {"refund_window_hours": refund_window_hours, "fee_rate": FEE_RATE},
        "negotiation": {
            "agreement_hash": agreement["agreement_hash"],
            "rounds": agreement["rounds"],
        },
        "mandate_ref": {
            "mandate_id": mandate["mandate_id"],
            "mandate_hash": digest(mandate),
        },
        "created_at": created_at,
        "expires_at": (created + dt.timedelta(hours=24)).isoformat(),
    }
    return {
        "body": body,
        "hash": digest(body),
        "auth_tags": {
            "buyer": tag(keys["buyer"], body),
            "seller": tag(keys[agreement["seller"]], body),
        },
    }
