"""Read-only 300-turn VM comparison using the published, QA6-corrected handler."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import zlib

SALES = "1ba046b5b821c5b208ab547828c661991e6a9e25d7fa80bd30d73e0259455626"


def main():
    root = Path(__file__).resolve().parent
    enc = lambda b: base64.b64encode(zlib.compress(b)).decode("ascii")
    files = {n: enc((root / "source" / n).read_bytes()) for n in ("logic.py", "permission.yml", "test.py")}
    # Keep historical replay defaults intact. Both arms must read the real
    # checked-in-use sales bytes through active() on the VM, not a local override.
    script = f"""import base64,contextlib,datetime,json,os,sys,zlib
d=lambda x:zlib.decompress(base64.b64decode(x))
ns={{}}
try:
 with open(os.devnull,'w') as sink,contextlib.redirect_stdout(sink),contextlib.redirect_stderr(sink):
  exec(compile(d({enc((root / 'replay_vm.py').read_bytes())!r}),'replay_vm.py','exec'),ns)
  ns['CURRENT']['sales_handler']=(90,{SALES!r})
  r=ns['main']({{k:d(b) for k,b in {files!r}.items()}})
 out={{k:r[k] for k in ('passed','pins','real_distinct_turns','counts')}}
except Exception as exc:
 out={{'passed':False,'execution_error':type(exc).__name__}}
out['finished_kst']=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='seconds')
print(json.dumps(out));sys.exit(0 if out['passed'] else 1)"""
    result = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                             "-o", "ConnectTimeout=8", "aquarium",
                             r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                            input=script.encode("ascii"), capture_output=True, timeout=600)
    print(json.dumps(json.loads(result.stdout)) if result.stdout.strip() else f"No report; SSH exit {result.returncode}")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
