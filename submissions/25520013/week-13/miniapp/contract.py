"""Step 2: seal the agreement into a meshkit.transaction-contract/v1 wrapper {body, hash, auth_tags}.

The terms are copied from the signed checkout unchanged. The payment layer only reads this wrapper.
"""

from .common import digest, kst, tag

PLATFORM = "market.ourolabs.ai"


def seal(agreement: dict, settle: dict, chain_info: dict, mandate: dict, keys: dict) -> dict:
    co = agreement["checkout_payload"]
    body = {
        "schema": "meshkit.transaction-contract/v1",
        "contract_id": "ctr-" + agreement["agreement_hash"][:16],
        "parties": {"buyer": agreement["buyer"], "seller": co["shop"], "platform": PLATFORM},
        # name comes from the market's settle event: the checkout carries only the SKU
        "item": {"sku": co["item"], "name": settle["data"]["name"], "unit": co["unit"], "grade": co["claim"], "qty": 1},
        "offer": {"unit_price": co["price"], "qty": 1, "total": co["price"], "currency": co["currency"]},
        "terms": {
            "warranty_hours": co["warranty_hours"],
            "market_fee_bps": chain_info["market_fee_bps"],
            "network_fee_credits": chain_info["network_fee_credits"],
        },
        "agreement": {
            "agreement_hash": agreement["agreement_hash"],
            "checkout_id": co["id"],
            "checkout_hash": agreement["checkout_hash"],
        },
        "mandate_ref": {"mandate_id": mandate["mandate_id"], "mandate_hash": digest(mandate)},
        "created_at": kst(co["iat"]),
    }
    return {
        "body": body,
        "hash": digest(body),
        "auth_tags": {"buyer": tag(keys["buyer"], body), "seller": tag(keys["seller"], body)},
    }
