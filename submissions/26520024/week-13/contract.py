"""Week 13: the agreement of a negotiation as a meshkit.transaction-contract/v1 wrapper {body, hash, auth_tags}.

The contract is made once and never changed afterwards: the payment layer (mock_payment.py, the lecture's file,
unchanged) reads body.offer.total and body.parties.seller, checks digest(body) == hash, and appends events that point
at contract_id and hash. The auth tags are HMAC with demo keys: they show the wrapper was made with the parties' lab
keys and was not altered. They are not non-repudiation signatures (week 13, "HMAC은 실습용 인증·무결성 기준선").
"""
import hashlib
import hmac

from mock_payment import canonical, digest

SCHEMA = "meshkit.transaction-contract/v1"
# Lab keys, published on purpose so that a third party can replay the record (assignment: code and settings public).
PARTY_KEYS = {"buyer": b"week13-demo-buyer-key", "seller": b"week13-demo-seller-key"}


def party_tag(role, body):
    return hmac.new(PARTY_KEYS[role], canonical(body), hashlib.sha256).hexdigest()


def negotiation_hash(turns):
    return hashlib.sha256(canonical({"turns": turns})).hexdigest()


def build_contract(agreement, turns):
    """agreement: {buyer, seller, item: {sku, name, grade, unit}, total, currency, agreed_at}."""
    total = int(agreement["total"])
    if total <= 0:
        raise ValueError("the agreed total must be a positive whole number")
    body = {
        "schema": SCHEMA,
        "contract_id": "c-" + hashlib.sha256(canonical({"agreement": agreement})).hexdigest()[:16],
        "created_at": agreement["agreed_at"],
        "parties": {"buyer": agreement["buyer"], "seller": agreement["seller"]},
        "offer": {"item": agreement["item"], "quantity": 1, "unit_price": total, "total": total,
                  "currency": agreement.get("currency", "credits")},
        "terms": {"refund": "a refund is posted as reversing ledger entries under the same contract id; nothing is "
                            "deleted", "warranty_hours": 0},
        "negotiation_hash": negotiation_hash(turns),
    }
    return {"body": body, "hash": digest(body),
            "auth_tags": {"alg": "HMAC-SHA256", "buyer": party_tag("buyer", body), "seller": party_tag("seller", body)}}


def check_contract(wrapper, turns=None):
    """The problems of a wrapper, as a list (empty: it holds)."""
    bad, body = [], wrapper.get("body") or {}
    if body.get("schema") != SCHEMA:
        bad.append("schema is not " + SCHEMA)
    if digest(body) != wrapper.get("hash"):
        bad.append("hash does not match the body")
    for role in ("buyer", "seller"):
        if not hmac.compare_digest(party_tag(role, body), str((wrapper.get("auth_tags") or {}).get(role))):
            bad.append(f"auth tag of the {role} does not verify")
    offer = body.get("offer") or {}
    if not isinstance(offer.get("total"), int) or offer.get("total", 0) <= 0:
        bad.append("offer.total is not a positive whole number")
    if not (body.get("parties") or {}).get("seller") or not (body.get("parties") or {}).get("buyer"):
        bad.append("parties.buyer and parties.seller are required")
    if turns is not None and body.get("negotiation_hash") != negotiation_hash(turns):
        bad.append("negotiation_hash does not match the negotiation in the record")
    return bad
