"""Build the operator changes from specific installed revisions, without touching the QA corpus."""
from pathlib import Path
import hashlib

BASE = {
    "ops_board.py":"2281976f122dd24b2c60496c48c2972672df85c4fc9aebbf11f08a611f88426d",
    "ops_board_qa.py":"b97d6a6591489618ba0fe0ce08b56de2f0f3b7afc2d8507e2417e19862227b76",
    "qa_appcontainer.py":"31356ae761833e667b5175514e492b6f6e522101d65ddd11677fd29eea4fdc57",
}


def change(text,old,new):
    if text.count(old)!=1:
        raise ValueError("unexpected source anchor "+old[:45])
    return text.replace(old,new,1)


def build(path):
    name=path.name
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=BASE[name]:
        raise ValueError("upstream changed "+name)
    text=raw.decode("utf-8-sig").replace("\r\n","\n")
    if name=="qa_appcontainer.py":
        # Same launcher, process constraints, receipt and read-only input tree as
        # the original suite. Each invocation gets its own process and scratch.
        text=change(text,'    with receipt.open("wb") as f:', '''    manager = inputs / "manager" / "manager_flow.py"
    if not probe and manager.is_file():
        try:
            with open(os.devnull, "rb") as empty, tempfile.TemporaryFile(dir=base / "relay") as trace:
                flow = run(runtime, work / "manager", manager, [], sid, (empty, trace))
                trace.seek(0)
                blob = trace.read(8193)
                if len(blob)>8192:
                    raise ValueError("manager output_limit")
                flow["report"] = json.loads(blob)
                result["manager"] = flow
        except Exception:
            result["manager"] = {"error":"qa_execution_unverified"}
    with receipt.open("wb") as f:''')
        text=change(text,'    if result.get("exit") != 0:',
                    '    if result.get("exit") != 0 or ("manager" in result and result["manager"].get("exit") != 0):')
    if name=="ops_board_qa.py":
        text=change(text,"import hashlib","import hashlib\nimport sales_qa_contract as contract")
        text=change(text,'    cfg = json.loads(bounded(base / "config.json", 1024))',
                    '    sources = contract.stage(incoming, base / "scratch" / job, project)\n'
                    '    cfg = json.loads(bounded(base / "config.json", 1024))')
        text=change(text,'return {"job": job, "started": now, "revision": rev}',
                    'return {"job": job, "started": now, "revision": rev, "sources": sources}')
        text=change(text,'    return normalize(result, pending["revision"], pin)',
                    '    verdict = normalize(result, pending["revision"], pin)\n'
                    '    return contract.combine(verdict, result, pending, pin)')
        text=change(text,'result["capabilities"] != 0 or result.get("job_active_process_limit") != 1',
                    'result["capabilities"] != 0 or type(result.get("job_active_process_limit")) is not int\n'
                    '            or result.get("job_active_process_limit") != 1')
        text=change(text,'if not isinstance(value, dict) or value.get("schema") != 1',
                    'if not isinstance(value, dict) or type(value.get("schema")) is not int or value.get("schema") != 1')
        text=change(text,'if passed is False and status == 1 and isinstance(value.get("error"), str):',
                    'if passed is False and type(status) is int and status == 1 and isinstance(value.get("error"), str):')
        text=change(text,'    metrics = {k: value.get(k) for k in METRICS}',
                    '    if not contract.valid_counts(value, pin):\n        return bad\n'
                    '    metrics = {k: value.get(k) for k in METRICS}')
    if name=="ops_board.py":
        a=text.index("def verify(board, state, now, revision_fn, submit_fn, collect_fn):")
        b=text.index("def tick(root,project,detector):",a)
        text=text[:a]+'''def verify(board, state, now, revision_fn, submit_fn, collect_fn):
    # Full QA is release evidence. It cannot prove or disprove each open issue.
    import sales_qa_contract as contract
    project=board.parent.parent
    return contract.verify(state,now,revision_fn,submit_fn,collect_fn,
                           lambda:contract.digests(contract.manager_sources(project)))


'''+text[b:]
        text=change(text,'        qa_error=type(exc).__name__',
                    '        qa_error=type(exc).__name__\n'
                    '        state["sales_qa"]={"status":"unverified","checked":int(now)}')
    out=text.encode("utf8")
    compile(out,name,"exec")
    return out
