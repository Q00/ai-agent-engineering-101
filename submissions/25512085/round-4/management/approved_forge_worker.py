"""Fixed-path operations worker for the single approved supply_batch pilot."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

from approved_forge import FILES, PILOT, RID, bounded_json, canonical, digest, quiet, validate
from approved_forge_broker import Broker, create, read, under
from approved_forge_market import refresh_restock
from approved_forge_reservation_summary import zero_reservations
from approved_forge_supply_idle import snapshot_idle, target


BASE = Path(r"C:\ProgramData\AquariumMarketApproval")
PROJECT = BASE / "project"
ROOT = BASE / "tool-forge" / "approved-forge"
STATUS = ROOT / "state" / "restock-status.json"
RESERVATIONS = ROOT / "shop-state" / "reservations.json"
RUNTIME = ROOT / "runtime"
PILOT_SHA = {
    "logic.py": "025a5c5f013696ebddbd3c26b38394e7a6a533b5f5b1ca5f5e0e63c5cf0cc394",
    "test.py": "1d5d74f65f11426393f4d98ed7e905d0a7f2f78826c7b98a508dac60ab40b3d8",
    "permission.yml": "45152095d1b7999219473f347fba24c129ef97a419b20f4c3e846425f5dc18f5",
}
KERNEL_NAME = "Aquarium.Forge.ApprovedSupply.v1"
TRAFFIC = r"""
$ErrorActionPreference='Stop'
$owner=@(Get-NetTCPConnection -LocalAddress '127.0.0.1' -LocalPort 8800 -State Listen)
if($owner.Count -ne 1){exit 1}
$ports=@(Get-NetTCPConnection -OwningProcess $owner[0].OwningProcess -State Listen |
    Where-Object {$_.LocalPort -ne 8800})
if($ports.Count -lt 1){exit 1}
$live=@(Get-NetTCPConnection -OwningProcess $owner[0].OwningProcess |
    Where-Object {$_.LocalPort -in $ports.LocalPort -and $_.State -in 'Established','SynReceived','CloseWait'})
if($live.Count -ne 0){exit 1}
'QUIET'
"""


def kernel():
    import isolated_run
    isolated_run.NAME = KERNEL_NAME
    return isolated_run


def checked(source, clock=time.time):
    meta = json.loads(read(under(source, "approval.json"), 8192))
    evidence = json.loads(read(under(source, "review.json"), 8192))
    if digest(canonical(evidence)) != meta.get("review_sha"):
        raise ValueError("review fingerprint mismatch")
    pack = validate(meta, {name: read(under(source, name)) for name in FILES}, clock())
    if source.name != pack.request_id:
        raise ValueError("review request path mismatch")
    return meta, evidence, pack


def dependencies(evidence):
    from tool_versions import read_version
    pinned = evidence.get("sandbox_dependencies", {})
    if not isinstance(pinned, dict) or set(pinned) - {"supply_stock"}:
        raise ValueError("unsupported sandbox dependency")
    files = {}
    for name, expected in pinned.items():
        snap = read_version(PROJECT / "tools", name)
        if snap.bundle_sha != expected:
            raise ValueError("sandbox dependency not active")
        files[name] = snap.as_bytes()["logic.py"]
    return files


def local_inputs():
    age = time.time() - (PROJECT / "logs" / "talk.jsonl").stat().st_mtime
    return age, bounded_json(PROJECT / "reserved_units.json", 512 * 1024)


def gate():
    try:
        if refresh_restock(STATUS) is not True:
            return False
        cmd = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        result = subprocess.run([str(cmd), "-NoProfile", "-NonInteractive", "-Command", TRAFFIC],
                                capture_output=True, timeout=5, check=False)
        age = time.time() - (PROJECT / "logs" / "talk.jsonl").stat().st_mtime
        now = time.time()
        return (result.returncode == 0 and result.stdout.strip() == b"QUIET"
                and quiet(False, age, {}, bounded_json(STATUS, 4096), now)
                and zero_reservations(RESERVATIONS, now)
                and snapshot_idle(target(PROJECT), now))
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return False


def sandbox(pack):
    meta, evidence, pinned = checked(under(ROOT, "approvals", pack.request_id))
    if pinned != pack:
        return {}
    # Input and writable work dirs are fixed ACL templates and isolated from the
    # pointer store. Runs are serialized by the single supervised task.
    job = under(ROOT, "job")
    run_id = uuid4().hex
    inp, work = under(job, "input", run_id), under(job, "work", run_id)
    supplied = dependencies(evidence)
    if pack.tool == PILOT and pack.version == 1:
        supplied["supply_stock"] = read(under(job, "work", "tools", "supply_stock", "logic.py"))
    inp.mkdir()
    work.mkdir()
    try:
        create(under(work, "policy.json"), b'{"allow_restock":false}')
        for name, data in supplied.items():
            path = under(work, "tools", name, "logic.py")
            path.parent.mkdir(parents=True)
            create(path, data)
        for name, raw in zip(FILES, pack.files):
            create(under(inp, name), raw)
        create(under(inp, "dispatch.json"), canonical({"approval": meta, "bundle_sha": pack.bundle_sha,
                                                      "validated_at": time.time()}))
        log = under(ROOT, "diagnostics", f"test-{pack.request_id}-{run_id}.log")
        with open("NUL", "rb") as no_input, log.open("xb") as output:
            status = kernel().run(RUNTIME, work, RUNTIME / "approved_forge_fixture_runner.py",
                                  [str(job), run_id], "S-1-5-19", (no_input, output))
        if status != {"exit": 0, "appcontainer": True, "capabilities": 0, "job_active_process_limit": 1}:
            return {}
        report = bounded_json(under(work, "report.json"), 8192)
        return report if dependencies(evidence) == {k: supplied[k] for k in evidence.get("sandbox_dependencies", {})} else {}
    finally:
        shutil.rmtree(inp)
        shutil.rmtree(work)


def step(service):
    if not service.enabled():
        return False
    if refresh_restock(STATUS) is None:
        return True  # Snapshot replacement failed; skip this cycle, not the task.
    for src in sorted(service.inbox.iterdir()):
        if not RID.fullmatch(src.name) or (service.approvals / src.name).exists():
            continue
        try:
            meta, evidence, pack = checked(under(service.inbox, src.name))
            dependencies(evidence)
            service.approve(pack.request_id, meta, evidence, reviewed_bundle=pack.bundle_sha)
        except (OSError, ValueError, TypeError, KeyError):
            continue
    service.work_once()
    return True


def main():
    if sys.argv[1:] == ["--sid"]:
        kernel().main()
        return
    if sys.argv[1:] or Path(__file__).resolve().parent != RUNTIME:
        raise ValueError("fixed worker path required")
    service = Broker.live(gate, sandbox)
    while step(service):
        time.sleep(5)


if __name__ == "__main__":
    main()
