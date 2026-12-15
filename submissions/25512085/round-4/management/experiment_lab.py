"""Single fixed, audited offline experiment. Only writes its own spool and a static report."""

import json
import os
from pathlib import Path
import tempfile
import time

import experiment_policy as p
from experiment_cases import CASE_IDS, SUITE_ID, evaluate


def identity():
    return p.sha((SUITE_ID+"|"+p.APPROVED+"|"+p.MODEL+"|"+p.EFFORT).encode())


def empty():
    return {"schema":1,"suite":SUITE_ID,"phase":"new","baseline":None,"candidate":None,
            "before":dict.fromkeys(CASE_IDS,"unverified"),"after":{},"called":False}


def valid_results(result):
    return (type(result) is dict and set(result)==set(CASE_IDS)
            and all(x in ("pass","fail","unverified") for x in result.values()))


def _sync_path(path):
    if os.name=="posix":
        fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)


def _exclusive(directory,name,data):
    dest=directory/name
    if dest.exists():
        if p.read(dest,max(20000,len(data)))!=data:raise ValueError("handoff conflict")
        return
    with tempfile.NamedTemporaryFile(dir=directory,delete=False,prefix=".stage-") as f:
        tmp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:
        try:os.link(tmp,dest)
        except FileExistsError:
            if p.read(dest,max(20000,len(data)))!=data:raise ValueError("handoff conflict")
    finally:
        tmp.unlink(missing_ok=True)
    _sync_path(directory)


def handoff(s,public):
    """Durable terminal results until acknowledged. Never send drafts, model prompts or trading records."""
    if s.get("phase")!="done" or not s.get("completed_at") or public["state"]!=s.get("verdict"):
        return
    directory=p.STATE/"acceptance-outbox"
    if directory.is_symlink():raise ValueError("unexpected handoff path")
    directory.mkdir(mode=0o700,exist_ok=True)
    data=(json.dumps({**public,"updated":s["completed_at"]},ensure_ascii=True,sort_keys=True,separators=(",",":"))+"\n").encode()
    ident=p.sha(data)
    last=p.STATE/"acceptance-last.json"
    if p.record(last).get("id")==ident:return
    if sum(1 for _ in directory.iterdir())>256:raise ValueError("handoff full: results retained in lab state")
    for key,file,cap in (("baseline","baseline.py",12000),("candidate","candidate.py",16000)):
        if s.get(key) and (p.STATE/file).is_file():
            b=p.read(p.STATE/file,cap)
            if p.sha(b)==s[key]:_exclusive(directory,s[key]+".src",b)
    _exclusive(directory,ident+".json",data)
    p.save(last,{"id":ident});_sync_path(p.STATE)


def publish(s, state, now):
    public={k:s[k] for k in ("schema","suite","baseline","candidate","before","after","called")}
    public.update(state=state,updated=now,model=p.MODEL if s["called"] else None,
                  effort=p.EFFORT if s["called"] else None,applied=False)
    handoff(s,public)
    if s.get("completed_at") and state==s.get("verdict"):
        public["updated"]=s["completed_at"]
    prev=p.record(p.REPORT)
    # This is a historical experiment. Polling must not make an old result look recent.
    if not prev or any(prev.get(k)!=v for k,v in public.items() if k!="updated"):
        p.save(p.REPORT,public,0o644)


def persist(s):
    p.save(p.STATE/"experiment.json",s)


def finish(s,state,now):
    s.update(phase="done",verdict=state,completed_at=now)
    persist(s);publish(s,state,now)
    return state


def cycle(now, room=None, run=None):
    if room is None:
        room=lambda:p.resources(p.STATE)
    if run is None:
        from codedesk_sandbox import Sandbox, SandboxUnavailable
        def run(source):
            try:
                return evaluate(source.decode("utf8"),Sandbox())
            except (SandboxUnavailable,OSError):
                return dict.fromkeys(CASE_IDS,"unverified")
    s=p.record(p.STATE/"experiment.json") or empty()

    def status(name):
        publish(s,name,now)
        return name

    try:
        src=p.read(p.LIVE,12000)
    except (OSError,ValueError):
        return status("stale_source" if s["baseline"] else "unsupported_source")
    if p.sha(src)!=p.APPROVED:
        return status("stale_source" if s["baseline"] else "unsupported_source")
    if s["phase"]=="done":
        return status(s["verdict"])
    if s["phase"] in ("baseline_running","candidate_running"):
        return finish(s,"interrupted",now)  # Never retry an interrupted run automatically.
    if not p.recommended(p.record(p.JOB),p.record(p.ADVICE),now):
        return status("wait_advice")
    marker=p.record(p.OUTBOX/"attempt.json")
    if marker.get("id")==identity() and marker.get("called") is True:
        s["called"]=True
    capacity=room()
    if capacity!="ready":
        return status(capacity)
    if s["phase"]=="new":
        s.update(phase="baseline_running",baseline=p.APPROVED)
        p.write(p.STATE/"baseline.py",src,0o400)
        persist(s);status("baseline_running")
        before=run(src)
        if not valid_results(before):
            return finish(s,"environment_unverified",now)
        s["before"]=before
        if ("unverified" in before.values() or any(before[k]!="pass" for k in ("normal","independent","changed_request"))):
            return finish(s,"environment_unverified",now)
        if before["late_retry"]!="fail":
            return finish(s,"not_reproduced",now)
        s["phase"]="witnessed";persist(s)
    if s["phase"]=="witnessed":
        if p.sha(p.read(p.LIVE,12000))!=p.APPROVED:
            return finish(s,"stale_source",now)
        # Only these fixed topic codes, outcomes and the previously reviewed pure predicate are sent.
        req={"schema":1,"id":identity(),"suite":SUITE_ID,"source":p.APPROVED,"excerpt":p.excerpt(src),
             "before":s["before"],"created":now}
        existing=p.record(p.INBOX/"request.json")
        if not existing:
            p.save(p.INBOX/"request.json",req,0o600)
        elif any(existing.get(k)!=v for k,v in req.items() if k!="created"):
            return finish(s,"interrupted",now)
        s["phase"]="queued";persist(s)
    if s["phase"]!="queued":
        return finish(s,"interrupted",now)
    result=p.record(p.OUTBOX/"answer.json",10000)
    if not result:
        return status("drafting" if s["called"] else "awaiting_model")
    # The independent drafter can start AND finish between these reads. Verify the durable attempt again.
    marker=p.record(p.OUTBOX/"attempt.json")
    s["called"]=(marker.get("id")==identity() and marker.get("called") is True)
    if (result.get("id")!=identity() or result.get("state")!="drafted" or not s["called"]
            or result.get("header_model")!=p.MODEL or result.get("header_effort")!=p.EFFORT):
        return finish(s,"model_unconfirmed",now)
    try:
        proposed=p.splice(src,result.get("helper"))
    except (ValueError,SyntaxError,TypeError,RecursionError):
        return finish(s,"model_unconfirmed",now)
    candidate=proposed.encode()
    s.update(candidate=p.sha(candidate),phase="candidate_running")
    p.write(p.STATE/"candidate.py",candidate,0o400)
    persist(s);status("candidate_running")
    after=run(candidate)
    if not valid_results(after):
        return finish(s,"environment_unverified",now)
    s["after"]=after
    if p.sha(p.read(p.LIVE,12000))!=p.APPROVED:
        return finish(s,"stale_source",now)
    if "unverified" in after.values():
        return finish(s,"environment_unverified",now)
    return finish(s,"compared_pass" if all(x=="pass" for x in after.values()) else "compared_fail",now)


def main():
    import fcntl
    os.umask(0o077)
    with (p.STATE/"lab.lock").open("ab") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        try:
            outcome=cycle(int(time.time()))
        except (OSError,ValueError,KeyError,RecursionError,TypeError):
            print("offline experiment: state or environment unavailable",flush=True)
            raise SystemExit(1) from None
        print("offline experiment:",outcome,flush=True)


if __name__=="__main__":
    main()
