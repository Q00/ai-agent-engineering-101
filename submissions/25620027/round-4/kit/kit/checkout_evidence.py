# [SUNGJINHO 추가 파일] 공식 Round 4 키트 v5.3에는 없는 파일. 역할은 kit/README.md 참고. 코드는 마감 때 돌던 그대로다.
"""Isolated preparation for extending existing checkout audit rows."""

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import re
from uuid import uuid4


FIELD = "checkout_evidence_v1"
SHA = re.compile(r"[a-f0-9]{64}\Z")
TURN = re.compile(r"[a-f0-9]{32}\Z")
SKU = re.compile(r"G[0-9a-f]{8}\Z", re.I)
PAYMENT_STATES = {"unpaid", "settled", "pending", "unknown"}


@dataclass(frozen=True, slots=True)
class Ingress:
    """One server-issued reference, constructed before handler or model dispatch."""

    task: str
    turn: str

    @classmethod
    def begin(cls, task):
        if not isinstance(task, str) or not task:
            raise ValueError("missing server task")
        return cls(task, uuid4().hex)

    def evidence(self):
        return {"task_sha256": sha256(self.task.encode()).hexdigest(), "turn": self.turn}


@dataclass(frozen=True, slots=True)
class UnitEvidence:
    unit: str
    sku: str
    grade: str
    price: int
    expires_at: int | None
    eligible: bool | None
    certificate_matches: bool | None
    digest: str | None = None
    prior_digest: str | None = None
    prior_payment_state: str | None = None
    issued_turn: str | None = None

    def row(self):
        if (not isinstance(self.unit, str) or not self.unit
                or not isinstance(self.sku, str) or not SKU.fullmatch(self.sku)
                or self.grade not in ("A", "B", "C") or type(self.price) is not int
                or type(self.expires_at) not in (int, type(None))
                or type(self.eligible) not in (bool, type(None))
                or type(self.certificate_matches) not in (bool, type(None))):
            return None
        if self.digest is not None and not _digest(self.digest):
            return None
        if self.issued_turn is not None and (
                not isinstance(self.issued_turn, str) or not TURN.fullmatch(self.issued_turn)):
            return None
        if self.prior_digest is not None or self.prior_payment_state is not None:
            if (not _digest(self.prior_digest) or self.prior_digest == self.digest
                    or not isinstance(self.prior_payment_state, str)
                    or self.prior_payment_state not in PAYMENT_STATES):
                return None
        return {"unit": self.unit, "sku": self.sku, "grade": self.grade, "price": self.price,
                "expires_at": self.expires_at, "eligible": self.eligible,
                "certificate_matches": self.certificate_matches, "digest": self.digest,
                "prior_digest": self.prior_digest, "prior_payment_state": self.prior_payment_state,
                "issued_turn": self.issued_turn}


def _digest(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def eligibility_fields(row, ingress, candidates):
    """Add the authenticated candidate rows already available before signing."""
    if not ingress or row.get("task") != ingress.task:
        return row
    facts = [checked for item in candidates
             if isinstance(item, UnitEvidence) and (checked := item.row()) is not None]
    return {**row, FIELD: {**ingress.evidence(), "units": facts}}


def issue_fields(row, ingress, proof):
    """Link the existing index row to its own unit, digest and trusted turn."""
    if (not ingress or not isinstance(proof, UnitEvidence)
            or not (checked := proof.row()) or not _digest(proof.digest)):
        return row
    matches = (row.get("task", ingress.task) == ingress.task and proof.issued_turn in (None, ingress.turn)
               and (row.get("unit"), row.get("item"), row.get("grade"), row.get("price"), row.get("digest"))
               == (proof.unit, proof.sku, proof.grade, proof.price, proof.digest))
    if not matches:
        return row
    checked["issued_turn"] = ingress.turn
    return {**row, FIELD: {**ingress.evidence(), "unit": checked}}


def delivery_fields(row, ingress, verified_by_digest):
    """Record proof availability without changing the original delivery verdict."""
    if not ingress or row.get("task") != ingress.task:
        return row
    supplied = verified_by_digest if isinstance(verified_by_digest, Mapping) else {}
    checked = {digest: fact for digest, proof in supplied.items()
               if isinstance(proof, UnitEvidence) and _digest(digest) and digest == proof.digest
               and (fact := proof.row()) is not None}
    delivered = row.get("digests")
    if not isinstance(delivered, list) or any(not _digest(digest) for digest in delivered):
        delivered = []
    return {**row, FIELD: {**ingress.evidence(), "units_by_digest": checked,
                           "missing_delivered_proof": [d for d in delivered if d not in checked]}}
