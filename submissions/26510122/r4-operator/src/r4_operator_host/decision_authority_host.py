"""Seal model decisions for the signer-only executor without exposing HOST keys."""
from copy import deepcopy
import json
from pathlib import Path
import secrets
from time import time

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from service_recovery_host import HASH, canonical, protected

DOMAIN = "outseop-r4.conditional-checkout.v8"


class DecisionAuthority:
    def __init__(self, root, *, clock=time):
        self.root, self.clock = Path(root), clock

    def seal(self, args, *, observed_at, valid_until):
        now = self.clock()
        if not observed_at <= now < valid_until:
            raise ValueError("decision evidence expired")
        policy = json.loads(protected(self.root / "codex-r4/service-recovery-policy.json", 4096))
        if (policy.get("schema") != "r4-service-recovery-policy-v1"
                or not isinstance(policy.get("verify_key"), str) or not HASH.fullmatch(policy["verify_key"])):
            raise ValueError("decision authority unavailable")
        seed = protected(self.root / ".kit/service-recovery-signing.key", 32)
        if len(seed) != 32:
            raise ValueError("decision authority unavailable")
        key = Ed25519PrivateKey.from_private_bytes(seed)
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        if public != policy["verify_key"]:
            raise ValueError("decision authority mismatch")
        result = deepcopy(args)
        result["authority"] = {"request_ref": secrets.token_hex(32), "at": now,
                               "valid_until": min(valid_until, now + 30)}
        result["authority"]["signature"] = key.sign(canonical([DOMAIN, result])).hex()
        return result
