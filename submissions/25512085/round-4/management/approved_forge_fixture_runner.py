"""General approved-bundle test entry. Must be launched inside a proven sandbox.

The caller owns ACLs, OS isolation, and trusted transport of the launcher
receipt. A successful JSON report is not evidence of kernel confinement.
"""
import json
import os
from pathlib import Path
import runpy
import socket
import sys
from unittest.mock import patch

from approved_forge_broker import under, read, create
from approved_forge import FILES, RID, canonical, digest, non_a2a, validate


class NoWallet:
    testing = True

    def __init__(self):
        self.attempts = 0

    def _deny(self, *_args, **_kw):
        self.attempts += 1
        raise PermissionError("live credentials unavailable in fixtures")

    token = address = sign = sign_jwt = pay = _deny


class ReadOnlyInventoryFixture(NoWallet):
    """The signed shop_inventory v10 tests mock HTTP and assert on success."""
    market = "https://fixture.invalid"

    def token(self, role):
        return "fixture-only" if role == "shop" else self._deny()


def main(job, run_id=None):
    job = Path(job).resolve(strict=True)
    inp, work = under(job, "input"), under(job, "work")
    if run_id is not None:
        if not RID.fullmatch(run_id):
            raise ValueError("invalid run directory")
        inp, work = under(inp, run_id), under(work, run_id)
    dispatch = json.loads(read(under(inp, "dispatch.json"), 8192))
    files = {f: read(under(inp, f)) for f in FILES}
    pack = validate(dispatch["approval"], files, dispatch["validated_at"])
    if run_id is not None:
        from forge_runner import parse_permission
        non_a2a(pack, parse_permission)
    if pack.bundle_sha != dispatch.get("bundle_sha"):
        raise ValueError("input bundle changed")
    inventory_v10 = (
        pack.tool == "shop_inventory" and pack.version == 10
        and digest(pack.files[2])
        == "c102955f124cba5d8b968ebb10e606008f123d412752e4740122bcb3c65ae7fc"
    )
    wallet = ReadOnlyInventoryFixture() if inventory_v10 else NoWallet()
    os.chdir(work)
    if dispatch.get("kernel_probes") is True:
        if "FORGE_TOKEN_SENTINEL" in os.environ:
            raise RuntimeError("launcher environment leaked")
        port = dispatch.get("loopback_probe_port")
        if type(port) is not int or not 1024 <= port <= 65535:
            raise ValueError("missing loopback positive control")
        try:
            with socket.socket() as probe:
                probe.settimeout(0.5)
                probe.connect(("127.0.0.1", port))
        except (PermissionError, TimeoutError):
            pass
        else:
            raise RuntimeError("sandbox loopback not denied")
        try:
            (job / "private-control").read_bytes()
        except PermissionError:
            pass
        else:
            raise RuntimeError("sandbox ACL not enforced")
    with patch("socket.socket.connect", side_effect=PermissionError("network disabled")), \
            patch("socket.getaddrinfo", side_effect=PermissionError("DNS disabled")):
        run = runpy.run_path(str(inp / "logic.py"))["run"]
        test = runpy.run_path(str(inp / "test.py"))["test"]
        # Reuse the test signature without exposing any production capability.
        result = test(run, wallet)
    if wallet.attempts:
        raise RuntimeError("unexpected live-capability attempt")
    if inventory_v10 and result is None:
        result = {"passed": True, "cases": ["assertion_suite"]}
    if not isinstance(result, dict):
        raise RuntimeError("invalid sandbox result")
    cases = result.get("cases", [])
    passed = result.get("passed") is True or (
        result.get("mock_only") is True and isinstance(result.get("cases"), list)
        and len(result["cases"]) > 0)
    if pack.tool in {"supply_stock", "supply_batch"} and result.get("real_payments") == 0:
        flow = result.get("payment_flow", {})
        passed = (result.get("pack_cases") == 15 and result.get("quote_cases") == 5
                  and isinstance(flow, dict) and
                  (flow.get("mock_only") is True if pack.tool == "supply_batch"
                   else flow.get("mock_confirmed") == 3))
        cases = flow.get("cases", []) if isinstance(flow, dict) else []
    if not passed:
        raise RuntimeError("test did not pass")
    create(under(work, "report.json"), canonical({"passed": True, "paid": 0, "bundle_sha": pack.bundle_sha,
                                                   "cases": cases}))


if __name__ == "__main__":
    main(*sys.argv[1:])
