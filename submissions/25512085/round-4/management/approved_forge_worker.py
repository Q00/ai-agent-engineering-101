"""Fixed-path operations worker for the single approved supply_batch pilot."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

from approved_forge import FILES, PILOT, RID, bounded_json, canonical, digest, quiet, validate
from approved_forge_broker import Broker, create, read, under
from approved_forge_market import refresh_restock


BASE = Path(r"C:\ProgramData\AquariumMarketApproval")
PROJECT = BASE / "project"
ROOT = BASE / "tool-forge" / "approved-forge"
STATUS = ROOT / "state" / "restock-status.json"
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
    if meta.get("sha256") != PILOT_SHA or digest(canonical(evidence)) != meta.get("review_sha"):
        raise ValueError("review or pilot fingerprint mismatch")
    pack = validate(meta, {name: read(under(source, name)) for name in FILES}, clock())
    if source.name != pack.request_id:
        raise ValueError("review request path mismatch")
    return meta, evidence, pack


def local_inputs():
    age = time.time() - (PROJECT / "logs" / "talk.jsonl").stat().st_mtime
    return age, bounded_json(PROJECT / "reserved_units.json", 512 * 1024)


def gate():
    try:
        if bounded_json(PROJECT / "policy.json", 64 * 1024).get("allow_restock") is not False:
            return False
        if not refresh_restock(STATUS):
            return False
        cmd = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        result = subprocess.run([str(cmd), "-NoProfile", "-NonInteractive", "-Command", TRAFFIC],
                                capture_output=True, timeout=5, check=False)
        age, reservations = local_inputs()
        return (result.returncode == 0 and result.stdout.strip() == b"QUIET"
                and quiet(False, age, reservations, bounded_json(STATUS, 4096), time.time()))
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError):
        return False


def sandbox(pack):
    meta, _, pinned = checked(under(ROOT, "approvals", pack.request_id))
    if pinned != pack:
        return {}
    # Input and writable work dirs are fixed ACL templates and isolated from the
    # pointer store. Runs are serialized by the single supervised task.
    job = under(ROOT, "job")
    inp, work = under(job, "input"), under(job, "work")
    if (work / "report.json").exists():
        with tempfile.TemporaryDirectory(dir=ROOT / "diagnostics") as tmp:
            (work / "report.json").rename(Path(tmp) / "report.json")
    for name, raw in zip(FILES, pack.files):
        path = under(inp, name)
        if not path.exists():
            create(path, raw)
        elif read(path) != raw:
            raise ValueError("sandbox input changed")
    dispatch = under(inp, "dispatch.json")
    if dispatch.exists():
        dispatch.unlink()
    create(dispatch, canonical({"approval": meta, "bundle_sha": pack.bundle_sha,
                                "validated_at": time.time()}))
    with open("NUL", "rb") as no_input, tempfile.TemporaryFile(dir=ROOT / "diagnostics") as output:
        status = kernel().run(RUNTIME, work, RUNTIME / "approved_forge_fixture_runner.py",
                              [str(job)], "S-1-5-19", (no_input, output))
    if status != {"exit": 0, "appcontainer": True, "capabilities": 0, "job_active_process_limit": 1}:
        return {}
    return bounded_json(work / "report.json", 8192)


def step(service):
    if not service.enabled():
        return False
    refresh_restock(STATUS)
    for src in sorted(service.inbox.iterdir()):
        if not RID.fullmatch(src.name) or (service.approvals / src.name).exists():
            continue
        try:
            meta, evidence, pack = checked(under(service.inbox, src.name))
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
