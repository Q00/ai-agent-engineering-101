# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Bridge the existing checkout proofs and A2A gate to the shared policy.

The caller owns the authenticated snapshots, issue-turn identity and signed
payload. No path here performs network I/O, signs a ticket or moves money.
"""

import base64
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite

from checkout_policy import evaluate


EGG_PACK = re.compile(r"(?<![\d.])(\d{1,3})\s*(?:구|알)(?![가-힣])")


@dataclass(frozen=True, slots=True)
class CheckoutTurn:
    task: str
    turn: str
    now: int
    lines: tuple
    prior: Mapping | None = None


@dataclass(frozen=True, slots=True)
class OfferProof:
    """Verified using the existing signer and unit checks for this digest."""

    issued_turn: str
    signature_verified: bool
    available: bool
    stock: Mapping
    pack_unit: str | None = None
    pack_amount: int | None = None
    prior_digest: str | None = None
    payment_state: str | None = None


def capture_verified_claim(token, digest):
    """Drop-in replacement for the seller's checkout_claim after signature check."""
    part = token.split(".")[1]
    payload = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
    claim = {
        "digest": digest,
        "task": payload.get("task"),
        "sku": payload.get("item"),
        "unit": payload.get("unit"),
        "grade": payload.get("claim"),
        "price": payload.get("price"),
        "iat": payload.get("iat"),
        "market_certificate": payload.get("cert"),
        "warranty_hours": payload.get("warranty_hours"),
    }
    if "exp" in payload:
        claim["exp"] = payload["exp"]
    return claim


def certificate_grade(claim, stock):
    certificate = claim.get("market_certificate")
    if not isinstance(certificate, dict) or certificate != stock.get("cert") or not certificate.get("sig"):
        return None
    signed = certificate.get("cert")
    if not isinstance(signed, dict):
        return None
    if signed.get("sku") != stock.get("sku") or signed.get("unit") != stock.get("unit"):
        return None
    grade = signed.get("grade")
    return grade if grade in ("A", "B", "C") else None


def checkout_deadline(claim):
    """v37 signs iat, and the existing guard uses a ten-minute lifetime."""
    issued = claim.get("iat")
    if type(issued) is not int:
        return None
    if "exp" not in claim:
        return issued + 600
    explicit = claim["exp"]
    return min(explicit, issued + 600) if type(explicit) is int else None


def normalize_offer(claim, proof):
    """Missing or conflicting evidence stays unknown and cannot grant authority."""
    sku, unit, grade = (claim.get(field) for field in ("sku", "unit", "grade"))
    offer = {
        "digest": claim.get("digest"),
        "task": claim.get("task"),
        "turn": proof.issued_turn if proof else None,
        "sku": sku,
        "unit": unit,
        "grade": grade,
        "price": claim.get("price"),
        "checkout_expires_at": checkout_deadline(claim),
        "verified": bool(proof and proof.signature_verified is True),
        "available": False,
    }
    if not proof or not isinstance(proof.stock, Mapping):
        return offer

    row = proof.stock
    if (row.get("sku"), row.get("unit"), row.get("grade")) != (sku, unit, grade):
        return offer
    offer["available"] = proof.available is True
    deadline = row.get("expires_at")
    offer["item_expires_at"] = int(deadline) if type(deadline) in (int, float) and isfinite(deadline) else None
    offer["kind"] = row.get("kind")
    offer["pack_unit"] = proof.pack_unit
    offer["pack_amount"] = proof.pack_amount
    if proof.pack_unit is None and re.search(r"계란|달걀|유정란|특란|등급란", str(row.get("name") or "")):
        if pack := EGG_PACK.search(str(row.get("name") or "")):
            offer["pack_unit"], offer["pack_amount"] = "count", int(pack[1])
    offer["certificate_grade"] = certificate_grade(claim, row)
    offer["prior_digest"] = proof.prior_digest
    offer["payment_state"] = proof.payment_state
    return offer


def _evaluate(current, claims, proofs, *, stage="delivery", delivered=(), already_allowed=None):
    offers = []
    # A transport key or visible SKU does not associate evidence with a token:
    # use only the digest supplied by the verified checkout claim.
    for claim in claims:
        if not isinstance(claim, Mapping):
            continue
        digest = claim.get("digest")
        offer = normalize_offer(claim, proofs.get(digest))
        if already_allowed is not None and digest not in already_allowed:
            offer["available"] = False
        offers.append(offer)
    return evaluate(
        current.lines, offers, task=current.task, turn=current.turn, now=current.now,
        stage=stage, delivered=delivered,
        prior=dict(current.prior) if isinstance(current.prior, Mapping) else {},
    )


def evaluate_issue(current, signed_claims, proofs):
    """Check the signed batch before checkout index/hold persistence or emission."""
    return _evaluate(current, signed_claims, proofs)


def delivery_gate(current, proofs):
    """Authorize each item using the common policy and authenticated facts."""
    def filter_current(claims):
        checked = _evaluate(current, claims, proofs)
        checked["facts"] = {
            digest: {field: proofs[digest].stock.get(field)
                     for field in ("name", "kind", "expires_at")}
            for digest in checked["allow"]
        }
        return checked
    return filter_current


def ordered_delivery(verified_pairs, verdict):
    """Build the attachment order from the policy's allow list and verified pairs."""
    allowed = verdict.get("allow") if isinstance(verdict, Mapping) else None
    if not isinstance(allowed, (list, tuple)):
        return []
    pairs = {claim["digest"]: (claim, token) for claim, token in verified_pairs}
    return [pairs[digest] for digest in dict.fromkeys(
        digest for digest in allowed if isinstance(digest, str) and digest in pairs
    )]


def compare_delivery(current, claims, proofs, baseline):
    """Compare independently proven offers while leaving the live verdict untouched."""
    existing = list(baseline["allow"])
    seen = {claim.get("digest") for claim in claims}
    missing = [digest for digest in dict.fromkeys(
        [claim.get("digest") for claim in claims] + existing
    ) if digest not in seen or digest not in proofs]
    if missing:
        return {"comparison": "unknown", "missing_proof": missing}
    candidate = delivery_gate(current, proofs)(claims)["allow"]
    return {"comparison": "ready", "existing": existing, "candidate": candidate,
            "removed": [digest for digest in existing if digest not in candidate],
            "added": [digest for digest in candidate if digest not in existing]}


def shadow_delivery_gate(existing_gate, current, proofs):
    """Compare against the historical intersection without driving delivery."""
    def filter_current(claims):
        verdict = existing_gate(claims) if existing_gate is not None else {}
        if not isinstance(verdict, Mapping):
            verdict = {"allow": verdict} if isinstance(verdict, (list, tuple, set, frozenset)) else {}
        allowed = verdict.get("allow")
        already_allowed = {digest for digest in allowed if isinstance(digest, str)} if isinstance(
            allowed, (list, tuple, set, frozenset)
        ) else set()
        checked = _evaluate(current, claims, proofs, already_allowed=already_allowed)
        result = {**verdict, **checked}
        facts = verdict.get("facts")
        if "facts" in result:
            result["facts"] = ({digest: facts[digest] for digest in checked["allow"] if digest in facts}
                               if isinstance(facts, Mapping) else {})
        return result
    return filter_current


def evaluate_buy(current, signed_claims, proofs, delivered):
    """Validate locally selected claims for the current delivered artifact."""
    return _evaluate(current, signed_claims, proofs, stage="buy", delivered=delivered)
