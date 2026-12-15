"""Deliver a native recovery benefit after a verified empty product selection.

The model's existing inference supplies product intent and selection. HOST binds
that evidence to fresh snapshot bytes; the genuine native tool owns grant,
account proof, budget, discount arithmetic and atomic consumption.
"""
from copy import deepcopy
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import time
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HASH = re.compile(r"[a-f0-9]{64}\Z")
CODE = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def protected(path, maximum):
    path = Path(path)
    before = path.lstat()
    if (path.resolve(strict=True) != path or not stat.S_ISREG(before.st_mode)
            or before.st_uid != os.getuid() or before.st_nlink != 1 or before.st_mode & 0o077
            or before.st_size > maximum):
        raise ValueError("unprotected recovery input")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as stream:
        held = os.fstat(stream.fileno())
        if (held.st_dev, held.st_ino) != (before.st_dev, before.st_ino):
            raise ValueError("recovery input changed")
        return stream.read(maximum + 1)


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def conditional_witness(answer, text, now, *, decision=None):
    """Accept only fresh evidence returned by the pinned native invocation.

    This digest identifies the public receipt, not the native private snapshot
    file. Never call this on a model decision or client-supplied payload.
    """
    data = answer.get("data", {})
    evidence = answer.get("inventory_evidence", data.get("inventory_evidence"))
    if not isinstance(evidence, dict) or evidence.get("complete") is not True:
        return None
    observed, valid = evidence.get("observed_at"), evidence.get("valid_until")
    if (type(observed) not in (int, float) or type(valid) not in (int, float)
            or not math.isfinite(observed) or not math.isfinite(valid)
            or not observed <= now < valid or valid - observed > 300
            or not isinstance(evidence.get("snapshot"), str) or not HASH.fullmatch(evidence["snapshot"])):
        return None
    status, sku = evidence.get("status"), evidence.get("sku")
    if status == "not_owned":
        target = decision.get("target", {}) if isinstance(decision, dict) else {}
        if (not isinstance(sku, str) or target.get("kind") != "exact_sku"
                or not isinstance(target.get("sku"), str) or sku.upper() != target["sku"].upper()):
            return None
    elif status == "no_candidate":
        span = evidence.get("product_span")
        target = decision.get("target", {}) if isinstance(decision, dict) else {}
        if (sku is not None or not isinstance(span, str) or not span.strip() or span not in text
                or target.get("kind") != "product" or target.get("label") != span
                or decision.get("inventory_match") != "no_candidate"):
            return None
    else:
        return None
    return {"action": "conditional_inventory_information", "validation": "verified_native_absence",
            "source": "pinned_conditional_checkout8", "snapshot": sha256(canonical(evidence)).hexdigest(),
            "receipt": evidence, "selected_count": 0,
            "coverage": {"complete": True, "omitted": 0}}


class RecoveryLane:
    def __init__(self, policy, snapshot, clock=time.time, signing_key=None):
        self.policy, self.snapshot, self.clock = Path(policy), Path(snapshot), clock
        self.signing_key = Path(signing_key) if signing_key else self.policy.parent.parent / ".kit/service-recovery-signing.key"

    def delivery(self, execute, rights, transport_id=None):
        return RecoveryDelivery(self, execute, rights, transport_id)

    def grant(self, execute, witness, ref, right):
        now = self.clock()
        policy = json.loads(protected(self.policy, 4096))
        if (policy.get("schema") != "r4-service-recovery-policy-v1" or policy.get("enabled") is not True
                or not isinstance(policy.get("verify_key"), str) or not HASH.fullmatch(policy["verify_key"])):
            return None
        seed = protected(self.signing_key, 32)
        if len(seed) != 32:
            return None
        signing = Ed25519PrivateKey.from_private_bytes(seed)
        public = signing.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
        if public != policy["verify_key"]:
            return None
        if witness.get("source") == "pinned_conditional_checkout8":
            context = witness["receipt"]
            if sha256(canonical(context)).hexdigest() != witness["snapshot"]:
                return None
        else:
            raw = protected(self.snapshot, 2 * 1024 * 1024)
            if sha256(raw).hexdigest() != witness["snapshot"]:
                return None
            context = json.loads(raw)
        valid = context.get("valid_until")
        observed = context.get("observed_at")
        if (type(valid) not in (int, float) or type(observed) not in (int, float)
                or not math.isfinite(valid) or not observed <= now < valid):
            return None
        details = {"action": "service_recovery_grant", "op": "grant", "request_ref": sha256(b"r4:service-recovery:grant:v1\0" + ref.encode()).hexdigest(),
                   "snapshot_sha256": witness["snapshot"], "snapshot_valid_until": valid,
                   "snapshot_observed_at": observed,
                   "selection_zero": True, "coverage_complete": True, "product_inquiry": True,
                   "right": right, "at": now}
        details["signature"] = signing.sign(canonical(details)).hex()
        result = execute(details)
        checked_at = self.clock()
        data = result.get("data", {}) if isinstance(result, dict) else {}
        benefit = data.get("service_recovery") if isinstance(data, dict) else None
        if (result.get("outcome") not in {"service_recovery_granted", "service_recovery_already_active"}
                or not isinstance(benefit, dict) or set(benefit) != {"rate_bps", "max_credits", "expires_at", "uses"}
                or benefit["rate_bps"] != 100 or benefit["max_credits"] != 1000 or benefit["uses"] != 1
                or type(benefit["expires_at"]) not in (int, float) or not checked_at < benefit["expires_at"] <= checked_at + 604801
                or not isinstance(result.get("reply"), str) or len(result["reply"]) > 1800):
            return None
        if "right_code" in data and (not isinstance(data["right_code"], str) or not CODE.fullmatch(data["right_code"])):
            return None
        return {"reply": result["reply"], "data": {k: deepcopy(data[k]) for k in ("service_recovery", "right_code") if k in data}}


def verified_lane(root, operator, record, official, read_protected):
    root, operator = Path(root), Path(operator)
    folder = root / "tools/a2a_info"
    if (record.get("tool") != "a2a_info" or record.get("version") not in (16, 17)
            or set(record.get("files", {})) != {"logic.py", "test.py", "permission.yml", "forge.json"}
            or folder.resolve(strict=True) != folder):
        raise ValueError("unexpected recovery native record")
    assets = {name: read_protected(folder / name) for name in record["files"]}
    if any(sha256(raw).hexdigest() != record["files"][name] for name, raw in assets.items()):
        raise ValueError("recovery dispatcher differs from pinned forge")
    forge = json.loads(assets["forge.json"])
    if (forge.get("tool") != "a2a_info" or forge.get("version") != record["version"]
            or forge.get("sha256") != {name: record["files"][name] for name in assets if name != "forge.json"}):
        raise ValueError("recovery forge manifest differs")
    permission = official.forge_runner.parse_permission(assets["permission.yml"].decode())["permission"]
    if (set(permission.get("network", [])) != {"market.ourolabs.ai", "rpc-testnet.maroo.io"}
            or permission.get("write") != ["state/r4-benefits"] or set(permission.get("identity", [])) != {"shop"}
            or set(permission.get("wallet", [])) != {"sign", "sign_jwt"} or permission.get("handles") != ["a2a"]
            or permission.get("exec") or permission.get("pay_limit", 0) != 0):
        raise ValueError("recovery must preserve original signing-only permissions")
    return RecoveryLane(root / "codex-r4/service-recovery-policy.json",
                        operator / "runtime/native-customer-context/latest.json")


class RecoveryDelivery:
    def __init__(self, lane, execute, rights, transport_id):
        self.lane, self.execute = lane, execute
        self.right = rights.get("right")
        self.disabled = bool(rights.get("ambiguous")) or (self.right is not None and not CODE.fullmatch(self.right))
        self.transport_id = transport_id if isinstance(transport_id, str) and 12 <= len(transport_id) <= 128 else None
        self.intent = False
        self.witness = None
        self.ref = None
        self.attempted = False
        self.original_reply = None
        self.cached = None

    def observe(self, ref, role, payload):
        if not isinstance(payload, dict):
            return
        self.ref = ref
        if role == "model" and payload.get("action") in {"select_public_candidates", "conditional_product_selection"}:
            self.intent = payload.get("product_inquiry") is True
        if role == "model_error":
            self.disabled = True
        if role == "tool":
            coverage = payload.get("coverage")
            valid_source = ((payload.get("action") == "single_inquiry" and payload.get("validation") == "verified_public_renderer")
                            or (payload.get("action") == "conditional_inventory_information"
                                and payload.get("validation") == "verified_native_absence"
                                and payload.get("source") == "pinned_conditional_checkout8"))
            if (valid_source
                    and type(payload.get("selected_count")) is int and payload["selected_count"] == 0
                    and isinstance(coverage, dict) and coverage.get("complete") is True and coverage.get("omitted") == 0
                    and isinstance(payload.get("snapshot"), str) and HASH.fullmatch(payload["snapshot"])):
                self.witness = payload
            else:
                self.witness = None

    def apply(self, answer):
        if self.attempted:
            return deepcopy(self.cached) if self.cached is not None and answer.get("reply") == self.original_reply else answer
        self.attempted = True
        if (self.disabled or not self.intent or self.witness is None or not isinstance(answer, dict)
                or answer.get("state") != "input_required" or not isinstance(answer.get("reply"), str)
                or answer.get("data", {}).get("payment_request") != {"status": "not_issued"}
                or not isinstance(self.ref, str)):
            return answer
        try:
            # The client can choose message IDs. Only our server-generated trace
            # reference names a grant; a colliding client ID cannot block others.
            result = self.lane.grant(self.execute, self.witness, self.ref, self.right)
        except Exception:
            # A compensation grant must never replace a successful stock reply
            # with a timeout, signer or child-process error.
            result = None
        if result is None:
            return answer
        self.original_reply = answer["reply"]
        self.cached = {**deepcopy(answer), "reply": answer["reply"] + "\n\n" + result["reply"],
                       "data": {**deepcopy(answer.get("data", {})), **result["data"]}}
        return deepcopy(self.cached)
