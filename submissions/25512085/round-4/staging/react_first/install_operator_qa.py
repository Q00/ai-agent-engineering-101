"""Install only a new sibling operator QA, preserving the pinned legacy suite and all live code."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import zlib

SHA = lambda raw: hashlib.sha256(raw).hexdigest()
BASE = "e4e5612cc81ec1a883b6a50e9cc22eafe45020c6a6419cff9238878387e04947"
PIN = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
KIT = "2c7f9ca3aa3863cfef17c310132b07ffd83bb94b34b9916bade8028c9794555a"
BUNDLE = "ec6d62a8be793fae5cba394c3bcf9decec94ca88805ea604a06c82c72fd968b6"


def register(files):
    from tempfile import TemporaryDirectory
    home = Path(r"C:\ProgramData\AquariumMarketApproval")
    project = home / "project"
    parent = project/"qa"
    target = parent/"sales_react_v1"
    old = parent/"sales_handler"
    def preflight():
        assert __debug__ and parent.resolve()==parent and target.resolve()==target
        assert json.loads((project/"sales_routing.json").read_bytes())["auto_handler"] is False
        assert json.loads((project/"logs/tool_registry.json").read_bytes())["active"]["sales_handler"]["bundle_sha"] == BASE
        raw = (old/"manifest.sha256").read_bytes()
        assert SHA(raw)==PIN
        rows = [line.split("  ") for line in raw.decode("ascii").splitlines()]
        assert len(rows)==5 and all(Path(n).name==n and SHA((old/n).read_bytes())==h for h,n in rows)
    def verify_set(folder):
        assert {f.name for f in folder.iterdir()} == files.keys()
        assert all((folder/n).resolve()==folder/n and (folder/n).read_bytes()==b for n,b in files.items())
    def check(folder):
        for name in ("flow","corpus"):
            proc = subprocess.run([sys.executable,"-I","-B","-X","utf8",str(folder/"run.py"),"--check",name],
                                  timeout=180,cwd=folder,capture_output=True)
            if proc.returncode:
                raise RuntimeError(f"{name} QA failed (exit {proc.returncode}): "
                                   +proc.stderr.decode("utf-8","replace").splitlines()[-1][:240])
            print(json.dumps(dict(location="installed" if folder==target else "pre_install",
                                  check=name,exit_code=proc.returncode)),flush=True)
            print(proc.stdout.decode("utf-8").strip(),flush=True)
    preflight()
    if not target.exists():
        # Create below the protected QA parent, inheriting its ACL; no permission edits.
        with TemporaryDirectory(prefix=".prepare-react-qa-",dir=parent) as td:
            stage = Path(td)/"package"
            stage.mkdir()
            for name, data in files.items():
                assert Path(name).name==name
                with (stage/name).open("xb") as f:
                    f.write(data)
            verify_set(stage)
            check(stage)
            preflight()
            stage.rename(target)  # Windows no-clobber rename
    verify_set(target)
    check(target)
    preflight()
    print(json.dumps(dict(installed=str(target/"run.py"), qa_sha=SHA(files["manifest.json"]),
                          legacy_manifest=PIN, active_sales_bundle=BASE, published_sales=False)))


def package():
    here=Path(__file__).resolve().parent
    stage=here.parent/"quote_only_release"
    candidate=stage/"generated-candidate-01"
    sources={"flow.py":here/"release_qa.py","fixture.py":stage/"verify_offline.py","builder.py":stage/"build_candidate.py",
             "candidate_kit.py":candidate/"kit/agent_kit.py","candidate_logic.py":candidate/"tools/sales_handler/logic.py",
             "candidate_test.py":candidate/"tools/sales_handler/test.py","corpus_contract.py":here/"corpus_contract.py",
             "INTERFACE.md":here/"OPERATOR_QA.md"}
    files={n:f.read_bytes().replace(b"\r\n",b"\n") for n,f in sources.items()}
    assert SHA(files["candidate_kit.py"]) == KIT
    manifest=dict(name="sales_react_v1",candidate_kit=KIT,candidate_bundle=BUNDLE,legacy_manifest=PIN,
                  scope="paired quote/accept/price-change A2A release check; not full corpus or publishing authorization",
                  sha256={n:SHA(b) for n,b in files.items()})
    files["manifest.json"]=json.dumps(manifest,sort_keys=True,indent=2).encode("ascii")
    files["run.py"]=(here/"operator_run.py").read_bytes().replace(b"__QA_MANIFEST_PIN__",SHA(files["manifest.json"]).encode())
    return files


if __name__ == "__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--register", action="store_true", required=True)
    parser.parse_args()
    data=package()
    encode=lambda raw:base64.b64encode(zlib.compress(raw)).decode("ascii")
    code=("import base64,zlib;decode=lambda x:zlib.decompress(base64.b64decode(x));g={'__name__':'operator_qa'};"
          "exec(decode("+repr(encode(Path(__file__).read_bytes()))+"),g);g['register']({n:decode(b) for n,b in "
          +repr({n:encode(b) for n,b in data.items()})+".items()})")
    cmd=["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=5",
         "aquarium",r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"]
    sys.exit(subprocess.run(cmd,input=code.encode("ascii"),timeout=390).returncode)
