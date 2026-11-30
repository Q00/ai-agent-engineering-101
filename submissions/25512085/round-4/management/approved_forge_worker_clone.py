"""Exercise the scheduled broker and existing AppContainer runner in one clone."""
import json
from pathlib import Path

import isolated_run as kernel
from approved_forge import FILES
from approved_forge_broker import Broker, ShopClient, append, create, read


def main():
    runtime = Path(__file__).resolve().parent
    root = runtime.parent
    if not root.name.startswith("AquariumForgeClone-"):
        raise ValueError("only disposable AppContainer clones are supported")
    kernel.NAME = root.name
    job = root / "job"
    dispatch = json.loads(read(job / "input" / "dispatch.json", 8192))
    work = job / "work"
    log = job / "receipt" / "worker.jsonl"

    def sandbox(pack):
        if (dispatch["bundle_sha"] != pack.bundle_sha
                or tuple(read(job / "input" / name) for name in FILES) != pack.files):
            return {}
        with open("NUL", "rb") as empty, (log.parent / "child.log").open("xb") as output:
            status = kernel.run(runtime, work, runtime / "approved_forge_fixture_runner.py",
                                [str(job)], "S-1-5-19", (empty, output))
        append(log, {"sandbox": status})
        if status != {"exit": 0, "appcontainer": True, "capabilities": 0, "job_active_process_limit": 1}:
            return {}
        return json.loads(read(work / "report.json", 8192))

    def gate():
        return read(root / "broker" / "idle.fixture", 16) == b"closed-and-idle"

    service = Broker(root / "broker", gate, sandbox)
    if not service.enabled():
        if service.work_once() or service.pointer.exists():
            raise RuntimeError("disabled worker published")
        append(log, {"status": "disabled"})
        return
    meta = json.loads(read(root / "broker" / "reviewed.json", 8192))
    evidence = json.loads(read(root / "broker" / "review.json", 8192))
    pack = service.approve(meta["request_id"], meta, evidence, reviewed_bundle=dispatch["bundle_sha"])
    client = ShopClient(service.root)
    try:
        if client.offer() != pack or not client.submit(pack)["ok"]:
            raise RuntimeError("clone approval not offered")
        result = service.work_once().get(pack.request_id)
        if result != "published" or service.work_once().get(pack.request_id) != "duplicate_or_reconcile":
            raise RuntimeError("clone publish/duplicate failed")
        append(log, {"status": "published_once", "bundle_sha": pack.bundle_sha})
    except Exception:
        # No exception text or candidate output is sent into model context.
        append(log, {"status": "failed"})
        raise


if __name__ == "__main__":
    main()
