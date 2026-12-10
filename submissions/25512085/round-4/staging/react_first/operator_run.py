"""Aquarium operator QA entry point. No publishing, wallet, customer transport or service control."""
import argparse
import contextlib
from hashlib import sha256
import io
import json
from pathlib import Path
import runpy
import sys

PIN = "__QA_MANIFEST_PIN__"  # frozen in run.py by the operator installer
ROOT = Path(__file__).resolve().parent


def verified():
    if not __debug__:
        raise ValueError("QA requires assertions enabled")
    raw = (ROOT / "manifest.json").read_bytes()
    if sha256(raw).hexdigest() != PIN:
        raise ValueError("QA manifest mismatch")
    meta = json.loads(raw)
    blobs = {}
    for name, digest in meta["sha256"].items():
        if Path(name).name != name:
            raise ValueError("Invalid manifest path")
        blobs[name] = (ROOT / name).read_bytes()
        if sha256(blobs[name]).hexdigest() != digest:
            raise ValueError("QA file hash mismatch: " + name)
    return meta, blobs


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", choices=("flow","corpus"), default="flow")
    selection = parser.parse_args().check
    meta, blobs = verified()
    if selection == "corpus":
        # The adapter exposes aggregate coverage only. No case text leaves Aquarium.
        qa_dir = Path(r"C:\ProgramData\AquariumMarketApproval\project\qa\sales_handler")
        counts = runpy.run_path(str(ROOT/"corpus_contract.py"),run_name="react_corpus_module")["inventory"](qa_dir)
        print(json.dumps(counts,ensure_ascii=True))
        return
    scope = {"__name__":"reviewed_flow"}
    exec(compile(blobs["flow.py"],"flow.py","exec"),scope)
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        scope["shadow"](*(blobs[n] for n in ("candidate_kit.py","candidate_logic.py","candidate_test.py",
                                            "fixture.py","builder.py")))
    result, identity = [json.loads(line) for line in buffer.getvalue().splitlines()]
    if (result["passed"] is not True or identity["shadow_qa"] != "PASS"
            or result["final_replies"] != 6 or result["auto_sales_calls"] != 0
            or identity["kit"] != meta["candidate_kit"] or identity["bundle"] != meta["candidate_bundle"]):
        raise ValueError("Incomplete release-pair result")
    print(json.dumps(dict(check="sales_react_v1/flow", qa_manifest=PIN, candidate_bundle=identity["bundle"],
                          candidate_kit=identity["kit"], legacy_753_run=False, **result)))


if __name__ == "__main__":
    main()
