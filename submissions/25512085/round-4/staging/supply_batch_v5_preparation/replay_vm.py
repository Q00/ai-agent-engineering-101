"""Validation only. Run on Aquarium via a trusted launcher in isolated Python.

main(candidate) accepts the three public candidate byte strings. No approval
files, operational writes, customer output, real wallets or network clients.
Uses the original 300 labelled QA cases, matched to 300 distinct talk texts.
"""
import collections
import contextlib
import copy
import gzip
import itertools
import json
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
import traceback
import uuid
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(r"C:\ProgramData\AquariumMarketApproval")
QA = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
CURRENT = {"sales_handler": (90, "bb8fc2495472a0f6fdf5622fc3dbe0e7f518f83e0bc75bc33df0f2fa044ab826"),
           "supply_batch": (4, "374553ee5d3ab314344f70eab4be3ac2c158d8b2c7800715305f059706a8259c"),
           "supply_stock": (8, "364c5e329a96e10bc6cb25e9a79c44e69b70cac7eb8cc1826663bf3af8b38198")}
CANDIDATE = "f550577cb34526a72d5051870db8e7170d99ab05709149e95632a9c61e137614"


def check(value, label):
    if not value:
        raise ValueError(label)


def main(candidate, *, diagnose_case=None):
    project = ROOT / "project"
    sys.path.insert(0, str(ROOT / "client-app/round4"))
    import agent_kit
    import tool_versions as tv
    import forge_runner
    qa = project / "qa/sales_handler"
    check(tv.digest((qa / "manifest.sha256").read_bytes()) == QA, "manifest_pin")
    for line in (qa / "manifest.sha256").read_text("ascii").splitlines():
        h, f = line.split("  ")
        check(Path(f).name == f and tv.digest((qa / f).read_bytes()) == h, "qa_file_pin")
    regress = runpy.run_path(str(qa / "regress.py"))
    _, src = regress["manifest"](QA)
    data = json.loads(gzip.decompress(src["cases.json.gz"]))
    cases = [c for c in data["cases"] if c["id"].rsplit("-", 1)[0] == "original"]
    texts = {c["args"]["text"] for c in cases}
    check(len(cases) == len(texts) == 300, "case_count")
    inputs = {}
    with (project / "logs/talk.jsonl").open("rb") as stream:
        for line in stream:
            try:
                r = json.loads(line)
            except ValueError:
                continue
            t = r.get("text")
            if r.get("handler_tool") == "sales_handler" and isinstance(t, str) and t in texts:
                inputs.setdefault(t, t)
    check(len(inputs) == 300, "real_text_coverage")
    if diagnose_case is not None:
        cases = [c for c in cases if c["id"] == diagnose_case]
        check(len(cases) == 1, "diagnostic_case")
    def active():
        reg = json.loads((project / "logs/tool_registry.json").read_bytes())["active"]
        result = {}
        for name, (ver, wanted) in CURRENT.items():
            snap = tv.read_version(project / "tools", name)
            check((snap.version, snap.bundle_sha) == (ver, wanted)
                  and reg[name]["bundle_sha"] == wanted, "operating_pin")
            result[name] = snap.as_bytes()
        return result
    base = active()
    check(set(candidate) == set(tv.FILES), "candidate_files")
    def manifest(files, name, ver):
        h = {f: tv.digest(b) for f, b in files.items()}
        return tv.canonical(dict(tool=name, version=ver, sha256=h)), tv.digest(
            tv.canonical(dict(name=name, version=ver, sha256=h)))
    check(manifest(candidate, "supply_batch", 5)[1] == CANDIDATE, "candidate_pin")
    rules = (project / "rules/sales_rules.json").read_bytes()
    static = (project / "app/market-control/sales_static_tables.json").read_bytes()
    permitted = {"logs/talk.jsonl", "sales_handler_rules.json", "policy.json",
                 "app/promo/posted_history.json", "app/market-control/shop_catalog.json",
                 "app/market-control/shop_category_map.json", "data/catalog-map/latest.json"}
    counts = collections.Counter()
    failed = []
    locations = []
    old = Path.cwd()
    with tempfile.TemporaryDirectory(prefix="supply-v5-replay-") as temp, contextlib.ExitStack() as stack:
        sandbox = Path(temp).resolve()
        stack.callback(os.chdir, old)
        stack.enter_context(patch.object(agent_kit, "log", lambda *a: None))
        def no_net(event, args):
            if event.startswith(("socket.", "subprocess.", "os.system", "os.startfile")):
                raise RuntimeError("no_network_or_process")
        sys.addaudithook(no_net)
        sides = []
        for ver in (4, 5):
            root = sandbox / str(ver)
            (root / "logs").mkdir(parents=True)
            for n, (v, want) in CURRENT.items():
                files = base[n]
                if n == "supply_batch" and ver == 5:
                    files, v, want = candidate, 5, CANDIDATE
                folder = root / "tools" / n
                folder.mkdir(parents=True)
                for f, b in files.items():
                    (folder / f).write_bytes(b)
                mf, sha = manifest(files, n, v)
                check(sha == want, "clone_pin")
                (folder / "forge.json").write_bytes(mf)
            box = agent_kit.Toolbox(root, {}, rescan_interval=0)
            check(not box.warnings and box.handler("a2a") == "sales_handler" and
                  box.activation["supply_batch"]["bundle_sha"] == (CANDIDATE if ver == 5 else CURRENT["supply_batch"][1]),
                  "route_registry")
            codepath = root / "tools/sales_handler/logic.py"
            sides.append((root, box, compile(codepath.read_bytes(), str(codepath), "exec"), str(codepath)))
        class Wallet(regress["FixtureKit"]):
            def pay(self, *a, **kw):
                counts["forbidden_pay_calls"] += 1
                raise AssertionError("pay_forbidden")
        for case in cases:
            expected = case["expected"]
            counts["expected_issue_turns"] += bool(expected)
            outputs = []
            for side, (root, box, code, filename) in zip(("v4", "v5"), sides):
                check(box.handler("a2a") == "sales_handler", "non_sales_route")
                storage = root / "turns" / case["id"]
                (storage / "logs").mkdir(parents=True)
                os.chdir(storage)
                for name, ref in case["files"].items():
                    check(name in permitted or (name.startswith("data/catalog-map/runs/") and
                          name.endswith("/catalog_map.json") and ".." not in Path(name).parts), "fixture_path")
                    value = data["blobs"][ref]
                    if isinstance(value, dict):
                        check(name == "logs/talk.jsonl", "blob_path")
                        value = "\n".join(data["log_lines"][i] for i in value["lines"]) + "\n"
                    if name.endswith("/shop_catalog.json"):
                        obj = json.loads(value)
                        obj["generated_at"] = case["now"]
                        value = json.dumps(obj, ensure_ascii=False)
                    dest = Path(name)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_text(value, encoding="utf-8")
                for name, raw in [("rules/sales_rules.json", rules), ("app/market-control/sales_static_tables.json", static)]:
                    dst = Path(name)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(raw)
                ns = {"__name__": "sales_replay", "__file__": filename}
                wallet = Wallet()
                try:
                    exec(code, ns)
                    regress["mock"](data["blobs"], data["stocks"], ns, case)
                    ids = itertools.count(1)
                    ns["uuid"] = SimpleNamespace(uuid4=lambda: uuid.UUID(int=next(ids)))
                    args = copy.deepcopy(case["args"])
                    args["text"] = inputs[args["text"]]
                    with patch("time.time", return_value=case["now"]):
                        result = ns["run"](args, wallet)
                    signed = [{k: p.get(k) for k in ("item", "unit", "claim", "price")} for p in wallet.signed]
                    consistent = bool((result.get("data") or {}).get("checkout_jwt")) == bool(signed)
                    wrong = bool(signed and signed != expected) or not consistent
                    missing = bool(expected and signed != expected)
                    counts[side + "_wrong"] += wrong
                    counts[side + "_missing"] += missing
                    counts[side + "_mock_signatures"] += len(signed)
                    counts[side + "_completed_turns"] += 1
                    if wrong or missing:
                        failed.append([case["id"], side, "issuance"])
                    outputs.append((result, wallet.signed))
                except Exception as exc:
                    counts[side + "_errors"] += 1
                    failed.append([case["id"], side, type(exc).__name__])
                    if len(locations) < 2:
                        frames = [(f.lineno, f.name) for f in traceback.extract_tb(exc.__traceback__)
                                  if f.filename == filename]
                        var = re.search(r"local variable '([A-Za-z_][A-Za-z0-9_]{0,60})'", str(exc)) if isinstance(exc, UnboundLocalError) else None
                        locations.append(dict(case=case["id"], side=side, sales_frames=frames[-4:],
                                              local_variable=var[1] if var else None))
                    outputs.append(None)
            if None not in outputs:
                counts["matched_turns"] += outputs[0] == outputs[1]
                counts["checkout_differences"] += (outputs[0][1] != outputs[1][1] or
                    outputs[0][0].get("data") != outputs[1][0].get("data"))
    active()
    check(rules == (project / "rules/sales_rules.json").read_bytes() and static ==
          (project / "app/market-control/sales_static_tables.json").read_bytes(), "inputs_changed")
    keys = ("expected_issue_turns", "v4_completed_turns", "v5_completed_turns",
            "v4_mock_signatures", "v5_mock_signatures", "v4_wrong", "v5_wrong",
            "v4_missing", "v5_missing", "v4_errors", "v5_errors", "matched_turns",
            "checkout_differences", "forbidden_pay_calls")
    passed = not failed and counts["matched_turns"] == 300 and not counts["forbidden_pay_calls"]
    return dict(passed=passed, diagnostic_only=diagnose_case is not None,
                pins={"candidate": CANDIDATE, "sales": CURRENT["sales_handler"][1], "qa": QA,
                "rules": tv.digest(rules), "tables": tv.digest(static)}, real_distinct_turns=len(cases),
                counts={k: counts[k] for k in keys}, failed_case_ids=failed[:12], first_error_locations=locations)
