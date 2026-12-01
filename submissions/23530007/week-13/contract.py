"""The contract wrapper the payment layer reads: {"body", "hash", "auth_tags"} with schema meshkit.transaction-contract/v1.

mock_payment.py (the lecture's layer) reads only body.schema, body.contract_id, body.parties.seller and body.offer.total,
and checks hash == digest(body). Everything else in the body is what the two agents agreed on, kept so a third party can
compare the contract with the negotiation it came from. Week-13 code never changes a contract after it is sealed: payment
and refund only append meshkit.transaction-event/v1 events that point at contract_id and hash.

Tags: one HMAC per party over the canonical body (the week-7 baseline). They show that a holder of that party's key saw
exactly this body; they are not signatures a third party can attribute to one side. The seller's real signature is on its
checkout (EIP-191, Round 4 shop wallet); the contract carries that checkout's claims and the SHA-256 of the signed string.
"""
import hashlib
import hmac

from mock_payment import canonical, digest

SCHEMA = "meshkit.transaction-contract/v1"
# Demo keys, public on purpose so anyone can recompute the tags (same spirit as PLATFORM_SECRET in mock_payment.py).
PARTY_KEYS = {"user": b"week13-demo-user-key", "seller": b"week13-demo-seller-key"}


def party_tag(party: str, body: dict) -> str:
    return hmac.new(PARTY_KEYS[party], canonical(body), hashlib.sha256).hexdigest()


def make_contract(agreement: dict, transcript_sha256: str) -> dict:
    """Seal an agreement (see user_agent.negotiate) into the wrapper. The same agreement always gives the same contract."""
    offer = {"sku": agreement["sku"], "name": agreement["name"], "grade": agreement["grade"], "qty": 1,
             "unit_price": agreement["price"], "total": agreement["price"], "currency": "credits"}
    core = {"parties": {"user": agreement["user"], "seller": agreement["seller"]}, "offer": offer,
            "agreed_at": agreement["agreed_at"], "transcript_sha256": transcript_sha256}
    body = {
        "schema": SCHEMA,
        "contract_id": "ctr-" + digest(core)[:16],
        "parties": core["parties"],
        "offer": offer,
        "terms": {"warranty_hours": agreement["checkout"].get("warranty_hours", 0),
                  "refund": "full amount back to the user; the platform returns its fee (reverse entries, same contract_id)"},
        "negotiation": {"turns": agreement["turns"], "first_offer": agreement["first_offer"],
                        "counter_offer": agreement["counter_offer"], "agreed": agreement["price"],
                        "transcript_sha256": transcript_sha256},
        "evidence": {"seller_checkout": agreement["checkout"]},
        "agreed_at": agreement["agreed_at"],
    }
    return {"body": body, "hash": digest(body),
            "auth_tags": {"user": party_tag("user", body), "seller": party_tag("seller", body)}}


def check_contract(signed: dict) -> list:
    """Problems found in a wrapper (empty list = sound). Used before routing; verify.py repeats it on its own."""
    problems = []
    body = signed.get("body") or {}
    if body.get("schema") != SCHEMA:
        problems.append("schema is not " + SCHEMA)
    if digest(body) != signed.get("hash"):
        problems.append("hash does not match the body")
    for party in ("user", "seller"):
        if not hmac.compare_digest(party_tag(party, body), str((signed.get("auth_tags") or {}).get(party))):
            problems.append(f"{party} tag does not match the body")
    offer = body.get("offer") or {}
    if not isinstance(offer.get("total"), int) or offer.get("total", 0) <= 0:
        problems.append("offer.total is not a positive whole number")
    if offer.get("total") != (offer.get("unit_price") or 0) * (offer.get("qty") or 0):
        problems.append("offer.total is not unit_price x qty")
    if offer.get("total") != ((body.get("evidence") or {}).get("seller_checkout") or {}).get("price"):
        problems.append("offer.total differs from the price on the seller's checkout")
    return problems
