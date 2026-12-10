"""Run only on Aquarium. Selected baseline/candidate only; do not publish or export cases."""
from contextlib import chdir
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import time

HOME = Path(r"C:\ProgramData\AquariumMarketApproval")
PIN = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
BASE = "e4e5612cc81ec1a883b6a50e9cc22eafe45020c6a6419cff9238878387e04947"


def gate(logic=None, test=None):
    project = HOME / "project"
    qa = project / "qa/sales_handler"
    rules = project / "rules/sales_rules.json"
    manifest = (qa / "manifest.sha256").read_bytes()
    assert sha256(manifest).hexdigest() == PIN
    for line in manifest.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert Path(name).name == name and sha256((qa / name).read_bytes()).hexdigest() == digest
    sys.path.insert(0, str(HOME / "client-app/round4"))
    from tool_versions import read_version, canonical
    active = read_version(project / "tools", "sales_handler")
    assert active.bundle_sha == BASE
    evaluate = runpy.run_path(str(qa / "regress.py"))["evaluate"]
    files = active.as_bytes()
    version = active.version
    if logic is not None:
        files["logic.py"] = logic
        if test is not None:
            files["test.py"] = test
        perm = files["permission.yml"]
        assert perm.count(b"version: 90") == perm.count(b"replaces: sales_handler@89") == 1
        files["permission.yml"] = perm.replace(b"version: 90", b"version: 91").replace(
            b"replaces: sales_handler@89", b"replaces: sales_handler@90")
        version += 1
    def offline(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system", "os.startfile")):
            raise PermissionError("offline test")
    sys.addaudithook(offline)
    with TemporaryDirectory(prefix="quote-only-gate-") as tmp, chdir(tmp):
        work = Path(tmp)
        d = work / "tools/sales_handler"
        d.mkdir(parents=True)
        for name, data in files.items():
            (d/name).write_bytes(data)
        (d/"forge.json").write_bytes(canonical(dict(tool="sales_handler", version=version,
                                  sha256={k:sha256(v).hexdigest() for k,v in files.items()})))
        for mode in ("fast", "full"):
            start = time.perf_counter()
            res = evaluate(rules, mode, handler=d, project=project, expected_manifest_sha256=PIN,
                           scratch_root=work)
            keys = ("mode","passed","cases","handler_sha256","handler_bundle_sha256","wrong_issuances",
                    "missing_expected_issuances","expected_issuances","matched_issuances","banned_reply_count")
            print(json.dumps(dict(**{k:res.get(k) for k in keys}, seconds=round(time.perf_counter()-start,3),
                                  failed_cases=len(res["failed_case_ids"]))), flush=True)
    assert read_version(project/"tools","sales_handler").bundle_sha == BASE
