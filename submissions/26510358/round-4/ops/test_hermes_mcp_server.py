"""Unit tests for ops/hermes_mcp_server.py (MeshKit MCP 2026-07-28 + Ed25519 trust layer)."""
import base64
import json
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import hermes_mcp_server as m  # noqa: E402


def make_target(tmp: Path):
    (tmp / "card.json").write_text(json.dumps({
        "name": "Hermes Shop",
        "description": "계란 30구 6800원, 현미 2kg 9500원, 두부 2200원 판매 중",
    }, ensure_ascii=False), encoding="utf-8")
    (tmp / "harness_check.json").write_text(json.dumps({
        "restock": [
            {"sku": "egg-30", "name": "계란 30구", "held_now": 12, "target_held": 15, "median_b": 6800},
            {"sku": "rice-2kg", "name": "현미 2kg", "held_now": 4, "target_held": 8, "median_b": 9500},
        ]
    }, ensure_ascii=False), encoding="utf-8")
    caller_seed = bytes(range(1, 33))
    target_seed = bytes(range(0xA0, 0xC0))
    caller_pub = m.public_key_b64(caller_seed)
    target = m.HermesMeshTarget(
        root=tmp,
        receipt_seed=target_seed,
        trusted_callers={
            "app.hermes-chat": {
                "bundle_id": "shop.hermes-market.caller",
                "key_id": "hermes-request-ed25519",
                "public_key_b64": caller_pub,
            }
        },
        approved_budget=Decimal("10000"),
    )
    return target, caller_seed, target_seed


def call_body(target, caller_seed, capability_id, payload, *, nonce="nonce-1", ts=None,
              caller_app="app.hermes-chat", key_id="hermes-request-ed25519",
              tamper_args=None, tamper_sig=False, drop_trust=False):
    now = ts or datetime.now(timezone.utc)
    ts_str = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    req_env = m.sign_request(
        request_id="req-001",
        caller_app_id=caller_app,
        caller_bundle_id="shop.hermes-market.caller",
        caller_key_id=key_id,
        caller_seed=caller_seed,
        target_bundle_id=target.target_bundle_id,
        capability_id=capability_id,
        payload=payload,
        nonce=nonce,
        timestamp=ts_str,
    )
    if tamper_sig:
        raw = json.loads(base64.b64decode(req_env).decode("utf-8"))
        raw["signature"]["value"] = base64.b64encode(b"\x00" * 64).decode("ascii")
        req_env = base64.b64encode(json.dumps(raw, sort_keys=True, separators=(",", ":")).encode("utf-8")).decode("ascii")
    meta = {"io.modelcontextprotocol/clientInfo": {"name": caller_app, "version": "1.0"}}
    if not drop_trust:
        meta[m.TRUST_META_KEY] = {"mesh_request": req_env}
    body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": capability_id,
            "arguments": tamper_args if tamper_args is not None else dict(payload),
            "_meta": meta,
        },
    }
    headers = {
        "MCP-Protocol-Version": m.PROTOCOL_VERSION,
        "Mcp-Method": "tools/call",
        "Mcp-Name": capability_id,
    }
    return body, headers, req_env


def run_all():
    tmp = Path(tempfile.mkdtemp(prefix="hermes-mcp-"))
    target, caller_seed, target_seed = make_target(tmp)
    target_pub = m.public_key_b64(target_seed)

    # 1. Manifest + tools/list + server/discover
    manifest = m.load_manifest()
    assert manifest["app"]["app_id"] == "app.hermes-shop"
    assert [c["id"] for c in manifest["capabilities"]] == ["shop.catalog_quote", "shop.reserve_order"]

    r_list = target.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}, {})
    assert len(r_list["result"]["tools"]) == 2
    r_disc = target.handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "server/discover", "params": {}}, {})
    assert r_disc["result"]["protocolVersion"] == m.PROTOCOL_VERSION

    # 2. Valid off-chain read_only call + receipt signature verification
    body, headers, req_env = call_body(target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-quote-1")
    res = target.handle_rpc(body, headers)
    assert "result" in res, res
    receipt_env = res["result"]["_meta"][m.TRUST_META_KEY]["mesh_receipt"]
    receipt = m.verify_receipt(receipt_env, req_env, target_pub)
    assert receipt["status"] == "succeeded"
    assert "계란 30구" in receipt["result"]["summary"]

    # 3. Valid on-chain spend:money call within budget + receipt verification
    body, headers, req_env = call_body(
        target, caller_seed, "shop.reserve_order", {"item": "계란 30구", "budget_krw": "7000"}, nonce="n-buy-1"
    )
    res = target.handle_rpc(body, headers)
    assert "result" in res, res
    receipt_env = res["result"]["_meta"][m.TRUST_META_KEY]["mesh_receipt"]
    receipt = m.verify_receipt(receipt_env, req_env, target_pub)
    assert receipt["result"]["settlement_route"] == "onchain_payment"
    assert receipt["result"]["order_id"].startswith("HRM-")

    # 4. Fail-closed checks
    # 4a. Replay nonce
    res_replay = target.handle_rpc(body, headers)
    assert res_replay["error"]["code"] == -32602
    assert res_replay["error"]["data"]["meshkit"]["code"] == "replay_detected", res_replay

    # 4b. Budget exceeded
    b_over, h_over, _ = call_body(
        target, caller_seed, "shop.reserve_order", {"item": "현미 2kg", "budget_krw": "25000"}, nonce="n-over-1"
    )
    r_over = target.handle_rpc(b_over, h_over)
    assert r_over["error"]["data"]["meshkit"]["code"] == "budget_exceeded", r_over

    # 4c. Tampered arguments (smuggling past signature)
    b_tamp, h_tamp, _ = call_body(
        target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-tamp-1", tamper_args={"query": "현미"}
    )
    r_tamp = target.handle_rpc(b_tamp, h_tamp)
    assert r_tamp["error"]["data"]["meshkit"]["code"] == "payload_mismatch", r_tamp

    # 4d. Invalid Ed25519 signature
    b_sig, h_sig, _ = call_body(
        target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-sig-1", tamper_sig=True
    )
    r_sig = target.handle_rpc(b_sig, h_sig)
    assert r_sig["error"]["data"]["meshkit"]["code"] == "invalid_signature", r_sig

    # 4e. Stale timestamp (> 5 min old)
    old_ts = datetime.now(timezone.utc) - timedelta(minutes=10)
    b_old, h_old, _ = call_body(
        target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-old-1", ts=old_ts
    )
    r_old = target.handle_rpc(b_old, h_old)
    assert r_old["error"]["data"]["meshkit"]["code"] == "stale_timestamp", r_old

    # 4f. Missing trust metadata
    b_notrust, h_notrust, _ = call_body(
        target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-notrust-1", drop_trust=True
    )
    r_notrust = target.handle_rpc(b_notrust, h_notrust)
    assert r_notrust["error"]["data"]["meshkit"]["code"] == "missing_trust", r_notrust

    # 4g. Header mismatch (MCP 2026-07-28 mirror validation)
    b_hdr, h_hdr, _ = call_body(target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-hdr-1")
    h_hdr["Mcp-Name"] = "shop.reserve_order"
    r_hdr = target.handle_rpc(b_hdr, h_hdr)
    assert r_hdr["error"]["data"]["meshkit"]["code"] == "header_mismatch", r_hdr

    # 4h. Imposter caller
    b_imp, h_imp, _ = call_body(
        target, caller_seed, "shop.catalog_quote", {"query": "계란"}, nonce="n-imp-1", caller_app="app.evil"
    )
    r_imp = target.handle_rpc(b_imp, h_imp)
    assert r_imp["error"]["data"]["meshkit"]["code"] == "untrusted_caller", r_imp

    # 4i. Missing user consent on spend:money
    target.user_approved = False
    b_noconsent, h_noconsent, _ = call_body(
        target, caller_seed, "shop.reserve_order", {"item": "계란 30구", "budget_krw": "5000"}, nonce="n-noconsent-1"
    )
    r_noconsent = target.handle_rpc(b_noconsent, h_noconsent)
    assert r_noconsent["error"]["data"]["meshkit"]["code"] == "missing_consent", r_noconsent

    print("hermes_mcp_server ok (all 12 trust & wire checks passed)")


if __name__ == "__main__":
    run_all()
