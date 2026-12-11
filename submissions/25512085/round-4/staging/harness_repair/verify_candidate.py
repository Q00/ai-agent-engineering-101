"""Verify a complete, reproducible overlay offline; never launch the shop."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from build_candidate import HERE, files


def verify(folder):
    def check_files():
        sums = {}
        for name, expected in files().items():
            actual = (folder / name).read_bytes()
            if actual != expected:
                raise ValueError(f"not the expected candidate: {name}")
            sums[name] = hashlib.sha256(actual).hexdigest()
        return sums
    checks = {}
    hashes = check_files()
    print(json.dumps({"candidate":hashes, "python":sys.version.split()[0]}), flush=True)
    # The HTTP fixtures need only loopback; never inherit provider credentials
    # or proxy routes from the operator's session.
    env = {k:os.environ[k] for k in ("PATH","SYSTEMROOT","WINDIR","TEMP","TMP","LOCALAPPDATA",
                                     "USERPROFILE","APPDATA","COMSPEC","PATHEXT") if k in os.environ}
    env["NO_PROXY"] = "localhost,127.0.0.1,::1"
    for name in ("test_react.py","test_model_fix.py","test_policy_fix.py","test_real_policy_worker.py",
                 "test_service_exit.py"):
        checks[name] = subprocess.run([sys.executable,"-B","-X","utf8",HERE/name,
                                       "--candidate", folder/"agent_kit.py","-v"],env=env).returncode
    check_files()
    print(json.dumps({"exit_codes":checks,"passed":not any(checks.values())}),flush=True)
    return int(any(checks.values()))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("candidate_directory",type=Path)
    sys.exit(verify(p.parse_args().candidate_directory.resolve(strict=True)))
