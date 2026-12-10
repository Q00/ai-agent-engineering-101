"""One isolated two-turn model smoke, using only synthetic messages and scratch files."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

MODEL = "gpt-5.6-terra"


def measure(kit_dir, kit_file, logic, test, exe=None):
    harness = runpy.run_path(str(Path(__file__).with_name("react_timing.py")))
    if exe is None:
        return harness["bench"](kit_dir, kit_file, logic, test)
    exe = Path(exe).resolve(strict=True)
    errors = []
    with tempfile.TemporaryDirectory(prefix="codex-synthetic-input-") as td:
        def complete(messages, timeout):
            # Do not inherit model keys, project env or the production bridge.
            env = {k:os.environ[k] for k in ("SystemRoot","PATH","TEMP","TMP","USERPROFILE",
                    "LOCALAPPDATA","APPDATA","HOMEDRIVE","HOMEPATH","ProgramData") if k in os.environ}
            args = [str(exe),"exec","--ignore-user-config","--ignore-rules","--ephemeral",
                    "--skip-git-repo-check","--disable","shell_tool","--disable","unified_exec",
                    "--disable","apps","-s","read-only","-m",MODEL,"-c",'model_reasoning_effort="low"',
                    "-C",td,"-"]
            prefix = ("Simulate the next assistant response in this synthetic shop conversation. "
                      "Do not use any CLI tools or inspect the computer. Return only one JSON object with "
                      "action and args. Omit thought. Use only the data below.\n")
            try:
                proc = subprocess.run(args,cwd=td,env=env,input=prefix+json.dumps(messages,ensure_ascii=False),
                                      timeout=timeout,encoding="utf-8",errors="replace",capture_output=True)
            except subprocess.TimeoutExpired:
                errors.append("timeout")
                raise harness["StopTurn"]()
            if proc.returncode:
                text = proc.stderr.casefold()
                errors.append("model unavailable" if "model" in text and
                              any(s in text for s in ("not supported","not available","not found","does not exist"))
                              else "quota" if "usage limit" in text else "CLI exit " + str(proc.returncode))
                raise harness["StopTurn"]()
            return proc.stdout.strip()
        result = harness["bench"](kit_dir,kit_file,logic,test,complete)
    return dict(result, requested_model=MODEL, effort="low", transport="local ephemeral CLI, not shop bridge", errors=errors)


if __name__ == "__main__":
    # kit_dir with usual dependencies; path to the exact candidate kit, logic and tests
    kit_dir, kit_file, logic, test, *exe = sys.argv[1:]
    result = measure(kit_dir, kit_file, Path(logic).read_bytes(), Path(test).read_bytes(), *exe)
    print(json.dumps(result, ensure_ascii=True))
