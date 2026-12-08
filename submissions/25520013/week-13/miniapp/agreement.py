"""Step 1: the agreement = the real customer turn + the shop's signed checkout, with its signature checked."""

from .common import digest, kst
from .source import checkout_hash, recover_signer


def build(src: dict) -> dict:
    talk, payload, jwt = src["talk"], src["payload"], src["jwt"]
    shop_address = src["join"]["data"]["pubkey"]
    signer = recover_signer(jwt)
    agreement = {
        "kind": "negotiation-agreement",
        "source": "Round 4 shop lee-sungsoo, logs/talk.jsonl + shop_desk checkout_jwt (logs/react.jsonl)",
        "buyer": talk["from"],
        "seller": payload["shop"],
        "conversation": [
            {"by": talk["from"], "text": talk["text"], "at": kst(talk["ts"])},
            {"by": payload["shop"], "text": talk["reply"], "attached": "checkout_jwt", "at": kst(talk["ts"])},
        ],
        "how_agreed": "price question -> shop quote with signed checkout -> buyer accepts by paying it unchanged (no counteroffer)",
        "checkout_jwt": jwt,
        "checkout_header": src["header"],
        "checkout_payload": payload,
        "checkout_hash": checkout_hash(jwt),
        "signature": {
            "scheme": "EIP-191 personal_sign over header.payload",
            "recovered_signer": signer,
            "shop_address": shop_address,
            "shop_address_source": f"market ledger join event seq {src['join']['seq']}",
            "valid": signer.lower() == shop_address.lower(),
        },
        "agreed_unit_price": payload["price"],
        "qty": 1,
        "agreed_total": payload["price"],
    }
    agreement["agreement_hash"] = digest({k: v for k, v in agreement.items() if k != "agreement_hash"})
    return agreement
