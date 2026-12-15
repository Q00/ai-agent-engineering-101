"""Run the pinned demand collector and optionally classify pending stock in one job."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import runpy
import stat
import sys
from time import monotonic

TOOL = "stock_primary_matches"
NATIVE_FILES = {"logic.py", "test.py", "permission.yml", "forge.json"}
JOB_SECONDS = 25
PERMISSIONS = {"write": ["state/r4-demand"], "pay_limit": 0, "timeout": 5}


def protected_package_read(path):
    if path.resolve(strict=True) != path:
        raise ValueError("noncanonical job path")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        hold = os.fstat(stream.fileno())
        if (not stat.S_ISREG(hold.st_mode) or hold.st_uid != os.getuid() or hold.st_nlink != 1
                or hold.st_mode & 0o022 or not 0 < hold.st_size <= 2 * 1024 * 1024):
            raise ValueError("unprotected job file")
        raw = stream.read(hold.st_size + 1)
    if len(raw) != hold.st_size:
        raise ValueError("job file changed")
    return raw


def pinned_read(path, expected, read=protected_package_read):
    raw = read(path)
    if sha256(raw).hexdigest() != expected:
        raise ValueError("job source changed")
    return raw


def run_existing_demand(path, operator, manifest_sha):
    previous = sys.argv
    try:
        sys.argv = [str(path), "--operator", str(operator), "--manifest-sha256", manifest_sha]
        try:
            runpy.run_path(str(path), run_name="__main__")
        except SystemExit as exit:
            if exit.code not in (0, None):
                raise RuntimeError("existing demand collection failed") from None
    finally:
        sys.argv = previous


class MatcherNoWallet:
    def grant(self, tool, permission, timeout):
        if tool != TOOL or permission != PERMISSIONS or timeout != 5:
            raise ValueError("unexpected stock matcher authority")
        return None


def native_matcher(operator, folder, pins, sdk, read):
    root = operator.parent / "round-4"
    if set(pins) != NATIVE_FILES:
        raise ValueError("invalid matcher pins")

    def verify():
        blobs = {name: pinned_read(folder / name, pin, read) for name, pin in pins.items()}
        receipt = json.loads(blobs["forge.json"])
        metadata = sdk.forge_runner.parse_permission(blobs["permission.yml"].decode())
        if (receipt.get("tool") != TOOL or type(receipt.get("version")) is not int
                or metadata.get("version") != receipt["version"]
                or receipt.get("sha256") != {name: pins[name] for name in NATIVE_FILES - {"forge.json"}}
                or metadata.get("permission") != PERMISSIONS):
            raise ValueError("unexpected stock matcher authority")

    verify()
    context = {"name":"outseop-r4", "market":"https://market.ourolabs.ai", "tokens":{}, "addresses":{},
               "signer":MatcherNoWallet()}
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        box = sdk.Toolbox(root, context)

    def invoke(args, *, timeout):
        if timeout < 5 or args.get("op") not in ("prepare", "record"):
            raise ValueError("invalid stock matcher invocation")
        verify()
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            response = box.run(TOOL, "call", args, d=folder)
        if (not isinstance(response, dict) or response.get("ok") is not True
                or response.get("printed") or not isinstance(response.get("result"), dict)):
            raise ValueError("stock matcher unavailable")
        return response["result"]

    return invoke


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--operator", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args()
    deadline = monotonic() + JOB_SECONDS
    base = Path(__file__).resolve().parent
    op = args.operator.resolve(strict=True)
    manifest = json.loads(pinned_read(base / "MANIFEST.json", args.manifest_sha256))
    if (manifest.get("schema") != "r4-demand-and-stock-match-once.v1"
            or set(manifest.get("files", {})) != {
                "stock_primary_match_once.py", "stock_primary_match_host.py", "decisions.py"}):
        raise ValueError("invalid matcher package manifest")
    for name, digest in manifest["files"].items():
        if Path(name).name != name:
            raise ValueError("invalid package file")
        pinned_read(base / name, digest)
    demand = op / "deploy/customer_demand_host_v3"
    pinned_read(demand / "run_once.py", manifest["demand_launcher_sha256"])
    run_existing_demand(demand / "run_once.py", op, manifest["demand_manifest_sha256"])
    sys.path.insert(0, str(base))
    if deadline - monotonic() < 13:
        receipt = {"status":"budget_skipped", "model_calls":0}
    else:
        try:
            from customer_demand_factory import _official, _read
            from decisions import DecisionsClient
            from stock_primary_match_host import refresh_stock_primary_matches

            tool = native_matcher(op, base / TOOL, manifest["native_files"], _official(op), _read)
            client = DecisionsClient()

            def evaluate(evidence, questions, *, timeout):
                contents = _read(op / "runtime/credentials/openai.env", 8192, private=True).decode()
                keys = [line.partition("=")[2].strip() for line in contents.splitlines()
                        if line.startswith("OPENAI_API_KEY=")]
                if len(keys) != 1:
                    raise ValueError("invalid matcher credential")
                return client.evaluate(evidence, questions, api_key=keys[0], timeout=timeout)

            receipt = refresh_stock_primary_matches(tool, evaluate, deadline=deadline)
        except Exception as error:
            receipt = {"status":"matcher_unavailable", "error_class":type(error).__name__}
    print(json.dumps({"stock_match":receipt}, sort_keys=True))

if __name__ == "__main__":
    main()
