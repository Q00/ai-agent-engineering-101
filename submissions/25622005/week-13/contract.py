# Seals a negotiated agreement into a meshkit.transaction-contract/v1 wrapper: {body, hash, auth_tags}.
# Hashing and tagging reuse mock_payment.py, so the payment layer checks the same bytes.
import hmac
from mock_payment import digest, auth_tag

SCHEMA = "meshkit.transaction-contract/v1"


def party_tag(party: str, contract_hash: str) -> str:
    # One tag per party over (party, contract hash). HMAC with the demo key: authentication, not non-repudiation.
    return auth_tag({"party": party, "contract_hash": contract_hash})


def seal(negotiation: dict, contract_id: str) -> dict:
    a = negotiation["agreement"]
    body = {
        "schema": SCHEMA,
        "contract_id": contract_id,
        "parties": {"user": a["user"], "seller": a["seller"]},
        "offer": {"item": a["item"], "sku": a["sku"], "grade": a["grade"], "qty": a["qty"],
                  "total": a["total"], "currency": a["currency"]},
        "negotiation_hash": digest({"turns": negotiation["turns"]}),
        "agreed_at": a["agreed_at"],
    }
    h = digest(body)
    return {"body": body, "hash": h,
            "auth_tags": {p: party_tag(p, h) for p in ("user", "seller")}}


def verify(contract: dict) -> list:
    """Returns the list of problems; empty means the wrapper is intact."""
    problems = []
    body = contract["body"]
    if body.get("schema") != SCHEMA:
        problems.append("schema")
    if digest(body) != contract["hash"]:
        problems.append("hash")
    for p in ("user", "seller"):
        if not hmac.compare_digest(contract["auth_tags"].get(p, ""), party_tag(p, contract["hash"])):
            problems.append("auth_tag:" + p)
    return problems
