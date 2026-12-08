"""Sales release QA candidate. Retain immutable oracle and replay data on Aquarium.

No production installation, queue, network calls from the QA process or wallet.
Only an explicitly selected inactive sales logic is tested. The real operator
QA directory, manifest and registry must remain unchanged throughout.
"""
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
import traceback
import zlib
from collections import Counter

QA = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
REGRESS = "c541249c66797a68a93687db2a53c01ce0e0833312fc4d7952f3717c6046fba6"
TABLE = "b8658021dcdc6913fcb753f9c70c871c8ae53bc99bbe05ab0adc8d0329f78f63"
BASE = "bb8fc2495472a0f6fdf5622fc3dbe0e7f518f83e0bc75bc33df0f2fa044ab826"
ROOT = Path(r"C:\ProgramData\AquariumMarketApproval")
CHECKS = ("passed", "cases", "wrong_issuances", "missing_expected_issuances", "expected_issuances",
          "matched_issuances", "banned_reply_count", "obsolete_pack_label_count", "elapsed_seconds")
FOCUS = ("evidence-250", "utterances-13", "packs-3", "tofu-2", "tofu-3", "banned_corpus-28")
sha = lambda b: hashlib.sha256(b).hexdigest()


def patched_harness(raw):
    if sha(raw) != REGRESS:
        raise ValueError("unknown_operator_runner")
    edits = (
        ('"qa_fixtures.py","case_invariants.json"}', '"qa_fixtures.py","case_invariants.json","sales_static_tables.json"}'),
        ('        scope={"__name__":"qa_candidate"}',
         '''        # Supply the same module file and read-only table layout as the verified sales tool.
        # Scratch-only: do not import the live candidate or change test/issuance expectations.
        deps=tmp/"qa_module"
        module=deps/"tools"/"sales_handler"/"logic.py"
        module.parent.mkdir(parents=True)
        module.write_bytes(logic)
        table=deps/"app"/"market-control"/"sales_static_tables.json"
        table.parent.mkdir(parents=True)
        table.write_bytes(sources["sales_static_tables.json"])
        scope={"__name__":"qa_candidate","__file__":str(module)}'''),
        ('            ns={"__name__":"qa_case"}', '            ns={"__name__":"qa_case","__file__":str(module)}'),
    )
    for old, new in edits:
        a, b = old.encode(), new.encode()
        if raw.count(a) != 1:
            raise ValueError("runner_anchor")
        raw = raw.replace(a, b, 1)
    compile(raw, "regress.py", "exec")
    return raw


def execute_on_vm(logic, expected_sha, mode):
    assert __debug__ and mode in ("fast", "full", "focus") and sha(logic) == expected_sha
    project = ROOT / "project"
    qa = project / "qa/sales_handler"
    mark = (qa / "manifest.sha256").read_bytes()
    assert sha(mark) == QA
    sys.path.insert(0, str(ROOT / "client-app/round4"))
    from tool_versions import read_version, canonical
    def live():
        s = read_version(project / "tools", "sales_handler")
        assert s.bundle_sha == BASE and json.loads((project / "logs/tool_registry.json").read_bytes()
                                                 )["active"]["sales_handler"]["bundle_sha"] == BASE
        return s
    s = live()
    orig = {}
    for line in mark.decode("ascii").splitlines():
        h, name = line.split("  ")
        assert Path(name).name == name
        orig[name] = (qa / name).read_bytes()
        assert sha(orig[name]) == h
    table = project / "app/market-control/sales_static_tables.json"
    table_data = table.read_bytes()
    assert sha(table_data) == TABLE
    rules = project / "rules/sales_rules.json"
    rules_sha = sha(rules.read_bytes())
    def guard(event, _):
        if event.startswith(("socket.", "subprocess.", "os.system", "os.startfile")):
            raise RuntimeError("network_process_forbidden")
    sys.addaudithook(guard)
    manifests = dict(orig, **{"regress.py": patched_harness(orig["regress.py"]), "sales_static_tables.json": table_data})
    qa_mark = "".join(f"{sha(b)}  {n}\n" for n, b in sorted(manifests.items())).encode("ascii")
    result = {}
    old = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="sales-qa6-") as td, contextlib.ExitStack() as ctx:
        t = Path(td)
        os.chdir(t)
        ctx.callback(os.chdir, old)
        harness = t / "qa"
        harness.mkdir()
        for n, b in manifests.items():
            (harness / n).write_bytes(b)
        (harness / "manifest.sha256").write_bytes(qa_mark)
        candidate = t / "candidate"
        candidate.mkdir()
        files = dict(s.as_bytes(), **{"logic.py": logic})
        for n, b in files.items():
            (candidate / n).write_bytes(b)
        (candidate / "forge.json").write_bytes(canonical({"tool": "sales_handler", "version": s.version,
                                                          "sha256": {n: sha(b) for n, b in files.items()}}))
        runner = runpy.run_path(str(harness / "regress.py"))["evaluate"]
        if mode == "focus":
            selected = {}
            for case in FOCUS:
                phase, num = case.rsplit("-", 1)
                selected.setdefault(phase, set()).add(int(num))
            # Diagnostic only. Full and fast invocations do not modify selection.
            runner.__globals__["FAST"] = selected
        out = runner(rules, "fast" if mode == "focus" else mode, handler=candidate, project=project,
                     expected_manifest_sha256=sha(qa_mark), scratch_root=t)
        result = {k: out[k] for k in CHECKS}
        expected_n = {"focus": 6, "full": 753, "fast": 57}[mode]
        assert result["cases"] == expected_n
        result["tested_bundle"] = out["handler_bundle_sha256"]
        result["reasons"] = dict(Counter(r for rs in out["failed_reasons"].values() for r in rs))
        result["failed_ids"] = out["failed_case_ids"][:16]
    live()
    assert sha((qa / "manifest.sha256").read_bytes()) == QA and sha(rules.read_bytes()) == rules_sha
    assert sha(table.read_bytes()) == TABLE
    return dict(mode=mode, official_qa_unchanged=QA, qa_candidate=sha(qa_mark), rules_sha=rules_sha,
                logic=expected_sha, result=result)


def launch(path, mode):
    raw = path.read_bytes()
    enc = lambda b: repr(base64.b64encode(zlib.compress(b)).decode("ascii"))
    script = (
        "import json,base64,zlib,contextlib,os,traceback,sys,datetime\n"
        "d=lambda b:zlib.decompress(base64.b64decode(b));ns={'__name__':'qa_driver'}\n"
        "try:\n with open(os.devnull,'w') as f,contextlib.redirect_stdout(f),contextlib.redirect_stderr(f):\n"
        f"  exec(compile(d({enc(Path(__file__).read_bytes())}),'validate.py','exec'),ns)\n"
        f"  r=ns['execute_on_vm'](d({enc(raw)}),{sha(raw)!r},{mode!r})\n"
        "except Exception as e:\n r={'error':type(e).__name__,"
        "'where':[(os.path.basename(f.filename),f.name,f.lineno) for f in traceback.extract_tb(e.__traceback__)[-5:]]}\n"
        "r['finished_kst']=datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat(timespec='seconds')\n"
        "print(json.dumps(r,ensure_ascii=True));sys.exit(0 if r.get('result',{}).get('passed') is True else 1)\n"
    )
    z = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6", "aquarium",
                        r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                       input=script.encode("ascii"), capture_output=True, timeout=600)
    if z.stdout.strip():
        print(json.dumps(json.loads(z.stdout), ensure_ascii=True))
    return z.returncode


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logic", type=Path)
    parser.add_argument("mode", choices=("fast", "full", "focus"))
    args = parser.parse_args()
    sys.exit(launch(args.logic, args.mode))
