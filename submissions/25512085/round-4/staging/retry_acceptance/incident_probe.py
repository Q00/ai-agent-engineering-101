"""Replay only the incident's retry wording, on Aquarium, with a purely synthetic reservation."""
import argparse
import asyncio
import base64
import contextlib
import datetime
import hashlib
import io
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import zlib

HERE=Path(__file__).resolve().parent if "__file__" in globals() else None
def remote(blobs):
    r=Path(r"C:\ProgramData\AquariumMarketApproval");p=r/"project"
    ts=datetime.datetime(2026,12,11,17,20,20).timestamp()
    matches=[]
    with (p/"logs/talk.jsonl").open("rb") as f:
        for line in f:
            try:x=json.loads(line)
            except ValueError:continue
            if isinstance(x,dict) and int(x.get("ts",0))==ts and x.get("by")=="mind":
                matches.append(x.get("text"))
    assert len(matches)==1 and isinstance(matches[0],str)
    runner=(r/"client-app/round4/forge_runner.py").read_bytes()
    assert hashlib.sha256(runner).hexdigest()=="47b1ef002da564b60596a8913f8efd733ce696dd04e2743776be52e28df59064"
    sys.path.insert(0,str(r/"client-app/round4"))
    with tempfile.TemporaryDirectory(prefix="reserved-retry-probe-") as td:
        root=Path(td)
        for n,b in blobs.items():
            f=root/n;f.parent.mkdir(parents=True,exist_ok=True);f.write_bytes(b)
        cand=root/"candidate";(cand/"kit/forge_runner.py").write_bytes(runner)
        fn=runpy.run_path(str(root/"staging/retry_acceptance/check_http.py"))["run"]
        captured=io.StringIO()
        with contextlib.redirect_stdout(captured),contextlib.redirect_stderr(io.StringIO()):
            ok=asyncio.run(fn(cand,root/"isolated",initial_retry=matches[0]))
        first=json.loads(captured.getvalue().splitlines()[0])
        print(json.dumps(dict(check="17:20 customer wording, synthetic prior attachment and hold",
                              kit_sha=hashlib.sha256(blobs["candidate/kit/agent_kit.py"]).hexdigest(),
                              **{n:first[n] for n in ("ok","points_to_original","new_signatures","new_artifacts","expiry_delta")},
                              both_forms_passed=ok,live_customer_calls=0)))
        return ok

if __name__=="__main__":
    parser=argparse.ArgumentParser();parser.add_argument("candidate",type=Path);args=parser.parse_args()
    blobs={}
    for n in ("kit/agent_kit.py","tools/sales_handler/logic.py","tools/sales_handler/test.py"):
        blobs["candidate/"+n]=(args.candidate/n).read_bytes()
    for n in ("retry_acceptance/check_http.py","quote_only_release/verify_offline.py","quote_only_release/build_candidate.py"):
        blobs["staging/"+n]=(HERE.parent/n).read_bytes()
    enc=lambda b:base64.b64encode(zlib.compress(b)).decode("ascii")
    cmd=("import base64,zlib,sys;d=lambda t:zlib.decompress(base64.b64decode(t));g={'__name__':'offline_operator'};"
         f"exec(d({enc(Path(__file__).read_bytes())!r}),g);"
         f"sys.exit(int(not g['remote']({{k:d(v) for k,v in { {n:enc(b) for n,b in blobs.items()}!r}.items()}})))")
    sys.exit(subprocess.run(["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=4",
                             "aquarium",r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                            input=cmd.encode("ascii"),timeout=45).returncode)
