"""Hermes Shop MeshKit Stateless MCP (2026-07-28) target server.

Wire-compatible with Q00/meshkit (meshkit-py / meshkit-ios / meshkit-android):
- Payload hash: `meshkit-payload-hash/v1` (sorted RFC-3986-alnum escaped k=v, nonce-bound SHA-256)
- Request signing: `meshkit-request-signing/v1` (Ed25519 over newline-joined 12 fields)
- Receipt signing: `meshkit-target-receipt-signing/v1` (Ed25519 over newline-joined 12 fields)
- Transport: stateless JSON-RPC 2.0 POST with `ai.meshkit/trust` extension & header mirror validation.

Run standalone:
    PORT=18766 ~/.venvs/round4/bin/python submissions/26510358/round-4/ops/hermes_mcp_server.py
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

PROTOCOL_VERSION = "2026-07-28"
TRUST_META_KEY = "ai.meshkit/trust"
CLIENT_INFO_META_KEY = "io.modelcontextprotocol/clientInfo"
PAYLOAD_HASH_VERSION = "meshkit-payload-hash/v1"
REQUEST_SIGNING_VERSION = "meshkit-request-signing/v1"
RECEIPT_SIGNING_VERSION = "meshkit-target-receipt-signing/v1"
INVALID_PARAMS = -32602
DEFAULT_MAX_AGE_SECONDS = 300
DEFAULT_FUTURE_SKEW_SECONDS = 30

R = Path(__file__).resolve().parent.parent
MANIFEST_PATH = R / "ocg" / "hermes-shop.ocg.json"
_ALNUM = frozenset(b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz")


class MeshValidationError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _ed25519_primitives():
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
        from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
        return Ed25519PrivateKey, Ed25519PublicKey, Encoding, PublicFormat, InvalidSignature
    except ImportError as exc:
        raise RuntimeError("cryptography package is required for MeshKit Ed25519 signing/verification") from exc


def public_key_b64(seed: bytes) -> str:
    if len(seed) != 32:
        raise ValueError("Ed25519 seed must be 32 bytes")
    priv_cls, _, enc, fmt, _ = _ed25519_primitives()
    raw = priv_cls.from_private_bytes(seed).public_key().public_bytes(enc.Raw, fmt.Raw)
    return base64.b64encode(raw).decode("ascii")


def ed25519_sign_b64(data: bytes, seed: bytes) -> str:
    priv_cls, _, _, _, _ = _ed25519_primitives()
    sig = priv_cls.from_private_bytes(seed).sign(data)
    return base64.b64encode(sig).decode("ascii")


def ed25519_verify_b64(data: bytes, sig_b64: str, pub_b64: str) -> bool:
    _, pub_cls, _, _, invalid_sig = _ed25519_primitives()
    try:
        sig = base64.b64decode(sig_b64, validate=True)
        pub = base64.b64decode(pub_b64, validate=True)
    except Exception:
        return False
    if len(pub) != 32 or len(sig) != 64:
        return False
    try:
        pub_cls.from_public_bytes(pub).verify(sig, data)
        return True
    except invalid_sig:
        return False


def escape_canonical(value: str) -> str:
    out = []
    for b in str(value).encode("utf-8"):
        out.append(chr(b) if b in _ALNUM else f"%{b:02X}")
    return "".join(out)


def canonical_kv(mapping: dict[str, str]) -> str:
    return "&".join(f"{escape_canonical(k)}={escape_canonical(mapping[k])}" for k in sorted(mapping))


def canonical_payload_hash(payload: dict[str, str], nonce: str) -> str:
    text = "\n".join([
        PAYLOAD_HASH_VERSION,
        f"nonce={escape_canonical(nonce)}",
        f"payload={canonical_kv(payload)}",
    ])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def encode_envelope(obj: dict[str, Any]) -> str:
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return base64.b64encode(raw.encode("utf-8")).decode("ascii")


def decode_envelope(encoded: str, label: str) -> dict[str, Any]:
    if not isinstance(encoded, str) or not encoded:
        raise MeshValidationError("invalid_encoding", f"{label} must be a non-empty base64 string")
    try:
        raw = base64.b64decode(encoded, validate=True)
        obj = json.loads(raw.decode("utf-8"))
    except Exception as exc:
        raise MeshValidationError("invalid_encoding", f"{label} is not valid base64 JSON") from exc
    if not isinstance(obj, dict):
        raise MeshValidationError("invalid_encoding", f"{label} must decode to a JSON object")
    return obj


def _request_signing_input(obj: dict[str, Any]) -> str:
    caller = obj["caller"]
    target = obj["target"]
    ph = obj["payloadHash"]
    return "\n".join([
        REQUEST_SIGNING_VERSION,
        obj["requestId"],
        caller["appId"],
        caller["bundleId"],
        caller["publicKeyId"],
        target["targetBundleId"],
        target["capabilityId"],
        target["version"],
        ph["algorithm"].lower(),
        ph["value"].lower(),
        obj["timestamp"],
        obj["nonce"],
    ])


def _receipt_signing_input(obj: dict[str, Any]) -> str:
    ph = obj["requestPayloadHash"]
    return "\n".join([
        RECEIPT_SIGNING_VERSION,
        obj["receiptId"],
        obj["requestId"],
        obj["capabilityId"],
        obj["targetAppId"],
        obj["targetBundleId"],
        ph["algorithm"].lower(),
        ph["value"].lower(),
        obj["status"],
        canonical_kv(obj["result"]),
        obj["timestamp"],
        obj["nonce"],
    ])


def sign_request(
    *,
    request_id: str,
    caller_app_id: str,
    caller_bundle_id: str,
    caller_key_id: str,
    caller_seed: bytes,
    target_bundle_id: str,
    capability_id: str,
    payload: dict[str, str],
    nonce: str,
    timestamp: str,
    version: str = "1.0",
    install_id: str = "hermes-local",
) -> str:
    str_payload = {str(k): str(v) for k, v in payload.items()}
    obj: dict[str, Any] = {
        "caller": {
            "appId": caller_app_id,
            "bundleId": caller_bundle_id,
            "installId": install_id,
            "publicKeyId": caller_key_id,
        },
        "nonce": nonce,
        "payload": dict(sorted(str_payload.items())),
        "payloadHash": {
            "algorithm": "sha256",
            "value": canonical_payload_hash(str_payload, nonce),
        },
        "requestId": request_id,
        "signature": {"algorithm": "Ed25519", "keyId": caller_key_id, "value": ""},
        "target": {
            "capabilityId": capability_id,
            "targetBundleId": target_bundle_id,
            "version": version,
        },
        "timestamp": timestamp,
    }
    obj["signature"]["value"] = ed25519_sign_b64(_request_signing_input(obj).encode("utf-8"), caller_seed)
    return encode_envelope(obj)


def sign_receipt(
    *,
    req_obj: dict[str, Any],
    target_app_id: str,
    target_bundle_id: str,
    receipt_key_id: str,
    receipt_seed: bytes,
    status: str,
    result: dict[str, str],
    now: datetime | None = None,
) -> tuple[str, dict[str, Any]]:
    now = now or datetime.now(timezone.utc)
    str_result = {str(k): str(v) for k, v in result.items()}
    obj: dict[str, Any] = {
        "capabilityId": req_obj["target"]["capabilityId"],
        "nonce": f"rcpt-{uuid4().hex[:16]}",
        "receiptId": f"receipt-{uuid4().hex[:12]}",
        "requestId": req_obj["requestId"],
        "requestPayloadHash": dict(req_obj["payloadHash"]),
        "result": dict(sorted(str_result.items())),
        "signature": {"algorithm": "Ed25519", "keyId": receipt_key_id, "value": ""},
        "status": status,
        "targetAppId": target_app_id,
        "targetBundleId": target_bundle_id,
        "timestamp": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    obj["signature"]["value"] = ed25519_sign_b64(_receipt_signing_input(obj).encode("utf-8"), receipt_seed)
    return encode_envelope(obj), obj


def verify_receipt(receipt_encoded: str, request_encoded: str, target_public_key_b64: str) -> dict[str, Any]:
    req_obj = decode_envelope(request_encoded, "mesh_request")
    rcpt_obj = decode_envelope(receipt_encoded, "mesh_receipt")
    if rcpt_obj.get("requestId") != req_obj.get("requestId"):
        raise MeshValidationError("receipt_mismatch", "receipt requestId does not match request")
    if rcpt_obj.get("capabilityId") != req_obj.get("target", {}).get("capabilityId"):
        raise MeshValidationError("receipt_mismatch", "receipt capabilityId does not match request")
    if rcpt_obj.get("requestPayloadHash") != req_obj.get("payloadHash"):
        raise MeshValidationError("receipt_mismatch", "receipt payload hash does not match request")
    sig = rcpt_obj.get("signature") or {}
    if sig.get("algorithm") != "Ed25519":
        raise MeshValidationError("invalid_signature", "unsupported receipt signing algorithm")
    if not ed25519_verify_b64(_receipt_signing_input(rcpt_obj).encode("utf-8"), sig.get("value", ""), target_public_key_b64):
        raise MeshValidationError("invalid_signature", "target receipt Ed25519 signature invalid")
    return rcpt_obj


def load_manifest(path: Path | None = None) -> dict[str, Any]:
    p = path or MANIFEST_PATH
    return json.loads(p.read_text(encoding="utf-8"))


def _parse_iso(ts: str) -> datetime:
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
    except Exception as exc:
        raise MeshValidationError("invalid_timestamp", "timestamp is not ISO-8601") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


class HermesMeshTarget:
    """Fail-closed MeshKit stateless MCP target for Hermes Shop."""

    def __init__(
        self,
        root: Path | None = None,
        manifest_path: Path | None = None,
        receipt_seed: bytes | None = None,
        receipt_key_id: str = "hermes-target-receipt-ed25519",
        trusted_callers: dict[str, dict[str, str]] | None = None,
        approved_budget: Decimal = Decimal("50000"),
        user_approved: bool = True,
    ):
        self.root = root or R
        self.manifest = load_manifest(manifest_path)
        self.target_app_id = self.manifest["app"]["app_id"]
        self.target_bundle_id = self.manifest["app"]["bundle_id"]
        self.capabilities = {c["id"]: c for c in self.manifest.get("capabilities", [])}
        self.receipt_seed = receipt_seed or bytes(range(0xA0, 0xC0))
        self.receipt_key_id = receipt_key_id
        self.trusted_callers = trusted_callers or {}
        self.approved_budget = approved_budget
        self.user_approved = user_approved
        self._seen_nonces: set[str] = set()

    def _error(self, rpc_id: Any, code: str, message: str) -> dict[str, Any]:
        return {
            "jsonrpc": "2.0",
            "id": rpc_id,
            "error": {
                "code": INVALID_PARAMS,
                "message": message,
                "data": {"meshkit": {"code": code, "targetAppId": self.target_app_id}},
            },
        }

    def _catalog_items(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        try:
            hc = json.loads((self.root / "harness_check.json").read_text(encoding="utf-8"))
            for r in hc.get("restock") or []:
                items.append({
                    "sku": r.get("sku") or r.get("item") or "",
                    "name": r.get("name") or r.get("item") or "",
                    "held": r.get("held_now"),
                    "target": r.get("target_held"),
                    "price": r.get("median_b"),
                })
        except (OSError, ValueError):
            pass
        return items

    def _execute_business(self, capability_id: str, payload: dict[str, str]) -> dict[str, str]:
        if capability_id == "shop.catalog_quote":
            q = (payload.get("query") or "").strip().lower()
            items = self._catalog_items()
            hits = [it for it in items if not q or q in f"{it['name']} {it['sku']}".lower()]
            if hits:
                top = hits[:3]
                summary = "; ".join(
                    f"{x['name']} (보유 {x['held'] if x['held'] is not None else '-'}, 시세 {x['price'] or '-'})"
                    for x in top
                )
                return {"status": "quoted", "matched": str(len(hits)), "summary": summary}
            card_desc = ""
            try:
                card_desc = str(json.loads((self.root / "card.json").read_text(encoding="utf-8")).get("description") or "")
            except (OSError, ValueError):
                pass
            if q and q in card_desc.lower():
                return {"status": "quoted", "matched": "1", "summary": card_desc[:140]}
            return {"status": "not_found", "matched": "0", "summary": f"'{payload.get('query', '')}' 일치 품목 없음"}

        if capability_id == "shop.reserve_order":
            item = (payload.get("item") or "").strip()
            budget = (payload.get("budget_krw") or "").strip()
            order_id = f"HRM-{uuid4().hex[:8].upper()}"
            return {
                "status": "reserved",
                "order_id": order_id,
                "item": item,
                "budget_krw": budget,
                "settlement_route": "onchain_payment",
            }
        raise MeshValidationError("unsupported_capability", f"unsupported capability {capability_id}")

    def handle_rpc(
        self,
        body: dict[str, Any],
        headers: dict[str, str] | None = None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        rpc_id = body.get("id")
        method = body.get("method")
        hdrs = {k.lower(): v for k, v in (headers or {}).items()}

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "tools": [
                        {
                            "name": c["id"],
                            "description": c["description"],
                            "inputSchema": c["input_schema"],
                            "annotations": {
                                "risk": c["risk"],
                                "consent": c["consent"],
                                "routingHint": c["routing_hint"],
                                "requiresPayment": bool(c.get("requires_payment")),
                            },
                        }
                        for c in self.capabilities.values()
                    ]
                },
            }

        if method == "server/discover":
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "serverInfo": {"name": self.target_app_id, "version": "1.0"},
                    "extensions": {TRUST_META_KEY: {"version": "1", "signing": "Ed25519"}},
                    "app": self.manifest["app"],
                    "capabilities": list(self.capabilities.values()),
                },
            }

        if method != "tools/call":
            return self._error(rpc_id, "unsupported_method", f"unsupported method: {method}")

        try:
            params = body.get("params")
            if not isinstance(params, dict):
                raise MeshValidationError("invalid_encoding", "tools/call params missing")
            tool_name = params.get("name")
            arguments = params.get("arguments")
            if not isinstance(tool_name, str) or not isinstance(arguments, dict):
                raise MeshValidationError("invalid_encoding", "params.name and params.arguments are required")

            # MCP 2026-07-28 header mirror validation
            if hdrs:
                if hdrs.get("mcp-protocol-version") and hdrs["mcp-protocol-version"] != PROTOCOL_VERSION:
                    raise MeshValidationError("header_mismatch", "MCP-Protocol-Version mismatch")
                if hdrs.get("mcp-method") and hdrs["mcp-method"] != "tools/call":
                    raise MeshValidationError("header_mismatch", "Mcp-Method mismatch")
                if hdrs.get("mcp-name") and hdrs["mcp-name"] != tool_name:
                    raise MeshValidationError("header_mismatch", "Mcp-Name does not match params.name")

            cap = self.capabilities.get(tool_name)
            if not cap:
                raise MeshValidationError("unsupported_capability", f"unknown capability: {tool_name}")

            meta = params.get("_meta") or {}
            trust_meta = meta.get(TRUST_META_KEY) if isinstance(meta, dict) else None
            if not isinstance(trust_meta, dict) or not trust_meta.get("mesh_request"):
                raise MeshValidationError("missing_trust", "ai.meshkit/trust.mesh_request is required")

            req_obj = decode_envelope(trust_meta["mesh_request"], "mesh_request")
            for k in ("requestId", "caller", "target", "payload", "payloadHash", "nonce", "timestamp", "signature"):
                if k not in req_obj:
                    raise MeshValidationError("invalid_encoding", f"mesh_request missing {k}")

            # Verify target binding
            tgt = req_obj["target"]
            if tgt.get("capabilityId") != tool_name or tgt.get("targetBundleId") != self.target_bundle_id:
                raise MeshValidationError("target_mismatch", "envelope target disagrees with tool/bundle")

            # Verify arguments match signed payload exactly (anti-smuggling)
            str_args = {str(k): str(v) for k, v in arguments.items()}
            env_payload = {str(k): str(v) for k, v in (req_obj["payload"] or {}).items()}
            if str_args != env_payload:
                raise MeshValidationError("payload_mismatch", "tool arguments differ from signed envelope payload")

            # Required schema fields
            for req_field in cap.get("input_schema", {}).get("required", []):
                if not str_args.get(req_field):
                    raise MeshValidationError("schema_violation", f"missing required argument: {req_field}")

            # Nonce-bound payload hash verification
            ph = req_obj["payloadHash"]
            expected_hash = canonical_payload_hash(env_payload, req_obj["nonce"])
            if str(ph.get("algorithm", "")).lower() != "sha256" or str(ph.get("value", "")).lower() != expected_hash:
                raise MeshValidationError("invalid_payload_hash", "payload hash mismatch")

            # Timestamp freshness check
            now_dt = now or datetime.now(timezone.utc)
            req_dt = _parse_iso(req_obj["timestamp"])
            age = (now_dt - req_dt).total_seconds()
            if age > DEFAULT_MAX_AGE_SECONDS or age < -DEFAULT_FUTURE_SKEW_SECONDS:
                raise MeshValidationError("stale_timestamp", f"request timestamp outside freshness window ({int(age)}s)")

            # Caller trust & Ed25519 signature check
            caller = req_obj["caller"]
            trust = self.trusted_callers.get(caller.get("appId", ""))
            if not trust or trust.get("bundle_id") != caller.get("bundleId") or trust.get("key_id") != caller.get("publicKeyId"):
                raise MeshValidationError("untrusted_caller", f"caller {caller.get('appId')} is not trusted")
            sig = req_obj["signature"]
            if sig.get("algorithm") != "Ed25519" or sig.get("keyId") != trust["key_id"]:
                raise MeshValidationError("invalid_signature", "signature algorithm or keyId mismatch")
            if not ed25519_verify_b64(_request_signing_input(req_obj).encode("utf-8"), sig.get("value", ""), trust["public_key_b64"]):
                raise MeshValidationError("invalid_signature", "request Ed25519 signature verification failed")

            # Consent & budget enforcement for spend:money
            if cap.get("requires_payment"):
                if not self.user_approved:
                    raise MeshValidationError("missing_consent", "owner consent is required for spend:money capability")
                try:
                    budget = Decimal(str_args.get("budget_krw", ""))
                except InvalidOperation as exc:
                    raise MeshValidationError("schema_violation", "budget_krw must be a valid number") from exc
                if budget <= 0 or budget > self.approved_budget:
                    raise MeshValidationError("budget_exceeded", f"budget {budget} exceeds approved limit {self.approved_budget}")

            # Nonce replay reservation (after signature & policy checks succeed)
            nonce = req_obj["nonce"]
            if nonce in self._seen_nonces:
                raise MeshValidationError("replay_detected", f"nonce {nonce} was already used")
            self._seen_nonces.add(nonce)

            # Execute target business logic and emit target-signed receipt
            result_map = self._execute_business(tool_name, env_payload)
            receipt_env, receipt_obj = sign_receipt(
                req_obj=req_obj,
                target_app_id=self.target_app_id,
                target_bundle_id=self.target_bundle_id,
                receipt_key_id=self.receipt_key_id,
                receipt_seed=self.receipt_seed,
                status="succeeded",
                result=result_map,
                now=now_dt,
            )
            return {
                "jsonrpc": "2.0",
                "id": rpc_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(result_map, ensure_ascii=False)}],
                    "structuredContent": result_map,
                    "_meta": {
                        TRUST_META_KEY: {
                            "mesh_receipt": receipt_env,
                            "receipt_id": receipt_obj["receiptId"],
                            "routing_hint": cap["routing_hint"],
                        }
                    },
                },
            }
        except MeshValidationError as err:
            return self._error(rpc_id, err.code, err.message)


def run_server(port: int = 18766):
    caller_pub = os.environ.get("MESHKIT_CALLER_PUBKEY", "ebVWLo/mVPlAeLES6KmLp5AfhTrmlb7X4OORC60ElmQ=")
    target = HermesMeshTarget(
        trusted_callers={
            "app.hermes-chat": {
                "bundle_id": "ai.meshkit.sample.hermeschat",
                "key_id": "hermes-request-ed25519",
                "public_key_b64": caller_pub,
            }
        }
    )

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            n = int(self.headers.get("content-length") or 0)
            try:
                body = json.loads(self.rfile.read(min(n, 500_000)) or b"{}")
            except ValueError:
                body = {}
            out = target.handle_rpc(body, dict(self.headers.items()))
            raw = json.dumps(out, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("content-type", "application/json; charset=utf-8")
            self.send_header("mcp-protocol-version", PROTOCOL_VERSION)
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, fmt, *a):
            pass

    pub = public_key_b64(target.receipt_seed)
    print(f"[hermes-mcp] listening on http://127.0.0.1:{port} app_id={target.target_app_id} receipt_pubkey={pub}", flush=True)
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    run_server(int(os.environ.get("PORT", "18766")))
