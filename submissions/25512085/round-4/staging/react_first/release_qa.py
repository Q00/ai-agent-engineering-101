"""Operator shadow QA for the reviewed quote-only pair. Never installs or activates anything."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile

H = lambda raw: hashlib.sha256(raw).hexdigest()
KIT = "2c7f9ca3aa3863cfef17c310132b07ffd83bb94b34b9916bade8028c9794555a"
BUNDLE = "ec6d62a8be793fae5cba394c3bcf9decec94ca88805ea604a06c82c72fd968b6"
BASE = "e4e5612cc81ec1a883b6a50e9cc22eafe45020c6a6419cff9238878387e04947"
RUNNER = "47b1ef002da564b60596a8913f8efd733ce696dd04e2743776be52e28df59064"
OLD_QA = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"


def shadow(kit, logic, test, helper, builder):
    if not __debug__:
        raise RuntimeError("QA assertions must be enabled")
    home = Path(r"C:\ProgramData\AquariumMarketApproval")
    project, runtime = home/"project", home/"client-app/round4"
    sys.path.insert(0, str(runtime))
    import tool_versions as versions
    def preflight():
        assert json.loads((project/"sales_routing.json").read_bytes()).get("auto_handler") is False
        assert H((project/"qa/sales_handler/manifest.sha256").read_bytes()) == OLD_QA
        active = versions.read_version(project/"tools","sales_handler")
        assert active.bundle_sha == BASE
        return active
    active = preflight()
    perm = active.as_bytes()["permission.yml"]
    assert perm.count(b"version: 90") == perm.count(b"replaces: sales_handler@89") == 1
    perm = perm.replace(b"version: 90",b"version: 91").replace(b"replaces: sales_handler@89",b"replaces: sales_handler@90")
    hashes = {k:H(v) for k,v in {"permission.yml":perm,"logic.py":logic,"test.py":test}.items()}
    assert H(versions.canonical(dict(name="sales_handler",version=91,sha256=hashes))) == BUNDLE
    runner = (runtime/"forge_runner.py").read_bytes()
    assert H(runner) == RUNNER and H(kit) == KIT
    with tempfile.TemporaryDirectory(prefix="react-first-shadow-") as td:
        work = Path(td)
        candidate = work/"candidate"
        stage = work/"staging/quote_only_release"
        stage.mkdir(parents=True)
        (stage/"build_candidate.py").write_bytes(builder)
        (stage/"verify_offline.py").write_bytes(helper)
        sys.path.insert(0,str(stage))
        import verify_offline as fixture
        for path, data in ((fixture.KIT,kit),(fixture.LOGIC,logic),(fixture.TEST,test),("kit/forge_runner.py",runner)):
            f = candidate/path
            f.parent.mkdir(parents=True,exist_ok=True)
            f.write_bytes(data)
        qa = fixture.load_kit(candidate)
        result = asyncio.run(fixture.scenario(qa,work/"isolated-project",candidate,None,
                                              react_first=True, permission=perm))
        assert result["passed"] and result["final_replies"] == 6 and result["auto_sales_calls"] == 0
        assert versions.read_version(work/"isolated-project/tools","sales_handler").bundle_sha == BUNDLE
        assert preflight().bundle_sha == BASE
    print(json.dumps(dict(shadow_qa="PASS", kit=KIT, bundle=BUNDLE, helper=H(helper), builder=H(builder),
                          installed=False, operator_gate_changed=False)))


if __name__ == "__main__":
    import argparse
    import base64
    import subprocess
    import zlib
    parser = argparse.ArgumentParser(description="Read-only release QA on Aquarium; no customer traffic.")
    parser.add_argument("--ssh", action="store_true", help="Use the approved aquarium SSH alias from the laptop")
    args = parser.parse_args()
    stage = Path(__file__).resolve().parents[1]/"quote_only_release"
    dest = stage/"generated-candidate-01"
    data = [(dest/"kit/agent_kit.py").read_bytes(),(dest/"tools/sales_handler/logic.py").read_bytes(),
            (dest/"tools/sales_handler/test.py").read_bytes(),(stage/"verify_offline.py").read_bytes(),
            (stage/"build_candidate.py").read_bytes()]
    if args.ssh:
        pieces = [base64.b64encode(zlib.compress(blob)).decode("ascii") for blob in [Path(__file__).read_bytes(),*data]]
        script = ("import base64,zlib;code,*args=map(lambda x:zlib.decompress(base64.b64decode(x)),"
                  +repr(pieces)+");g={'__name__':'qa_module'};exec(code,g);g['shadow'](*args)")
        proc = subprocess.run(["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=5",
                    "aquarium",r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                    input=script.encode("ascii"),capture_output=True,timeout=180)
        print("Aquarium QA exit code:",proc.returncode,flush=True)
        sys.stdout.buffer.write(proc.stdout)
        sys.stderr.buffer.write(proc.stderr)
        sys.exit(proc.returncode)
    shadow(*data)
