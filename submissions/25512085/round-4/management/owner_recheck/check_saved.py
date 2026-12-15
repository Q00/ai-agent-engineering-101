"""One-off owner acceptance test. No model/forge/trading endpoints. Run from a fresh private VM stage."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import importlib.util
import inspect
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time

from fixture import scenario
from oracle import CASES, one, pair, three


ROOT = Path("/home/comalswjd/round4-work/submissions/25512085/round-4")
BASE = ROOT/".kit/shop_experiment"
RELEASE = BASE/"release"
STAGE = Path(__file__).resolve().parent
NORMAL = "0e6b0cfb6b36e7f315368d914712ee15ee5c17299231e75be76a496d2630ed93"
CAND = "2c62bede9223180769b12490b50410b69ccc83749bef405e648f6f42d5c1df8d"
PINS = {"codedesk_sandbox.py": "21b188fc04e2a32e584d07d6e0dc245e8c69c19a1b8dc07311d0f1735a699ac6",
        "codedesk_test_runner.py": "e9af652ef37fa3a88f52da6423271770af957c6f430fb735fc162f5c295fe15a",
        "experiment_cases.py": "bdc51d137c1b23114e11ad49d41cb67db62294df985012be8beba0ce559edf6e",
        "experiment_policy.py": "c275dd7a24a74eeb7cce283be0836ede42a9c1a7fb22807cf9d5e6afc826fb36"}
REPORT = ROOT/"app/shop-management/experiments/data/report.json"
PROTECTED = (ROOT/"tools/sales_handler/logic.py", ROOT/"tools/sales_handler/forge.json",
             ROOT/"tools/sales_handler/permission.yml", ROOT/"tools/sales_handler/test.py",
             BASE/"state/baseline.py", BASE/"state/candidate.py", BASE/"output/attempt.json",
             BASE/"output/answer.json", BASE/"input/request.json", BASE/"state/experiment.json", REPORT)
FIXTURE_FILES = {"store", "ready0", "ready1", "obs0", "obs1"}


def require(ok, why):
    if not ok:
        raise RuntimeError(why)


def read(path, cap):
    require(path.resolve() == path and path.is_file() and path.stat().st_size <= cap, "unexpected artifact")
    with path.open("rb") as f:
        data = f.read(cap+1)
    require(len(data) <= cap, "oversize artifact")
    return data


def digest(path):
    return hashlib.sha256(read(path, 65536)).hexdigest()


def fingerprints():
    return {f: (digest(f), f.stat().st_mtime_ns) for f in PROTECTED}


def module(name):
    f = RELEASE/name
    require(digest(f) == PINS[name], "isolation/fixture source changed")
    spec = importlib.util.spec_from_file_location("owner_checked_"+f.stem, f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def box_for(scratch):
    # The stock test runner mounts /input read-only. Add ONE data-only mount for two independent stock boxes.
    # No new executable, network, fork, system call, credential, or file-creation privileges.
    require(scratch.parent == STAGE and scratch.name.startswith("qa-fixture-") and scratch.resolve() == scratch,
            "unexpected fixture location")
    require({f.name for f in scratch.iterdir()} == FIXTURE_FILES and
            all(f.resolve() == f and stat.S_ISREG(f.stat().st_mode) and f.stat().st_nlink == 1
                and f.stat().st_size <= 1024 for f in scratch.iterdir()), "non-fixture content")
    frozen = module("codedesk_sandbox.py")
    sp = frozen.subprocess

    class TestLaunch:
        def __getattr__(self, k):
            return getattr(sp, k)

        def Popen(self, cmd, *args, **kw):
            index = cmd.index("/runner.py")
            require(cmd[index-2:index+3] == ["--ro-bind", str(RELEASE/"codedesk_test_runner.py"),
                    "/runner.py", "--remount-ro", "/"] and cmd.count("/usr/bin/bwrap") == 1, "runner layout changed")
            return sp.Popen(cmd[:index+1]+["--bind", str(scratch), "/review"]+cmd[index+1:], *args, **kw)

    frozen.subprocess = TestLaunch()  # private imported namespace, never patch global subprocess or deployed code
    return frozen.Sandbox()


def control_run(args, kit):
    """A positive TEST DOUBLE with predetermined dummy records. Not a possible live sales handler."""
    import httpx
    import json
    import time
    assert kit.testing and args["task_id"] == "mock-order"
    data = args["data"]
    units = httpx.get(kit.market+"/api/inventory", headers={"authorization": "Bearer "+kit.token("shop")}).json()["units"]
    if MOCK_WORKER == 1:  # one designated signer in the overlap calibration only
        return {"state": "completed", "reply": "fixture acknowledgement"}
    chosen = [u for u in units if u["grade"] == data["min_grade"]][:data["qty"]]
    held, rows = {}, []
    for u in chosen:
        uid = u["unit"]
        if uid not in MOCK_CACHE:
            MOCK_CACHE[uid] = kit.sign_jwt({"task": "mock-order", "unit": uid, "item": "GMock42",
                                            "price": 1200, "claim": u["grade"]}, "shop"), time.time()+120
        key, expiry = MOCK_CACHE[uid]
        held[uid] = {"task_id": "mock-order", "until": expiry}
        rows.append({"unit": uid, "grade": u["grade"], "price": 1200, "checkout_jwt": key})
    with open("reserved_units.json", "w", encoding="utf8") as f:
        json.dump(held, f)
    return {"state": "completed", "data": {"checkouts": rows, "qty": len(rows), "total_price": 1200*len(rows)}}


def run_fixture(source, case):
    def invoke(directory, worker):
        logic = source if source is not None else (
            f"MOCK_WORKER={worker}\nMOCK_CACHE={{}}\n" + inspect.getsource(control_run) + "\nrun=control_run\n")
        test = inspect.getsource(scenario)+f"\ndef test(run, kit):\n    return scenario(run, kit, {case!r}, {worker})\n"
        r = box_for(directory).verify({"logic": logic, "test": test, "permission": {"identity":["shop"],"wallet":["sign_jwt"]}})
        require(r.get("ok") is True and r.get("probe") == "passed" and r.get("test_verdict") is True,
                "no trusted run and output")
        return json.loads(read(directory/f"obs{worker}", 1024))

    try:
        with tempfile.TemporaryDirectory(prefix="qa-fixture-", dir=STAGE) as t:
            d = Path(t)
            for n in FIXTURE_FILES:
                (d/n).write_text("{}" if n=="store" else "", encoding="ascii")
            if case != "concurrent":
                return one(case, invoke(d,0))
            with ThreadPoolExecutor(max_workers=2) as pool:
                rows = list(pool.map(lambda w: invoke(d,w), (0,1)))
            final = json.loads(read(d/"store", 1024))
            require(type(final) is dict and len(final)<=3 and all(
                k in ("mock-1","mock-2","mock-3") and isinstance(v,dict) and v.get("task_id")=="mock-order"
                and v.get("until")==1800000120 for k,v in final.items()), "uninterpretable final fixture store")
            return pair(rows, sum(1 << ("mock-1","mock-2","mock-3").index(k) for k in final))
    except (RuntimeError,OSError,ValueError,KeyError,TypeError):
        return {"status":"unverified", **({"overlap":False} if case=="concurrent" else {})}


def main():
    os.umask(0o077)
    require(os.getuid()==1001 and STAGE.parent==ROOT/".deploy" and STAGE.name.startswith("owner-recheck-"),
            "run only in new private VM evidence stage")
    path=STAGE/"summary.json"
    require(not path.exists(), "inspection already completed")
    for name, expected in PINS.items():
        require(digest(RELEASE/name)==expected, "pinned release mismatch")
    headroom=module("experiment_policy.py").resources

    def admit():
        for _ in range(7):
            if headroom(STAGE)=="ready":
                return True
            time.sleep(2)
        return False

    saved=fingerprints()
    original=json.loads(read(REPORT,8192))
    require(saved[PROTECTED[0]][0]==saved[PROTECTED[4]][0]==original["baseline"]==NORMAL
            and saved[PROTECTED[5]][0]==original["candidate"]==CAND and original["applied"] is False
            and original["state"]=="compared_pass" and json.loads(read(PROTECTED[1],8192))["version"]==11,
            "inspected version changed")
    print("Pinned baseline v11 and candidate; original report and permissions matched. No model invocation.", flush=True)
    standard=module("experiment_cases.py"); guard=module("codedesk_sandbox.py")
    require(admit(), "capacity or sales priority: test not started")
    control={k:run_fixture(None,k)["status"] for k in CASES}
    print("Independent fixture calibration",control,flush=True)
    report={"schema":1,"source":NORMAL,"candidate":CAND,"base_version":11,"applied":False,"new_model_calls":0,
            "previous_at":original["updated"], "prior":{"baseline":original["before"],"candidate":original["after"]},
            "rerun":{},"supplement":{},"calibration":control}
    for name, f in (("baseline",PROTECTED[4]),("candidate",PROTECTED[5])):
        logic=read(f,16000).decode("utf8")
        basic=standard.evaluate(logic,guard.Sandbox()) if admit() else dict.fromkeys(standard.CASE_IDS,"unverified")
        report["rerun"][name]=basic
        print(name,"original suite",basic,flush=True)
        results={}
        for case in CASES:
            def measure():
                return run_fixture(logic,case) if control[case]=="pass" and admit() else {"status":"unverified"}
            if case=="concurrent":
                trials=[measure() for _ in range(3)]
                results[case]={"status":three(trials),"trials":trials}
            else:
                results[case]=measure()
            print(name,case,json.dumps(results[case],sort_keys=True),flush=True)
        report["supplement"][name]=results
    require(fingerprints()==saved, "input changed; do not publish")
    report.update(artifacts_unchanged=len(saved), completed=int(time.time()), prior_reproduced=report["prior"]==report["rerun"])
    with path.open("x",encoding="utf8") as out:
        json.dump(report,out,sort_keys=True,separators=(",",":"))
    print("Previous suite reproduced:",report["prior_reproduced"],"; fixed live/archive/model artifacts unchanged:",len(saved),
          "; private aggregate SHA-256:",digest(path), flush=True)


if __name__=="__main__":
    main()
