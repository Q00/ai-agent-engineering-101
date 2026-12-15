"""Non-publishing operator QA; compare a reviewed v90-derived retry pair without editing legacy QA."""
import argparse
import base64
import contextlib
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import zlib

PIN="b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
OLD="e4e5612cc81ec1a883b6a50e9cc22eafe45020c6a6419cff9238878387e04947"
KIT="e1d1fa8935b983da1b9a83ecac54bb1154b6278e1a6e3127f415d61b2c4a38db"
sha=lambda x:hashlib.sha256(x).hexdigest()

def compare(logic,test):
    root=Path(r"C:\ProgramData\AquariumMarketApproval");p=root/"project";kit=root/"client-app/round4"
    assert __debug__ and sha((kit/"agent_kit.py").read_bytes())==KIT
    q=p/"qa/sales_handler";manifest=(q/"manifest.sha256").read_bytes()
    assert sha(manifest)==PIN
    entries=[x.split("  ") for x in manifest.decode("ascii").splitlines()]
    assert len(entries)==5 and all(Path(n).name==n and sha((q/n).read_bytes())==h for h,n in entries)
    sys.path.insert(0,str(kit))
    import tool_versions as tv
    active=tv.read_version(p/"tools","sales_handler");assert active.bundle_sha==OLD
    files=active.as_bytes();perm=files["permission.yml"]
    assert perm.count(b"version: 90")==perm.count(b"replaces: sales_handler@89")==1
    files.update({"logic.py":logic,"test.py":test,
                  "permission.yml":perm.replace(b"version: 90",b"version: 91").replace(b"replaces: sales_handler@89",b"replaces: sales_handler@90")})
    evalqa=runpy.run_path(str(q/"regress.py"))["evaluate"]
    def block_net_or_process(event,args):
        if event.startswith(("socket.","subprocess.","os.system","os.startfile")):raise PermissionError("offline")
    sys.addaudithook(block_net_or_process)
    with tempfile.TemporaryDirectory(prefix="shop-retry-fixed-qa-") as td,contextlib.chdir(td):
        work=Path(td);d=work/"tools/sales_handler";d.mkdir(parents=True)
        for n,b in files.items():(d/n).write_bytes(b)
        (d/"forge.json").write_bytes(tv.canonical(dict(tool="sales_handler",version=91,sha256={n:sha(b) for n,b in files.items()})))
        expected=tv.read_version(d.parent,"sales_handler").bundle_sha
        for mode in ("fast","full"):
            args=dict(project=p,expected_manifest_sha256=PIN,scratch_root=work)
            o=evalqa(p/"rules/sales_rules.json",mode,handler="active",**args)
            c=evalqa(p/"rules/sales_rules.json",mode,handler=d,**args)
            assert c["handler_bundle_sha256"]==expected and c["cases"]==o["cases"]
            print(json.dumps(dict(check="legacy_tool_only",mode=mode,cases=c["cases"],original_fail=len(o["failed_case_ids"]),
                                 candidate_fail=len(c["failed_case_ids"]),new_fail=len(set(c["failed_case_ids"])-set(o["failed_case_ids"])),
                                 identical_reasons=c["failed_reasons"]==o["failed_reasons"],candidate_pass=bool(c["passed"]),
                                 wrong=c["wrong_issuances"],missing=c["missing_expected_issuances"],bundle=expected)),flush=True)
    assert tv.read_version(p/"tools","sales_handler").bundle_sha==OLD

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("candidate",type=Path)
    parser.add_argument("--logic-sha",required=True);parser.add_argument("--test-sha",required=True);arg=parser.parse_args()
    target=arg.candidate/"tools/sales_handler";raw=[(target/n).read_bytes() for n in ("logic.py","test.py")]
    if list(map(sha,raw))!=[arg.logic_sha,arg.test_sha]:raise ValueError("candidate identity differs")
    enc=lambda v:base64.b64encode(zlib.compress(v)).decode("ascii")
    prog=("import base64,zlib;d=lambda x:zlib.decompress(base64.b64decode(x));g={'__name__':'compare_only'};"
          f"exec(d({enc(Path(__file__).read_bytes())!r}),g);g['compare'](*map(d,{[enc(v) for v in raw]!r}))")
    sys.exit(subprocess.run(["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=5",
                             "aquarium",r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                            input=prog.encode("ascii"),timeout=100).returncode)
