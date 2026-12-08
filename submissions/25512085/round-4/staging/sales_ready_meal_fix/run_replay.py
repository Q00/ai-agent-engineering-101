"""Explicitly run the labelled no-wallet test on Aquarium; only return aggregates."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import zlib

import build_candidate as builder


def main():
    d = builder.ROUND / "staging/supply_batch_v5_preparation"
    enc = lambda raw: base64.b64encode(zlib.compress(raw)).decode("ascii")
    files = {f.name: enc(f.read_bytes()) for f in (d / "source").iterdir() if f.is_file()}
    fixed = builder.fixed(builder.SOURCE.read_bytes())
    script = (
        "import base64,json,zlib,os,contextlib,sys,datetime,traceback\n"
        "dec=lambda s:zlib.decompress(base64.b64decode(s));ns={}\n"
        "try:\n"
        " with open(os.devnull,'w') as sink,contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):\n"
        f"  exec(compile(dec({enc((d/'replay_vm.py').read_bytes())!r}),'replay_vm.py','exec'),ns)\n"
        f"  r=ns['main']({{k:dec(v) for k,v in {files!r}.items()}},fixed_sales=dec({enc(fixed)!r}))\n"
        "except Exception as exc:\n"
        " r={'passed':False,'execution_error':type(exc).__name__,"
        "'trace_positions':[(os.path.basename(f.filename), f.lineno) for f in traceback.extract_tb(exc.__traceback__)[-6:]]}\n"
        "r['finished_kst']=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='seconds')\n"
        "print(json.dumps(r,ensure_ascii=True));sys.exit(0 if r['passed'] else 1)\n"
    )
    run = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "aquarium",
                          r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                         input=script.encode("ascii"), capture_output=True, timeout=600)
    if run.stdout.strip():
        print(json.dumps(json.loads(run.stdout), ensure_ascii=True))
    else:
        print("No aggregate returned; SSH exit:", run.returncode)
    return run.returncode


if __name__ == "__main__":
    sys.exit(main())
