"""Read-only QA contracts for the operator board. Never activate or revert tools."""
import hashlib
import json
from pathlib import Path

MANIFEST = "b09aa83b3135edc8cc1e16c689c7f90eb3868c673448564e5f8d2982e04871e8"
# The pinned corpus contains 751 records and two generated pack-guidance records.
COUNTS = {"original":300, "evidence":300, "banned_corpus":79, "conditions":18, "kimchi":18,
          "utterances":13, "tofu":9, "packs":7, "no_issue":5, "group":2, "pack-guidance":2}
IDS = frozenset(f"{name}-{n}" for name,count in COUNTS.items() for n in range(1,count+1))
SCENARIOS = ("purchase","agreed_price","inquiry","refusal","wrong_grade","price_change",
             "sold_out","stale_task","other_buyer","double_send")
ISSUE = {"purchase","agreed_price","double_send"}
KIT = ("agent_kit.py","onj_turn.py","forge_runner.py")
# Same manager code and fixtures, with a permission-only snapshot correction in v91.
SNAPSHOT_RELEASE = "515c1b005176096640c32a7ee9c6d363cdb1d85d2be8303f17fbf87353bb6490"


def known_manager_release(rev):
    return (rev["version"] == 90 or
            (rev["version"] == 91 and rev.get("bundle") == SNAPSHOT_RELEASE))


DEFER_LOGIC = "819c0abe74debbda6067b048e9f9ef361e347c9dacf5672136f958ef11484280"
DEFER_RULES = "a3ca5adf42b678d4995355f19f46c159772c9a498d7e67d00d18166d575b3310"
DEFER_REASONS = "d569dac89a62bb1df680ec747a7ea5f19fdaeef15abc4def6f522eb113a10b52"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def valid_counts(value, pin):
    if pin != MANIFEST or type(value.get("cases")) is not int or value["cases"] != len(IDS):
        return False
    ids=value.get("failed_case_ids")
    reasons=value.get("failed_reasons")
    if (not isinstance(ids,list) or len(ids)>len(IDS)
            or any(not isinstance(i,str) or i not in IDS for i in ids)
            or len(set(ids))!=len(ids) or not isinstance(reasons,dict) or set(reasons)!=set(ids)):
        return False
    allowed={"issuance","case_execution","banned_reply","obsolete_pack_label","offer_invariant"}
    if any(not isinstance(v,list) or not v or any(not isinstance(x,str) or x not in allowed for x in v)
           or len(v)!=len(set(v)) for v in reasons.values()):
        return False
    keys=("expected_issuances","matched_issuances","missing_expected_issuances",
          "wrong_issuances","banned_reply_count","obsolete_pack_label_count")
    if any(type(value.get(k)) is not int or not 0<=value[k]<=len(IDS)
           for k in keys):
        return False
    expected,matched,missing,wrong,banned,obsolete=(value[k] for k in keys)
    count=lambda reason:sum(reason in group for group in reasons.values())
    return (expected==36 and matched+missing==expected and wrong<=count("issuance")
            and missing<=count("issuance")+count("case_execution")
            and count("issuance")<=wrong+missing
            and banned==count("banned_reply") and obsolete==count("obsolete_pack_label")
            and value.get("passed") is (not ids))


def manager_sources(project):
    kit=project.parent/"client-app/round4"
    out={}
    for path in [kit/k for k in KIT]+[Path(__file__).with_name("manager_flow.py")]:
        if path.is_symlink() or path.stat().st_size>512*1024:
            raise ValueError("unexpected_qa_source")
        out[path.name]=path.read_bytes()
    return out


def digests(sources):
    return {key:sha(data) for key,data in sources.items()}


def stage(incoming, work, project):
    sources=manager_sources(project)
    (work/"manager").mkdir()
    folder=incoming/"manager"
    folder.mkdir()
    for name,raw in sources.items():
        (folder/name).write_bytes(raw)
    return digests(sources)


def manager_report(item, rev, expected):
    bad={"status":"unverified"}
    if not isinstance(item,dict) or not expected:
        return bad
    r=item.get("report")
    if (not isinstance(expected,dict) or set(expected)!=set(KIT)|{"manager_flow.py"}
            or item.get("appcontainer") is not True or type(item.get("capabilities")) is not int
            or item["capabilities"]!=0 or type(item.get("job_active_process_limit")) is not int
            or item["job_active_process_limit"]!=1 or type(item.get("exit")) is not int
            or not isinstance(r,dict) or type(r.get("schema")) is not int or r.get("schema")!=1
            or type(r.get("cases")) is not int or r.get("handler")!=rev["logic"]
            or r.get("kit")!={name:expected[name] for name in KIT}
            or r.get("suite")!=expected["manager_flow.py"] or r.get("cases")!=len(SCENARIOS)):
        return bad
    failed=r.get("failed")
    if (not isinstance(failed,list) or any(k not in SCENARIOS for k in failed)
            or len(set(failed))!=len(failed) or r.get("passed") is not (not failed)
            or item["exit"]!=int(bool(failed)) or type(r.get("attached")) is not int
            or r["attached"]!=len(ISSUE-set(failed))):
        return bad
    return {"status":"failed" if failed else "passed","cases":len(SCENARIOS),
            "failed":failed,"attached":r["attached"],"expected":len(ISSUE)}


def combine(legacy, raw, pending, pin):
    """Keep the two verdicts independent. Never reinterpret a failed gate as a pass."""
    rev=pending["revision"]
    flow=manager_report(raw.get("manager") if isinstance(raw,dict) else None,rev,pending.get("sources"))
    summary={"manager":flow,"legacy":{"status":"unverified"}}
    if legacy.get("reason") in ("full_qa_pass","full_qa_failed"):
        r=raw["report"]
        reasons=r["failed_reasons"]
        mismatch=(pin==MANIFEST and rev["logic"]==DEFER_LOGIC and rev["rules"]==DEFER_RULES
                  and known_manager_release(rev) and r["missing_expected_issuances"]==36
                  and r["wrong_issuances"]==0 and len(reasons)==46
                  and sha(json.dumps(reasons,sort_keys=True).encode())==DEFER_REASONS)
        summary["legacy"]=dict(status="mismatch" if mismatch else "passed" if legacy["passed"] else "failed",
            cases=legacy["cases"],failed=legacy["failed_cases"],missing=r["missing_expected_issuances"],
            expected=r["expected_issuances"],matched=r["matched_issuances"],wrong=r["wrong_issuances"],
            offer=sum("offer_invariant" in why for why in reasons.values()),passed=legacy["passed"])
    return dict(legacy,summary=summary)


def verify(state,now,revision_fn,submit_fn,collect_fn,source_fn):
    """One status per release, never fan a suite verdict out to unrelated open issues."""
    rev,rules=revision_fn()
    sources=source_fn()
    pending=state.get("qa_pending")
    last=state.get("sales_qa",{})
    same=last.get("revision")==rev and last.get("sources")==sources
    if pending:
        report=collect_fn(pending)
        if report is None:
            return
        state.pop("qa_pending")
        if (pending.get("revision")!=rev or pending.get("sources")!=sources
                or revision_fn()[0]!=rev or source_fn()!=sources):
            state["sales_qa"]={"status":"superseded","checked":int(now)}
            return "qa_revision_superseded"
        summary=report.get("summary",{})
        flow=summary.get("manager",{}).get("status")
        legacy=summary.get("legacy",{}).get("status")
        status=("failed" if flow=="failed" or legacy=="failed" else
                "unverified" if flow!="passed" or legacy not in ("mismatch","passed") else
                "mismatch" if legacy=="mismatch" else "passed")
        state["sales_qa"]=dict(summary,status=status,checked=int(now),revision=rev,sources=sources,
                               job=pending["job"],reason=report["reason"])
        if status=="passed":
            state["revision"]=rev
        if not flow or not legacy or "unverified" in (flow,legacy):
            return "qa_result_unverified"
        return
    if same and (last.get("status") in ("passed","mismatch","failed") or
                 (last.get("status")=="unverified" and now-last.get("checked",0)<900)):
        return
    state["sales_qa"]={"status":"running","revision":rev,"sources":sources,"started":int(now)}
    state["qa_pending"]=submit_fn(rev,rules)
