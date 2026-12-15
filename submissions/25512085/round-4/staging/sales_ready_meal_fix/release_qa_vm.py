"""Verify the exact inactive sales correction; never enqueue or publish.

Run inside Aquarium. The compatibility diagnostic only supplies module path
and static table bytes in scratch. It cannot replace an official gate result.
"""
import builtins
from collections import Counter
import contextlib
import hashlib
import json
from pathlib import Path
import os
import runpy
import sys
import tempfile
import traceback
from unittest.mock import patch

ROOT = Path(r"C:\ProgramData\AquariumMarketApproval")
QA = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
BASE = "bb8fc2495472a0f6fdf5622fc3dbe0e7f518f83e0bc75bc33df0f2fa044ab826"
FIX = "43356831beb79044c1c49d418b137d9e7cc0b6f006e4ca16c92e15ae31e37eb2"
CLONE = "c9b465170a74fc8e3d7c997457d70440d24fc6df07ecba354ab6f06efdeb449f"
TABLE = "b8658021dcdc6913fcb753f9c70c871c8ae53bc99bbe05ab0adc8d0329f78f63"
sha = lambda raw: hashlib.sha256(raw).hexdigest()


def main(fixed, *, baseline=False, focus=False):
    project = ROOT / "project"
    qa = project / "qa/sales_handler"
    assert __debug__ and sha(fixed) == FIX and sha((qa / "manifest.sha256").read_bytes()) == QA
    for line in (qa / "manifest.sha256").read_text("ascii").splitlines():
        digest, filename = line.split("  ")
        assert Path(filename).name == filename and sha((qa / filename).read_bytes()) == digest
    sys.path.insert(0, str(ROOT / "client-app/round4"))
    from tool_versions import read_version, canonical

    def active():
        snap = read_version(project / "tools", "sales_handler")
        reg = json.loads((project / "logs/tool_registry.json").read_bytes())["active"]
        assert reg["sales_handler"]["bundle_sha"] == snap.bundle_sha == BASE and snap.version == 90
        return snap.as_bytes()
    files = active()
    assert sha(files["logic.py"]) == "3a49f3e20509d0a8784d94ac191eb354f0da50d33e01a9ea7e4cca029cfa7503"
    if not baseline:
        files["logic.py"] = fixed
    tables = (project / "app/market-control/sales_static_tables.json").read_bytes()
    assert sha(tables) == TABLE
    rules = project / "rules/sales_rules.json"
    rules_sha = sha(rules.read_bytes())
    harness = runpy.run_path(str(qa / "regress.py"))
    pin = {f: sha(b) for f, b in files.items()}
    clone = BASE if baseline else CLONE
    assert sha(canonical({"name": "sales_handler", "version": 90, "sha256": pin})) == clone
    def no_io(event, args):
        if event.startswith(("socket.", "subprocess.", "os.system", "os.startfile")):
            raise RuntimeError("no_network_or_process")
    sys.addaudithook(no_io)
    result = {}
    old = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="ready-meal-release-") as tmp, contextlib.ExitStack() as stack:
        work = Path(tmp).resolve()
        stack.callback(os.chdir, old)
        os.chdir(work)
        folder = work / "tools/sales_handler"
        folder.mkdir(parents=True)
        for name, raw in files.items():
            (folder / name).write_bytes(raw)
        (folder / "forge.json").write_bytes(canonical(dict(tool="sales_handler", version=90, sha256=pin)))
        table = work / "app/market-control/sales_static_tables.json"
        table.parent.mkdir(parents=True)
        table.write_bytes(tables)
        six = ("evidence-250", "utterances-13", "packs-3", "tofu-2", "tofu-3", "banned_corpus-28")
        for mode in (six if focus else ("standard_full", "module_path_diagnostic_full")):
            with contextlib.ExitStack() as ctx:
                if mode != "standard_full":
                    if not focus and "error" not in result["standard_full"]:
                        break
                    ctx.enter_context(patch.object(builtins, "__file__", str(folder / "logic.py"), create=True))
                if focus:
                    # Isolate each failed release case as a diagnostic only.
                    # Keep case data, expected values and conditions from the pin.
                    phase, idx = mode.rsplit("-", 1)
                    ctx.enter_context(patch.dict(harness["evaluate"].__globals__,
                                                 {"FAST": {phase: {int(idx)}}}))
                try:
                    out = harness["evaluate"](rules, "fast" if focus else "full", handler=folder, project=project,
                                              expected_manifest_sha256=QA, scratch_root=work)
                    result[mode] = {k: out[k] for k in (
                        "passed", "cases", "wrong_issuances", "missing_expected_issuances", "expected_issuances",
                        "matched_issuances", "banned_reply_count", "obsolete_pack_label_count", "elapsed_seconds")}
                    bad = out["failed_reasons"]
                    result[mode].update(failed_cases=len(bad), reason_counts=dict(Counter(r for rs in bad.values() for r in rs)),
                                        sample_ids=out["failed_case_ids"][:10], reasons_by_id=dict(list(bad.items())[:12]))
                except Exception as exc:
                    result[mode] = {"passed": False, "error": type(exc).__name__,
                                    "location": [[Path(f.filename).name, f.name, f.lineno]
                                                 for f in traceback.extract_tb(exc.__traceback__)[-4:]]}
                    if isinstance(exc, NameError) and exc.name == "__file__":
                        result[mode]["missing_module_path"] = True
    active()
    assert rules_sha == sha(rules.read_bytes())
    return {"tested_logic": pin["logic.py"], "test_clone": clone, "focus_only": focus,
            "rules_sha": rules_sha, "checks": result}
