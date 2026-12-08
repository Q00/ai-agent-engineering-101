"""Validate this preparation against local sources only; never publish anything."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
ROUND = HERE.parents[1]
SOURCE = HERE / "source"
ALLOWED_BASE = "374553ee5d3ab314344f70eab4be3ac2c158d8b2c7800715305f059706a8259c"
EXPECTED = "5385c25bd8f42632d827e8ee372b544033a03adfb7dbaa531932fdd2bbb5e6f6"
STOCK_V7 = "87705a664995832968dcf0391570eb3efa087ac137b6d9094f6000615a49c260"
STOCK_V8 = "364c5e329a96e10bc6cb25e9a79c44e69b70cac7eb8cc1826663bf3af8b38198"
V7_SOURCE = ROUND / "tools/supply_stock/logic.py"
TEMP_BASE = Path(tempfile.gettempdir()) / "opencode"
sys.path[:0] = [str(ROUND / "management"), str(ROUND / "kit")]

from approved_forge import FILES, PILOT, canonical, digest
from approved_forge_broker import Broker
import approved_forge_fixture_runner as fixture_runner
import forge_runner
from tool_versions import read_version


def package():
    files = {f: (SOURCE / f).read_bytes() for f in FILES}
    assert {p.name for p in SOURCE.iterdir()} == set(FILES)
    base = ROUND / "tools/.versions/supply_batch" / ALLOWED_BASE
    before = {f: (base / f).read_bytes() for f in FILES}
    hashes = {f: digest(files[f]) for f in FILES}
    base_hashes = {f: digest(before[f]) for f in FILES}
    assert digest(canonical({"name": PILOT, "version": 4, "sha256": base_hashes})) == ALLOWED_BASE
    pointer = json.loads((ROUND / "tools/.active/supply_batch.json").read_bytes())
    assert pointer == {"schema": 1, "name": PILOT, "version": 4, "bundle_sha": ALLOWED_BASE}
    builder = runpy.run_path(str(ROUND / "management/build_supply_batch_cost_candidate.py"))
    assert files["logic.py"] == builder["candidate_bytes"]()
    expected_permission = before["permission.yml"].replace(
        b"version: 4\nreplaces: supply_batch@3\n", b"version: 5\nreplaces: supply_batch@4\n"
    )
    assert files["permission.yml"] == expected_permission != before["permission.yml"]

    # The validator needs values of the correct shape. These sentinels stay in
    # memory; they are not review evidence and never go to an approval endpoint.
    meta = {"schema": 1, "request_id": "0" * 32, "tool": PILOT, "version": 5,
            "base_bundle_sha": ALLOWED_BASE, "expires_at": 2, "sha256": hashes,
            "review_sha": digest(b"offline validator sentinel, no review")}
    broker_fields = SimpleNamespace(clock=lambda: 1, parse_permission=None)
    pack = Broker._validate_publishable(broker_fields, meta, files)
    assert pack.bundle_sha == EXPECTED
    try:
        Broker._validate_publishable(broker_fields, meta, dict(files, **{"test.py": files["test.py"] + b"\n"}))
    except ValueError as exc:
        assert str(exc) == "approval hash mismatch"
    else:
        raise AssertionError("validator accepted modified bytes")
    print("base bundle:", ALLOWED_BASE, "base files:", base_hashes)
    print("v5 bundle:", pack.bundle_sha, "v5 files:", hashes)
    try:
        assert read_version(ROUND / "tools", PILOT).bundle_sha == ALLOWED_BASE
    except FileNotFoundError as exc:
        if Path(exc.filename) != base / "forge.json":
            raise
        print("BLOCKED: local v4 tool_versions.read_version: tracked bundle lacks forge.json")
    return meta, files, pack


def restricted_network(event, _args):
    if event.startswith("socket."):
        raise AssertionError(f"network forbidden: {event}")


def seed_workspace(work, stock):
    work.mkdir()
    (work / "policy.json").write_bytes(b'{"allow_restock":false}')
    path = work / "tools/supply_stock/logic.py"
    path.parent.mkdir(parents=True)
    path.write_bytes(stock)


def check_result(result):
    assert result["real_payments"] == 0
    assert result["pack_cases"] == 15 and result["quote_cases"] == 5
    flow = result["payment_flow"]
    assert flow["mock_only"] is True and flow["confirmed"] == 2 and flow["guard_hashes"] == 10
    caps = flow["food_cap"]
    for label, reason, count, reads in (
        ("cap_above", "cost_above_cap", 0, 1),
        ("cap_drops_before_pay", "cost_above_cap", 0, 2),
        ("cap_exact", "confirmed", 1, 2),
        ("cap_normal", "confirmed", 1, 2),
    ):
        assert caps[label] == {"reason": reason, "mock_pay": count, "mock_confirm": count, "reads": reads}


def run_suites(tmp, stock, meta, files, pack):
    work = tmp / "guard-work"
    seed_workspace(work, stock)
    runner = Path(forge_runner.__file__).resolve()
    # Separate process because guard() changes Python globals. No signer,
    # tokens or live root; audit denies sockets even if permission allows them.
    child = (
        "import runpy,sys\n"
        "def deny(event,args):\n"
        "    if event.startswith('socket.'): raise AssertionError(event)\n"
        "sys.addaudithook(deny)\n"
        "sys.argv.pop(0)\n"
        "runpy.run_path(sys.argv[0],run_name='__main__')\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-X", "utf8", "-c", child, str(runner), str(SOURCE), "test"],
        input="{}", capture_output=True, encoding="utf-8", cwd=work, timeout=30, check=True,
    )
    lines = [line[len(forge_runner.MARK):] for line in result.stdout.splitlines()
             if line.startswith(forge_runner.MARK)]
    assert len(lines) == 1, (result.stdout, result.stderr)
    report = json.loads(lines[0])
    assert report["ok"] is True, report
    check_result(report["result"])
    print("forge_runner (real local guard):", json.dumps(report["result"], sort_keys=True))

    # Use the current fixture entry point, not just test(run, kit) directly.
    # Its synthetic transport data stays in memory, never as approval/replay
    # files. Kernel probes are intentionally not enabled.
    run_id = "1" * 32
    inp = tmp / "input" / run_id
    inp.mkdir(parents=True)
    for name, raw in files.items():
        (inp / name).write_bytes(raw)
    work = tmp / "work" / run_id
    work.parent.mkdir()
    seed_workspace(work, stock)
    dispatch = canonical({"approval": meta, "validated_at": 1, "bundle_sha": pack.bundle_sha})
    read = fixture_runner.read

    def fixture_read(path, max_bytes=200_000):
        if path == inp / "dispatch.json":
            assert len(dispatch) <= max_bytes
            return dispatch
        return read(path, max_bytes)

    cwd = Path.cwd()
    try:
        with patch.object(fixture_runner, "read", fixture_read):
            fixture_runner.main(tmp, run_id)
    finally:
        os.chdir(cwd)
    report2 = json.loads((work / "report.json").read_bytes())
    assert report2 == {"passed": True, "paid": 0, "bundle_sha": EXPECTED,
                       "cases": report["result"]["payment_flow"]["cases"]}
    print("approved_forge_fixture_runner (no kernel):", json.dumps(report2, sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock-v8-tools", type=Path,
                        help="optional offline copy of tools containing the exact v8 pointer and bundle")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("do not run with optimized Python; Forge tests use assert")
    if os.name != "nt":
        raise SystemExit("Windows required: the pinned logic imports msvcrt")
    sys.addaudithook(restricted_network)
    meta, files, pack = package()
    header = json.loads(V7_SOURCE.with_name("forge.json").read_bytes())
    stock_v7 = V7_SOURCE.read_bytes()
    assert header["tool"] == "supply_stock" and header["version"] == 7
    assert digest(stock_v7) == header["sha256"]["logic.py"] == STOCK_V7
    stocks = {"7 (logic only)": stock_v7}
    if args.stock_v8_tools is not None:
        stock_v8 = read_version(args.stock_v8_tools.resolve(strict=True), "supply_stock")
        assert stock_v8.pinned and stock_v8.version == 8 and stock_v8.bundle_sha == STOCK_V8
        stocks["8"] = stock_v8.as_bytes()["logic.py"]
    else:
        print("BLOCKED: stock v8 published bundle", STOCK_V8, "not verified without its local bytes")
    for description, stock in stocks.items():
        print("stock fixture:", description, digest(stock))
        with tempfile.TemporaryDirectory(prefix="supply-batch-v5-offline-",
                                         dir=TEMP_BASE if TEMP_BASE.is_dir() else None) as tmp:
            run_suites(Path(tmp).resolve(), stock, meta, files, pack)
    print("LOCAL ONLY: no operational approval, replay, AppContainer or publication verified")


if __name__ == "__main__":
    main()
