"""Internal acceptance controller. Local immutable evidence only; no model, payment, message or tool installation."""

import os
from pathlib import Path
import sys
import time

from acceptance_archive import Archive, ArchiveError, LateEventError
from acceptance_rules import BASIC, EXTRA, EXPECT, POLICY, SIDES, basic, canonical, detail, hid, keys, nat, need, sha, strict_json
from acceptance_gate import Deferred, Gate, event, history, identity, intake, origin, runid
if (Path(__file__).with_name("owner_recheck")/"check_saved.py").is_file():
    sys.path.insert(0,str(Path(__file__).with_name("owner_recheck")))
import check_saved as qa  # frozen Code Desk mock cases, with the same systemd/bwrap/seed protections


ROOT=qa.ROOT
HOME=ROOT/".kit/management_acceptance"
STATE=HOME/"state"
MEM=Path("/run/onjongil-acceptance/memory.json")
FEED=ROOT/"app/shop-management/approval-review/data/queue.json"
INCOMING=qa.BASE/"state/acceptance-outbox"
SEED="d09dc12adaace546f8eafc8834a5cd1658f1220006ba4610886fa2bfe4b1a094"
LEGACY=HOME/"archive/objects"/SEED
SUITE="onjongil-sales-reservation-v1"
SRC=qa.NORMAL
FORGE="a6142e68a9a21e118e236f41954f172ea5f7f9e4c07af865cdce7f0f5617ff2d"
CHECKS={"check_saved.py":"d767ccdb225a8df96a55c4d626083e41baf146380fdc9795946028c292355aef",
        "fixture.py":"9be232054e11634b849b804615d5b951e3f0e09c2c7c016e16f3811f60dbe7b5",
        "oracle.py":"c37a485c1ec8b9e43a04e8ef786caaff8108036bffb3ca4cf781159352314f64",
        "CONTRACT.md":"9c6a1a25ffeaa4772e787022b3c08fed10ff275e185e497e59ebcf48b5e9e9d5"}
TERMINAL={"compared_pass","compared_fail","not_reproduced","environment_unverified","interrupted","model_unconfirmed","stale_source"}
TRANSIENT={"wait_advice","unsupported_source","capacity_wait","sales_busy","baseline_running","awaiting_model","drafting","candidate_running"}
FIELDS={"schema","suite","baseline","candidate","before","after","called","state","updated","model","effort","applied"}


def read(f,limit):
    return qa.read(f,limit)


def checked(q,now):
    need(keys(q,FIELDS) and q["schema"]==1 and q["suite"]==SUITE and q["applied"] is False
         and type(q["called"]) is bool and q["state"] in TERMINAL|TRANSIENT and nat(q["updated"])
         and 0<q["updated"]<=now and all(x is None or hid(x) for x in (q["baseline"],q["candidate"])))
    need((q["model"],q["effort"])==(("gpt-6.2-sol","medium") if q["called"] else (None,None)))
    for name in ("before","after"):
        if q[name]!={}:
            basic(q[name])
    if q["state"].startswith("compared_"):
        need(q["baseline"]==SRC and hid(q["candidate"]) and q["called"] and len(q["before"])==len(q["after"])==5)
        need((q["state"]=="compared_pass") == all(v=="pass" for v in q["after"].values()))
    return q


class Journal:
    """Late observations are filed in the ingestion month, with their original observed_at intact."""
    def __init__(self,archive,db):
        self.archive,self.db=archive,db
        db.execute("CREATE TABLE IF NOT EXISTS late(id TEXT PRIMARY KEY,received INTEGER NOT NULL)")
    def event(self,id,at,data):
        row=self.db.execute("SELECT received FROM late WHERE id=?",(id,)).fetchone()
        if not row:
            try:
                return self.archive.event(id,at,data)
            except LateEventError:
                with self.db:
                    self.db.execute("INSERT INTO late VALUES(?,?)",(id,int(time.time())))
                row=self.db.execute("SELECT received FROM late WHERE id=?",(id,)).fetchone()
        late={**data,"observed_at":at,"late_ingestion":True}
        try:return self.archive.event(id,row[0],late)
        except LateEventError:
            received=int(time.time())
            need(received!=row[0])
            with self.db:self.db.execute("UPDATE late SET received=? WHERE id=?",(received,id))
            return self.archive.event(id,received,late)


def load_suite(a):
    # The acceptance service owns a hash-verified standalone copy. An old experiment's spool/release
    # can disappear without disabling the independently registered candidate lane.
    qa.RELEASE=Path(__file__).resolve().parent
    paths={n:qa.RELEASE/n for n in qa.PINS}
    paths.update({n:Path(__file__).resolve().parent/n for n in CHECKS})
    matches={**qa.PINS,**CHECKS}
    objects={}
    for n,f in paths.items():
        b=read(f,65536);need(sha(b)==matches[n],"suite_changed");objects[n]=a.blob(b)
    expectations=a.blob(canonical(EXPECT))
    return a.blob(canonical({"suite":SUITE,"policy":POLICY,"files":objects,"expected":expectations,
                             "acceptance_rules":a.blob(read(Path(__file__).with_name("acceptance_rules.py").resolve(),65536))}))


def get_meta(q,a,policy,suite):
    forge_raw=read(ROOT/"tools/sales_handler/forge.json",8192);need(sha(forge_raw)==FORGE,"version_changed")
    forge=strict_json(forge_raw)
    need(forge["tool"]=="sales_handler" and forge["version"]==11 and q["baseline"]==SRC,"version_changed")
    for n in ("logic.py","test.py","permission.yml"):
        need(sha(read(ROOT/"tools/sales_handler"/n,24000))==forge["sha256"][n],"version_changed")
    before=read(qa.BASE/"state/baseline.py",12000);after=read(qa.BASE/"state/candidate.py",16000)
    need(sha(before)==SRC==forge["sha256"]["logic.py"] and sha(after)==q["candidate"],"version_changed")
    # A file labelled "candidate" or a hand-edited pass report is not enough to authorize testing.
    ans=strict_json(read(qa.BASE/"output/answer.json",12000));att=strict_json(read(qa.BASE/"output/attempt.json",2048))
    old_id=identity_for_producer(policy)
    need(ans["id"]==att["id"]==old_id and att["called"] is True and ans["state"]=="drafted" and
         (ans["header_model"],ans["header_effort"])==(att["model"],att["effort"])==(policy.MODEL,policy.EFFORT)
         and policy.splice(before,ans["helper"]).encode()==after,"candidate_not_bound")
    state=strict_json(read(qa.BASE/"state/experiment.json",8192))
    need(state.get("phase")=="done" and state.get("verdict")==q["state"] and
         all(state[k]==q[k] for k in ("baseline","candidate","before","after","suite","called")),"producer_changed")
    a.blob(before);a.blob(after)
    return {"base_version":11,"forge":FORGE,"suite":suite,"unchanged_inputs":len(qa.PROTECTED)},{
            "baseline":before.decode(),"candidate":after.decode()}


def identity_for_producer(policy):
    return sha((SUITE+"|"+SRC+"|"+policy.MODEL+"|"+policy.EFFORT).encode())


class Executor:
    def __init__(self,sources,policy):
        self.sources,self.policy=sources,policy
        self.fixed=qa.module("experiment_cases.py")
        self.sandbox=qa.module("codedesk_sandbox.py")
    def admit(self):
        return self.policy.resources(STATE)=="ready"
    def basic(self,side):
        return self.fixed.evaluate(self.sources[side],self.sandbox.Sandbox())
    def fixture(self,side,case):
        return qa.run_fixture(self.sources[side] if side else None,case)


def snapshot(state,reasons,items,clock=None):
    # Local category-only view for the proposer; only the separate pass-only projection reaches the owner.
    policy=qa.module("experiment_policy.py")
    now=int(time.time()) if clock is None else clock
    policy.save(FEED,{"schema":1,"checked_at":now,"items":items},0o600)
    policy.save(MEM,{"schema":1,"policy":POLICY,"checked_at":now,"state":state,
                     "topic":"delivery_repeats","test":"late_reply","reasons":reasons},0o644)


def legacy(q,meta):
    if q["candidate"]!=qa.CAND or q["baseline"]!=SRC:
        return None
    raw=read(LEGACY,16384);need(sha(raw)==SEED,"seed_changed");seed=strict_json(raw)
    if q["updated"]!=seed["previous_at"]:
        return None
    need((seed["source"],seed["candidate"],seed["base_version"])==(SRC,q["candidate"],meta["base_version"])
         and seed["new_model_calls"]==0 and seed["applied"] is False and seed["artifacts_unchanged"]==len(qa.PROTECTED)
         and seed["prior"]==dict(baseline=q["before"],candidate=q["after"]) and seed["prior_reproduced"] is True)
    meta["seed"]=SEED
    return seed


def pending_files(a,journal,suite,now,policy,live):
    # Terminal producer handoffs are per-run, not overwritten status snapshots. Only consumed staging copies
    # are acknowledged/unlinked, and only after each individual outcome is durable in the archive.
    for f in sorted(INCOMING.glob("*.json"))[:32]:
        need(hid(f.stem))
        raw=read(f,8192);need(sha(raw)==f.stem)
        q=checked(strict_json(raw),now);need(q["state"] in TERMINAL)
        r=origin(journal,q,suite);intake(journal.db,r,q)
        for field in ("baseline","candidate"):
            h=q[field]
            if h and (INCOMING/(h+".src")).exists():
                b=read(INCOMING/(h+".src"),16384);need(sha(b)==h and q["baseline"]==SRC)
                if field=="candidate":
                    before=read(a.objects/SRC,12000)
                    _,sep,tail=b.decode().rpartition("\ndef should_keep(")
                    need(sha(before)==SRC and sep and policy.splice(before,"def should_keep("+tail).encode()==b,
                         "candidate_not_bound")
                a.blob(b)
        # Store the durable evidence first; keep any unvalidated old run explicitly in the gate history as such.
        if q!=live:
            event(journal,r,q["updated"],"superseded",{"outcome":"hold","reason":"no_longer_current","applied":False})
            intake(journal.db,r,q,"hold","no_longer_current")
        if read(f,8192)==raw:
            f.unlink()
    # Garbage collect only this component's content-addressed transfer copies AFTER the immutable object exists.
    if not next(INCOMING.glob("*.json"),None):
        for f in list(INCOMING.glob("*.src"))[:32]:
            if hid(f.stem) and (a.objects/f.stem).is_file():
                b=read(f,16384);need(sha(b)==f.stem and a.blob(b)==f.stem);f.unlink()


def candidate_slot():
    import acceptance_nomination as nomination
    need(nomination.INTAKE.is_dir(),"nomination_registry_unavailable")
    return nomination.active()


def fixed_base():
    t=ROOT/"tools/sales_handler"
    raw=read(t/"forge.json",8192);need(sha(raw)==FORGE,"version_changed")
    rec=strict_json(raw);need(rec["tool"]=="sales_handler" and rec["version"]==11)
    for n in ("logic.py","permission.yml","test.py"):
        need(sha(read(t/n,24000))==rec["sha256"][n],"version_changed")
    b=read(t/"logic.py",12000);need(sha(b)==SRC)
    return b


def book_first(db,j,keep=None):
    """Do not lose the primary suite if an operator nominates a newer candidate during a restart."""
    db.execute("""CREATE TABLE IF NOT EXISTS first_checks(job TEXT,side TEXT,at INTEGER,grades TEXT,
                  archived INTEGER DEFAULT 0,PRIMARY KEY(job,side))""")
    for job,side,at,grades in db.execute("SELECT job,side,at,grades FROM first_checks WHERE archived=0 AND job!=?",
                                         (keep or "",)).fetchall():
        v=strict_json(grades) if grades else dict.fromkeys(BASIC,"unverified")
        for k in BASIC:event(j,job,at,"first:"+side+":"+k,{"side":side,"case":k,"expected":k,"result":v[k],
                        "reason":"observed" if v[k]!="unverified" else "no_verified_observation"})
        with db:
            db.execute("UPDATE first_checks SET archived=1,grades=? WHERE job=? AND side=?",(canonical(v).decode(),job,side))


def nominated(a,db,j,gate,suite,policy,rec):
    from acceptance_nomination import source_bytes
    job=rec["id"];start=rec["registered"]
    need(hid(job) and hid(rec["candidate"]) and rec["source"]==SRC and rec["version"]==11)
    try:
        base=fixed_base();candidate=source_bytes(rec)
        need(sha(candidate)==rec["candidate"] and candidate!=base)
    except (ValueError,OSError,KeyError):
        gate.retire();book_first(db,j);snapshot("hold",["integrity_changed"],[]);return "hold"
    a.blob(base);a.blob(candidate)
    event(j,job,start,"registered",{"source":SRC,"candidate":rec["candidate"],"suite":suite,
          "authorization":"evaluate_only","base_version":11,"new_model_calls":0,"applied":False})
    meta={"suite":suite,"forge":FORGE,"base_version":11,"unchanged_inputs":None}
    base_record={"baseline":SRC,"candidate":rec["candidate"],"updated":start}
    rid=runid(base_record,meta,job);k=identity("sales_handler",SRC,rec["candidate"],11,FORGE)
    gate.retire(rid);book_first(db,j,job);intake(db,job,base_record)
    done=db.execute("SELECT outcome,reasons,basic_count,extra_count FROM decisions WHERE run=?",(rid,)).fetchone()
    if done and done[0]:
        current=candidate_slot()==rec and sha(fixed_base())==SRC and sha(source_bytes(rec))==rec["candidate"]
        res={"outcome":done[0],"reasons":strict_json(done[1]),"basic":done[2],"extra":done[3]}
        state,reasons,items=gate.project(rid,k,res,11,current)
        snapshot(state,reasons,items);gate.delivered(items);intake(db,job,base_record,state,",".join(reasons))
        with db:db.execute("DELETE FROM first_checks WHERE job=?",(job,))
        return state
    exe=Executor({"baseline":base.decode(),"candidate":candidate.decode()},policy)
    grades={}
    def same():
        return candidate_slot()==rec and sha(fixed_base())==SRC and sha(source_bytes(rec))==rec["candidate"]
    for side in SIDES:
        old=db.execute("SELECT at,grades,archived FROM first_checks WHERE job=? AND side=?",(job,side)).fetchone()
        if old and old[1]:
            at,v=old[0],basic(strict_json(old[1]))
        else:
            if not old:
                snapshot("pending",[],[])
                if not exe.admit():return "capacity_or_sales_wait"
                at=int(time.time())
                with db:db.execute("INSERT INTO first_checks(job,side,at) VALUES(?,?,?)",(job,side,at))
                try:v=basic(exe.basic(side))
                except (RuntimeError,ValueError,OSError):v=dict.fromkeys(BASIC,"unverified")
            else:at,v=old[0],dict.fromkeys(BASIC,"unverified")
            with db:db.execute("UPDATE first_checks SET grades=? WHERE job=? AND side=?",(canonical(v).decode(),job,side))
        if not old or not old[2]:
            for k in BASIC:event(j,job,at,"first:"+side+":"+k,{"side":side,"case":k,"expected":k,"result":v[k],
                        "reason":"observed" if v[k]!="unverified" else "no_verified_observation"})
            with db:db.execute("UPDATE first_checks SET archived=1 WHERE job=? AND side=?",(job,side))
        grades[side]=v
    q={"baseline":SRC,"candidate":rec["candidate"],"before":grades["baseline"],"after":grades["candidate"],"updated":start}
    rid=runid(q,meta,job);gate.retire(rid);intake(db,job,q)
    if not same():
        snapshot("hold",["integrity_changed"],[]);return "hold"
    done=db.execute("SELECT outcome FROM decisions WHERE run=?",(rid,)).fetchone()
    if not done or not done[0]:snapshot("pending",[],[])
    try:
        rid,k,result=gate.assess(q,meta,job,exe,same)
    except Deferred:
        snapshot("pending",[],[]);return "capacity_or_sales_wait"
    state,reasons,items=gate.project(rid,k,result,11,same())
    snapshot(state,reasons,items);gate.delivered(items);intake(db,job,q,state,",".join(reasons))
    with db:db.execute("DELETE FROM first_checks WHERE job=?",(job,))
    return state


def cycle(a,db):
    now=int(time.time());j=Journal(a,db);gate=Gate(db,j)
    suite=load_suite(a)
    policy=qa.module("experiment_policy.py")
    qa.STAGE=HOME/"scratch"  # only the fresh synthetic per-test directories can be mounted inside the existing stock boxes.
    nominated_candidate=candidate_slot()
    if nominated_candidate:
        preview={"baseline":SRC,"candidate":nominated_candidate["candidate"]}
        gate.retire(runid(preview,{"forge":FORGE,"base_version":11,"suite":suite},nominated_candidate["id"]))
    book_first(db,j,nominated_candidate["id"] if nominated_candidate else None)
    q=None;was_busy=False
    try:
        with (qa.BASE/"state/lab.lock").open("rb") as lablock:
            import fcntl
            fcntl.flock(lablock,fcntl.LOCK_SH|fcntl.LOCK_NB)
            try:q=checked(strict_json(read(qa.REPORT,8192)),now)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError):pass
            pending_files(a,j,suite,now,policy,None if nominated_candidate else q)
    except BlockingIOError:
        was_busy=True
    except FileNotFoundError:
        pass  # No legacy producer. It is not the authority for root-sealed nominations.
    except ArchiveError:
        raise  # broken shared archive: neither lane can safely issue a review request
    except (ValueError,RuntimeError,KeyError,TypeError,OSError):
        if nominated_candidate is None:
            gate.retire();snapshot("error",["verification_unavailable"],[]);return "legacy_unavailable"
        print("Legacy input withheld without consuming it; independent evaluation continues.",flush=True)
    if nominated_candidate is not None:
        return nominated(a,db,j,gate,suite,policy,nominated_candidate)
    if was_busy:
        snapshot("pending",[],[]);return "producer_busy"
    if q is None:
        gate.retire();snapshot("error",["verification_unavailable"],[]);return "legacy_unavailable"
    producer=origin(j,q,suite) if q["state"] in TERMINAL else None
    for stale,at in db.execute("SELECT id,stamp FROM intake WHERE disposition='pending' AND id!=?",(producer or "",)).fetchall():
        event(j,stale,at,"superseded",{"outcome":"hold","reason":"no_longer_current","applied":False})
        with db:
            db.execute("UPDATE intake SET disposition='hold',reason='no_longer_current' WHERE id=?",(stale,))
    if producer is None:
        gate.retire()
        snapshot("pending" if q["candidate"] else "empty",[],[])
        return "pending"
    intake(db,producer,q)
    if not (hid(q["candidate"]) and q["baseline"]==SRC and q["state"] in ("compared_pass","compared_fail")):
        gate.retire()
        event(j,producer,q["updated"],"no_eligibility",{"outcome":"hold","reason":q["state"],"applied":False})
        intake(db,producer,q,"hold",q["state"])
        snapshot("hold",[q["state"]],[])
        return "hold"
    try:
        expected=qa.fingerprints()
        meta,sources=get_meta(q,a,policy,suite)
    except (OSError,ValueError,KeyError,SyntaxError):
        gate.retire()
        event(j,producer,q["updated"],"not_bound",{"outcome":"hold","reason":"integrity_changed","applied":False})
        intake(db,producer,q,"hold","integrity_changed")
        snapshot("hold",["integrity_changed"],[])
        return "hold"
    seed=legacy(q,meta)
    def same():
        return (candidate_slot() is None and qa.fingerprints()==expected and expected[qa.PROTECTED[0]][0]==SRC
                and expected[qa.PROTECTED[1]][0]==FORGE and expected[qa.PROTECTED[5]][0]==q["candidate"]
                and strict_json(read(qa.REPORT,8192))==q)
    # Before doing a long verification, withdraw the old queue item (also on a busy/restarted run).
    rid=runid(q,meta,producer);gate.retire(rid)
    previously_done=db.execute("SELECT outcome FROM decisions WHERE run=?",(rid,)).fetchone()
    if not previously_done or not previously_done[0]:
        snapshot("pending",[],[])
    try:
        rid,k,result=gate.assess(q,meta,producer,Executor(sources,policy),same,seed)
    except Deferred:
        snapshot("pending",[],[]);return "capacity_or_sales_wait"
    state,reasons,items=gate.project(rid,k,result,meta["base_version"],same())
    snapshot(state,reasons,items)
    gate.delivered(items)
    intake(db,producer,q,state,",".join(reasons))
    return state


def main():
    import fcntl
    os.umask(0o077)
    with (STATE/"exclusive.lock").open("ab") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        a=db=None
        try:
            a=Archive(HOME/"archive");db=history(STATE/"history.sqlite3")
            result=cycle(a,db)
            a.rotate(int(time.time()))
            print("Acceptance gate:",result,flush=True)
        except Exception as e:
            snapshot("error",["verification_unavailable"],[])
            print("Acceptance unavailable; approval queue withheld:",type(e).__name__,flush=True)
            raise SystemExit(1) from None
        finally:
            if db is not None:db.close()
            if a is not None:a.close()


if __name__=="__main__":
    main()
