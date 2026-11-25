"""Internal manager: checkpoint fixed offline tests, journal their observations, project a deduplicated owner queue."""

import json
import sqlite3
import time

from acceptance_rules import BASIC, EXTRA, POLICY, SIDES, STATES, basic, canonical, detail, hid, judge, keys, nat, need, sha, trial


def identity(*parts):
    return sha(canonical(parts))


class Deferred(Exception):
    """No fresh testing started while the shop is busy or capacity is low."""


def history(path):
    db=sqlite3.connect(path,timeout=3)
    db.execute("PRAGMA synchronous=FULL")
    page_size=db.execute("PRAGMA page_size").fetchone()[0]
    if db.execute(f"PRAGMA max_page_count={24*1024**2//page_size}").fetchone()[0]*page_size>24*1024**2:
        db.close();raise ValueError("decision_index_full")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS decisions(run TEXT PRIMARY KEY, candidate_key TEXT NOT NULL, candidate TEXT NOT NULL,
      base_version INTEGER NOT NULL, started INTEGER NOT NULL, finished INTEGER, outcome TEXT, reasons TEXT,
      basic_count INTEGER,extra_count INTEGER,suite TEXT NOT NULL,origin TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS work(run TEXT, label TEXT, stamp INTEGER, value TEXT, reason TEXT, PRIMARY KEY(run,label));
    CREATE TABLE IF NOT EXISTS requests(id TEXT PRIMARY KEY, first_run TEXT NOT NULL, created INTEGER NOT NULL,published INTEGER);
    CREATE TABLE IF NOT EXISTS intake(id TEXT PRIMARY KEY, stamp INTEGER NOT NULL, candidate TEXT,
      disposition TEXT NOT NULL, reason TEXT);
    """)
    return db


def event(archive,run,at,label,data):
    archive.event(identity(POLICY,run,label),at,{"run":run,"step":label,**data})


def origin(archive,q,suite):
    """Archive even a missing/failed candidate's recorded baseline. Do not turn polling into new test runs."""
    test_run=identity("producer",q["suite"],q["baseline"],q["candidate"],q["updated"],q["state"],q.get("submission"))
    event(archive,test_run,q["updated"],"lab",{"source":q["baseline"],"candidate":q["candidate"],
          "suite":suite,"state":q["state"],"called":q["called"],"model":q["model"],"effort":q["effort"],
          "applied":False,"submission":q.get("submission")})
    for field,side in (("before","baseline"),("after","candidate")):
        for case,v in q[field].items():
            event(archive,test_run,q["updated"],"basic:"+side+":"+case,{"case":case,"side":side,"expected":case,
                  "result":v,"reason":q["state"] if v=="unverified" else "observed"})
    return test_run


def intake(db,id,q,disposition=None,reason=None):
    with db:
        db.execute("INSERT OR IGNORE INTO intake VALUES (?,?,?,'pending',NULL)",(id,q["updated"],q["candidate"]))
        if disposition:
            db.execute("UPDATE intake SET disposition=?,reason=? WHERE id=? AND (disposition!=? OR reason IS NOT ?)",
                       (disposition,reason,id,disposition,reason))


def prekey(q,meta):
    # test suite version changes require reassessment but do not create a second owner request for the same code.
    return identity("sales_handler",q["baseline"],q["candidate"],meta["base_version"],meta["forge"])


def runid(q,meta,producer_id):
    return identity(POLICY,prekey(q,meta),producer_id,meta["suite"])


def validate_controls(k,v):
    if keys(v,("status",)) and v["status"] in STATES:
        return v
    return trial(v) if k=="concurrent" else detail(k,v)


class Gate:
    def __init__(self,db,archive,clock=lambda:int(time.time())):
        self.db,self.archive,self.clock=db,archive,clock

    def assess(self,q,meta,producer_id,executor,still_current,seed=None):
        """Only trusted bundled fixtures or a hash-pinned historical seed enter this path (see acceptance_worker)."""
        db,a=self.db,self.archive
        prior=dict(baseline=basic(q["before"]),candidate=basic(q["after"]))
        k=prekey(q,meta);rid=runid(q,meta,producer_id)
        start=seed["completed"] if seed is not None else self.clock()
        with db:
            db.execute("INSERT OR IGNORE INTO decisions(run,candidate_key,candidate,base_version,started,suite,origin) "
                       "VALUES(?,?,?,?,?,?,?)",(rid,k,q["candidate"],meta["base_version"],start,meta["suite"],producer_id))
        stored=db.execute("SELECT started,finished,outcome,reasons,basic_count,extra_count FROM decisions WHERE run=?",(rid,)).fetchone()
        start=stored[0]
        if stored[2]:
            return rid,k,dict(outcome=stored[2],reasons=json.loads(stored[3]),basic=stored[4],extra=stored[5])
        event(a,rid,start,"start",{"source":q["baseline"],"candidate":q["candidate"],"inputs":meta["suite"],
              "base_version":meta["base_version"],"forge":meta["forge"],"basic_run":producer_id,
              "origin":"sealed_evidence" if seed is not None else "offline_execution",
              "policy":POLICY,"seed":meta.get("seed"),"prior_at":q["updated"],"applied":False,
              "new_model_calls":0})

        def part(label,fn,fallback,validate,needs_room=True):
            prev=db.execute("SELECT stamp,value,reason FROM work WHERE run=? AND label=?",(rid,label)).fetchone()
            if prev and prev[1] is not None:
                return prev[0],json.loads(prev[1]),prev[2]
            if prev:
                stamp=prev[0];value=fallback;reason="interrupted_before_verdict"
            else:
                if seed is None and needs_room and not executor.admit():
                    raise Deferred()
                stamp=start if seed is not None else self.clock()
                with db:
                    db.execute("INSERT INTO work(run,label,stamp) VALUES(?,?,?)",(rid,label,stamp))
                try:
                    value=validate(fn())
                    reason="recorded" if seed is not None else "observed"
                    if value.get("status")=="unverified" or "unverified" in value.values():
                        reason="no_verified_observation"
                except (RuntimeError,ValueError,KeyError,OSError,TypeError,IndexError):
                    value=fallback;reason="verification_unavailable"
            with db:
                db.execute("UPDATE work SET value=?,reason=? WHERE run=? AND label=?",
                           (canonical(value).decode(),reason,rid,label))
            return stamp,value,reason

        controls={};again={};extended={}
        for case in EXTRA:
            label="control:"+case
            at,v,why=part(label,lambda:{"status":seed["calibration"][case]} if seed is not None
                          else executor.fixture(None,case),{"status":"unverified"},
                          lambda x:validate_controls(case,x) if seed is not None else trial(x) if case=="concurrent" else detail(case,x))
            controls[case]=v["status"]
            event(a,rid,at,label,{"case":case,"expected":"positive_control","observed":v,"reason":why})
        for side in SIDES:
            at,v,why=part("basic:"+side,lambda:seed["rerun"][side] if seed is not None else executor.basic(side),
                          dict.fromkeys(BASIC,"unverified"),basic)
            again[side]=v
            for case in BASIC:
                event(a,rid,at,"basic:"+side+":"+case,{"side":side,"case":case,"expected":case,
                      "result":v[case],"reason":"no_verified_observation" if v[case]=="unverified" and why=="observed" else why})
            items={}
            for case in EXTRA:
                valid=controls[case]=="pass"
                def measure(ordinal):
                    if seed is not None:
                        item=seed["supplement"][side][case]
                        return item["trials"][ordinal] if ordinal is not None else item
                    return executor.fixture(side,case) if valid else {"status":"unverified"}
                if case=="concurrent":
                    trials=[]
                    for i in range(3):
                        label=f"extra:{side}:{case}:{i+1}"
                        at,v,why=part(label,lambda:measure(i),{"status":"unverified"},trial,valid)
                        trials.append(v)
                        event(a,rid,at,label,{"side":side,"case":case,"trial":i+1,"expected":case,"observed":v,
                              "reason":why if valid else "control_not_passed"})
                    grades=[z["status"] for z in trials]
                    items[case]={"status":"fail" if "fail" in grades else "pass" if grades==["pass"]*3 else "unverified","trials":trials}
                    event(a,rid,at,"extra:"+side+":"+case,{"side":side,"case":case,"expected":case,"result":items[case]["status"]})
                else:
                    label="extra:"+side+":"+case
                    at,v,why=part(label,lambda:measure(None),{"status":"unverified"},lambda x:detail(case,x),valid)
                    items[case]=v
                    event(a,rid,at,label,{"side":side,"case":case,"expected":case,"observed":v,
                          "reason":why if valid else "control_not_passed"})
            extended[side]=items
        result=judge(prior,again,controls,extended,still_current())
        if seed is not None:
            need(seed["prior_reproduced"] is (prior==again))
        # Persist final timestamp/verdict before appending; a restart can replay the exact archive record.
        final_label="final_verdict"
        at,result,_=part(final_label,lambda:result,{"outcome":"hold","reasons":["interrupted"],
              "basic":result["basic"],"extra":result["extra"]},lambda x:x,False)
        event(a,rid,at,"decision",{**result,"candidate_key":k,"applied":False,
              "reproduced":prior==again,"unchanged_inputs":meta.get("unchanged_inputs")})
        with db:
            db.execute("UPDATE decisions SET finished=?,outcome=?,reasons=?,basic_count=?,extra_count=? WHERE run=?",
                       (at,result["outcome"],canonical(result["reasons"]).decode(),result["basic"],result["extra"],rid))
            db.execute("DELETE FROM work WHERE run=?",(rid,))  # only transient checkpoints; all results now in monthly files
        return rid,k,result

    def project(self,rid,k,result,base_version,current):
        outcome=result["outcome"]
        if not current:
            return "hold",["integrity_changed"],[]
        if outcome!="request":
            return "hold",result["reasons"],[]
        stored=self.db.execute("SELECT outcome,basic_count,extra_count,reasons,base_version FROM decisions "
                               "WHERE run=? AND candidate_key=?",(rid,k)).fetchone()
        need(stored==("request",5,4,"[]",base_version) and result=={"outcome":"request","reasons":[],"basic":5,"extra":4},
             "not_a_verified_request")
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO requests(id,first_run,created) VALUES(?,?,?)",(k,rid,self.clock()))
        at=self.db.execute("SELECT created FROM requests WHERE id=?",(k,)).fetchone()[0]
        return "reported",[],[{"id":k,"created":at,"base_version":base_version,"basic":5,"extra":4,"trials":3}]

    def delivered(self,items):
        if not items:
            return
        key=items[0]["id"]
        row=self.db.execute("SELECT first_run,created,published FROM requests WHERE id=?",(key,)).fetchone()
        if row and row[2] is None:
            event(self.archive,row[0],row[1],"queue",{"request":key,"channel":"authenticated_owner_view","applied":False})
            with self.db:
                self.db.execute("UPDATE requests SET published=? WHERE id=? AND published IS NULL",(self.clock(),key))

    def retire(self,keep=None):
        """Flush interrupted checkpoints even if their candidate was replaced before the next timer."""
        db=self.db
        for rid,start in db.execute("SELECT run,started FROM decisions WHERE finished IS NULL AND run!=?",
                                    (keep or "",)).fetchall():
            controls={};basics={};extra={};trials={};seen=[]
            work=db.execute("SELECT label,stamp,value,reason FROM work WHERE run=? ORDER BY rowid",(rid,)).fetchall()
            for label,at,body,why in work:
                seen.append(label);parts=label.split(":")
                if label=="final_verdict":
                    continue  # physical decision may already be in the archive; supersession is a separate fact
                fallback=dict.fromkeys(BASIC,"unverified") if parts[0]=="basic" else {"status":"unverified"}
                v=json.loads(body) if body is not None else fallback
                if body is None:why="interrupted_before_verdict"
                if parts[0]=="control":
                    k=parts[1];controls[k]=v["status"]
                    event(self.archive,rid,at,label,{"case":k,"expected":"positive_control","observed":v,"reason":why})
                elif parts[0]=="basic":
                    s=parts[1];basics[s]=v
                    for k in BASIC:event(self.archive,rid,at,label+":"+k,{"side":s,"case":k,"expected":k,
                            "result":v[k],"reason":"no_verified_observation" if v[k]=="unverified" and why=="observed" else why})
                elif parts[0]=="extra":
                    _,s,k,*idx=parts
                    row={"side":s,"case":k,"expected":k,"observed":v,
                         "reason":why if controls.get(k)=="pass" else "control_not_passed"}
                    if idx:
                        row["trial"]=int(idx[0]);trials.setdefault(s,[]).append((at,v["status"]))
                    else:extra[s,k]=v["status"]
                    event(self.archive,rid,at,label,row)
            for s,values in trials.items():
                if len(values)==3:
                    outcomes=[v for _,v in values]
                    status="fail" if "fail" in outcomes else "pass" if outcomes==["pass"]*3 else "unverified"
                    extra[s,"concurrent"]=status
                    event(self.archive,rid,values[-1][0],"extra:"+s+":concurrent",{
                        "side":s,"case":"concurrent","expected":"concurrent","result":status})
            stamp=max([start,*[x[1] for x in work]])
            event(self.archive,rid,stamp,"superseded_run",{"outcome":"hold","reason":"no_longer_current",
                  "completed_or_reserved":seen,"unstarted_not_evaluated":True,"applied":False})
            with db:
                db.execute("UPDATE decisions SET finished=?,outcome='hold',reasons=?,basic_count=?,extra_count=? WHERE run=?",
                           (stamp,'["no_longer_current"]',sum(v=="pass" for v in basics.get("candidate",{}).values()),
                            sum(v=="pass" for (s,_),v in extra.items() if s=="candidate"),rid))
                db.execute("DELETE FROM work WHERE run=?",(rid,))
