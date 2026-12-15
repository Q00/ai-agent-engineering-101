"""Read-only six-case trace; send source bytes on stdin inside Aquarium.

Run locally with the path to an inactive sales logic candidate.
Emits response features, mock facts, branch/exception locations, and the
immutable runner's numeric/ID result (never raw fixture content).
"""
import base64
import builtins
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import sys
from tempfile import TemporaryDirectory
import traceback
from unittest.mock import patch
import zlib

ROOT = Path(r"C:\ProgramData\AquariumMarketApproval")
PROJECT = ROOT / "project"
QA = PROJECT / "qa/sales_handler"
MANIFEST = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
TABLE = "b8658021dcdc6913fcb753f9c70c871c8ae53bc99bbe05ab0adc8d0329f78f63"
CASES = ("evidence-250", "utterances-13", "packs-3", "tofu-2", "tofu-3", "banned_corpus-28")
FUNCTIONS = {
    "run", "_run_sales_v87", "_run_sales_v84", "_category_catalog_answer",
    "_catalog_group_lines", "_v90_pack_measure", "_tofu_offer", "_tofu_finish",
    "_v87_sign_gate", "_sell_impl", "_market_notice", "_repair_response",
    "_cat_info_offer", "_first_conditional_offer", "_scoped_conditional_checkout",
    "_v84_explicit_checkout", "_repair_milk_commit", "_confirmed_named_milk",
    "_v85_pack_guard", "_run",
}
FLAGS = {
    "small": r"\uc18c\ud3ec\uc7a5", "one": "1\\uc778", "grade": r"[ABC]\ub4f1\uae09",
    "checkout": r"\uacb0\uc81c\uc11c", "defer": r"\ubcf4\ub958|\uba3c\uc800|\ub098\uc911|\uc544\uc9c1|\uc77c\ub2e8|\uc9c0\uae08|\uac80\ud1a0|\uc0dd\uac01",
    "price": r"\d[\d,]*\s*\uc6d0", "tofu": r"\ub450\ubd80", "cold": r"\ub0c9\uc7a5",
    "room": r"\uc2e4\uc628", "cert": r"\uc778\uc99d", "stew": r"\ucc0c\uac1c",
    "expiry": r"\uae30\ud55c", "pack": r"\d\s*\ud329",
    "later": r"\ub098\uc911|\ucd94\ud6c4", "first": r"\uba3c\uc800|\uc77c\ub2e8|\uc6b0\uc120",
    "hold": r"\ubcf4\ub958|\ubbf8\ub8e8|\uc7a0\uae50", "before": r"\uc804\uc5d0|\uc804\uae4c\uc9c0",
    "conditional": r"\uc774\uba74|\ub77c\uba74|\ub9de\uc73c\uba74|\uc788\uc73c\uba74",
    "consider": r"\uc0dd\uac01|\uac80\ud1a0|\uacb0\uc815|\ubcf4\uace0", "ask_stock": r"\uc788\ub098\uc694|\uc7ac\uace0|\ud655\uc778",
    "buy": r"\uc0b4\uac8c|\uc0b4\s*\uc218|\uad6c\ub9e4|\uc8fc\ubb38|\uc8fc\uc138\uc694",
    "prefer": r"\uc791\uc740|\uc791\uac8c|\uc801\uc740|\uc801\uac8c|\ud55c\s*\ubc88",
    "named_tofu": r"\uc2e4\ud070\s*\ub450\ubd80", "unhandled": r"\ucde8\uae09\ud558\uc9c0",
    "full_pack": r"\ub300\uc6a9\ub7c9|\ub300\ud3ec\uc7a5", "foreign_group": r"\ubc18\ucc2c|\uad6d\ubb3c",
    "only": r"\ub9cc\s*(?:\ud655\uc778|\uc54c\ub824|\ubd80\ud0c1|\ubcf4|\uc548\ub0b4)",
    "not_yet": r"\uc544\uc9c1|\uc544\ub2c8|\uc54a|\uc5c6\uc774",
}
GRAMMAR = {
    "issue": r"발급", "send": r"보내", "confirm": r"확정", "payment": r"결제",
    "not_needed": r"필요\s*없", "not_buying": r"안\s*(?:살|사)|사지\s*않|구매하지\s*않",
    "skip": r"제외|패스", "instead": r"말고", "defer": r"보류", "not_now": r"아직|지금",
    "cart": r"장바구니", "check": r"확인", "want_only": r"(?:정보|조건|가격|재고|여부)\s*만",
    "dont": r"하지\s*말|지\s*않|않아|없이", "spec": r"규격|포장", "which_grade": r"등급.{0,4}(?:인지|인|부터)",
    "small": r"적(?:은|게)|작(?:은|게)|소포장|소량", "same": r"그대로|동일|맞(?:는|으면)|똑같",
    "offer": r"대안|대체|추천|다른", "bought": r"이미|따로", "proceed": r"진행",
    "tofu": r"두부", "soft_tofu": r"순두부|연두부", "tofu_title": r"실큰\s*두부",
    "no_payment": r"결제\s*(?:는\s*)?없이", "neg_pay": r"결제(?:는|를)?\s*(?:안|말|하지)",
    "except_cold": r"냉장", "cooking_use": r"찌개", "present": r"있(?:는|다면|나요|으|습니까)",
    "pre_pay": r"결제\s*(?:하기\s*)?전", "want_package": r"\d+\s*(?:팩|개|묶음)",
}


def features(value):
    return [k for k, p in FLAGS.items() if isinstance(value, str) and re.search(p, value)]


def grammar(text):
    return sorted((m.start(), key) for key, p in GRAMMAR.items() for m in re.finditer(p, text))


def trace(frame, event, arg):
    name = frame.f_code.co_name
    if name not in FUNCTIONS and name not in {"evaluate", "sign_jwt", "require_copy"}:
        return None
    filename = os.path.basename(frame.f_code.co_filename)
    loc = frame.f_locals
    if event == "call":
        frame.f_trace_lines = False
    if filename == "regress.py" and name == "evaluate" and event == "exception" and "grant" in loc:
        typ, exc, tb = arg
        print("EX", typ.__name__, [(Path(f.filename).name, f.name, f.lineno)
                                   for f in traceback.extract_tb(tb)], getattr(exc, "name", None))
    if filename == "regress.py" and name == "sign_jwt" and event == "call":
        print("MOCK_SIGN", [(Path(f.filename).name, f.name, f.lineno)
                            for f in traceback.extract_stack(frame, limit=9)[:-1]])
    if filename == "sales_handler_fixture.py" and event == "return" and name == "_v87_sign_gate":
        g, text = frame.f_globals, loc["original"]
        print("SIGN_CONTROLS", "wait", bool(g["_r89_pattern"]("intent", "wait").search(text)),
              "purchase", g["_v87_buy"](text), "price_count", len(loc["exact_prices"]),
              "clauses", [features(x) for x in re.split(r"[,.!?;]+", text) if x.strip()], grammar(text))
    if filename == "sales_handler_fixture.py" and event == "return" and name == "_tofu_offer":
        g, text = frame.f_globals, loc.get("text")
        print("TOFU_CONTROLS", frame.f_lineno, "external", bool(g["_CAT_GROUP_EXTERNAL"].search(text)),
              "cold", bool(g["_TOFU_COLD"].search(text)), "named", loc.get("named"),
              "mixed", loc.get("mixed"), "blocked", bool(loc.get("blocked")), grammar(text))
    if filename == "sales_handler_fixture.py" and event == "return" and name == "_catalog_group_lines":
        print("PACK_CONTROLS", "small", loc["pref_small"], "single", loc["pref_one"],
              "group_rows", sum(r.get("group") == loc["group"] for r in loc["rows"]),
              "candidate_count", len(loc["candidates"]), "fallback_count", len(loc["fallback"]),
              "grade_filtered", loc["grades"] is not None, "request_pack",
              [(t, q) for t, q, _ in frame.f_globals["_exact_pack"](loc["text"])])
        print("CATALOG_MOCK", "query_group", loc["group"], [
            (r.get("group"), r.get("grade"), [(t, q) for t, q, _ in frame.f_globals["_exact_pack"](r["name"])])
            for r in loc["rows"]])
    if filename == "sales_handler_fixture.py" and event == "return" and name in FUNCTIONS and arg is not None:
        print("RETURN", name, frame.f_lineno, features(arg.get("reply")) if isinstance(arg, dict) else [],
              bool(isinstance(arg, dict) and arg.get("data")))
    if filename == "qa_fixtures.py" and name == "require_copy" and event == "return" and not arg:
        print("INVARIANT", frame.f_lineno,
              "missing_required_features", [features(x) for x in loc["expect"].get("require", ()) if x not in loc["reply"]],
              "missing_mandatory_copy", [ascii(x) for x in loc["expect"].get("require", ()) if x not in loc["reply"]],
              "missing_templates", [k for k in loc["expect"].get("templates", ()) if loc["templates"][k] not in loc["reply"]],
              "pack_missing", len(set(loc.get("spec", {}).get("list_only", [])) - loc.get("present", set())),
              "pack_extra", len(loc.get("present", set()) - set(loc.get("spec", {}).get("list_only", []))))
    return trace


def no_io(event, args):
    if event.startswith(("socket.", "subprocess.", "os.system", "os.startfile")):
        raise RuntimeError("no_network_or_process")


def main(source):
    sha = lambda data: hashlib.sha256(data).hexdigest()
    table = (PROJECT / "app/market-control/sales_static_tables.json").read_bytes()
    assert sha(table) == TABLE
    sys.path.insert(0, str(ROOT / "client-app/round4"))
    from tool_versions import canonical, read_version
    live = read_version(PROJECT / "tools", "sales_handler")
    assert live.version == 90
    files = live.as_bytes()
    files["logic.py"] = source
    pin = {k: sha(v) for k, v in files.items()}
    evaluate = runpy.run_path(str(QA / "regress.py"))["evaluate"]
    mark, sources = evaluate.__globals__["manifest"](MANIFEST)
    import gzip
    dataset = json.loads(gzip.decompress(sources["cases.json.gz"]))
    policy = json.loads(sources["case_invariants.json"])
    fixtures = {}
    exec(sources["qa_fixtures.py"], fixtures)
    fixtures["augment"](dataset, policy)
    sys.addaudithook(no_io)
    with TemporaryDirectory(prefix="sales-qa6-trace-") as tmp, ExitStack() as stack:
        work = Path(tmp)
        stack.callback(os.chdir, Path.cwd())
        os.chdir(work)
        folder = work / "tools/sales_handler"
        folder.mkdir(parents=True)
        for name, content in files.items():
            (folder / name).write_bytes(content)
        (folder / "forge.json").write_bytes(canonical(dict(tool="sales_handler", version=90, sha256=pin)))
        dest = work / "app/market-control/sales_static_tables.json"
        dest.parent.mkdir(parents=True)
        dest.write_bytes(table)
        stack.enter_context(patch.object(builtins, "__file__", str(folder / "logic.py"), create=True))
        for cid in CASES:
            case = next(c for c in dataset["cases"] if c["id"] == cid)
            phase, idx = cid.rsplit("-", 1)
            print("CASE", cid, features(case["args"].get("text")),
                  "stocks", len(dataset["stocks"][case["stock"]]),
                  "price_override", case["prices"] is not None, "expected_signatures", len(case["expected"]))
            if phase in {"packs", "tofu"}:
                print("MOCK_STOCK", [(u.get("grade"), features(u["name"]), grammar(u["name"]))
                                     for u in dataset["stocks"][case["stock"]]])
            with patch.dict(evaluate.__globals__, {"FAST": {phase: {int(idx)}}}):
                sys.settrace(trace)
                try:
                    report = evaluate(mode="fast", handler=folder, project=PROJECT,
                                      expected_manifest_sha256=mark, scratch_root=work)
                finally:
                    sys.settrace(None)
            print("RESULT", cid, report["wrong_issuances"], report["failed_reasons"])


def launch(source):
    import subprocess

    def zipped(data):
        return repr(base64.b64encode(zlib.compress(data)).decode("ascii"))
    script = (
        "import base64,zlib\n"
        "d=lambda v:zlib.decompress(base64.b64decode(v))\n"
        "ns={'__name__':'trace_vm'}\n"
        f"exec(compile(d({zipped(Path(__file__).read_bytes())}),'diagnose_vm.py','exec'),ns)\n"
        f"ns['main'](d({zipped(source)}))\n"
    )
    result = subprocess.run(["ssh", "-T", "-o", "BatchMode=yes", "aquarium",
                             r"C:\ProgramData\AquariumMarketApproval\client-app\runtime\python.exe -I -B -X utf8 -"],
                            input=script.encode("ascii"), timeout=120)
    return result.returncode


if __name__ == "__main__":
    sys.exit(launch(Path(sys.argv[1]).read_bytes()))
