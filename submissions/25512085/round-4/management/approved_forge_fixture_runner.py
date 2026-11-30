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
from approved_forge import FILES, PILOT, canonical, validate


class NoWallet:
    testing = True

    def __init__(self):
        self.attempts = 0

    def _deny(self, *_args, **_kw):
        self.attempts += 1
        raise PermissionError("live credentials unavailable in fixtures")

    token = address = sign = sign_jwt = pay = _deny


def main(job, allowed_tool=PILOT):
    job = Path(job).resolve(strict=True)
    inp, work = under(job, "input"), under(job, "work")
    dispatch = json.loads(read(under(inp, "dispatch.json"), 8192))
    files = {f: read(under(inp, f)) for f in FILES}
    # Target comes only from the trusted launcher, not from the candidate,
    # work directory, or the model. The clone launcher defaults to the pilot.
    pack = validate(dispatch["approval"], files, dispatch["validated_at"], allowed_tool=allowed_tool)
    if pack.bundle_sha != dispatch.get("bundle_sha"):
        raise ValueError("input bundle changed")
    wallet = NoWallet()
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
    if wallet.attempts or not isinstance(result, dict):
        raise RuntimeError("invalid sandbox result")
    passed = result.get("passed") is True or (
        result.get("mock_only") is True and isinstance(result.get("cases"), list)
        and len(result["cases"]) > 0)
    if not passed:
        raise RuntimeError("test did not pass")
    create(under(work, "report.json"), canonical({"passed": True, "paid": 0, "bundle_sha": pack.bundle_sha,
                                                   "cases": result.get("cases", [])}))


if __name__ == "__main__":
    main(sys.argv[1])
