"""Network-free integration: sealed business evidence and synthetic positive/negative decision paths."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import acceptance_gate as g
import acceptance_rules as r
import acceptance_worker as worker
from acceptance_archive import Archive
import experiment_lab as lab
import experiment_policy as ep


NOW=1795591800
PRIOR=Path(__file__).resolve().parents[1]/"logs/owner-recheck-20261125-01.json"


def fixture():
    real=json.loads(PRIOR.read_bytes()) if PRIOR.is_file() else json.loads(Path(__file__).with_name("test_seed.json").read_bytes())
    q=dict(schema=1,suite=worker.SUITE,baseline=real["source"],candidate=real["candidate"],
           before=real["prior"]["baseline"],after=real["prior"]["candidate"],state="compared_pass",
           called=True,model="gpt-6.2-sol",effort="medium",updated=real["previous_at"],applied=False)
    return q,real


def positive(real):
    """Only test doubles, never the real candidate's results or the owner's public queue."""
    q=deepcopy(real)
    for k in ("recovery","qty","grade"):
        x=q["supplement"]["candidate"][k]
        x.update(status="pass",active_units=2 if k=="qty" else 1,returned_tickets=2 if k=="qty" else 1,
                 signatures=1 if k=="recovery" else 2,original_returned=k=="recovery",original_state=k=="recovery")
        if k=="grade":x["old_B_active"]=False
    return q


class Fake:
    def __init__(self,q):
        self.q=q;self.enabled=True;self.count=0
    def admit(self):return self.enabled
    def basic(self,side):
        self.count+=1;return self.q["rerun"][side]
    def fixture(self,side,case):
        self.count+=1
        if side is None:
            if case=="concurrent":return self.q["supplement"]["candidate"][case]["trials"][0]
            return self.q["supplement"]["candidate"][case]
        v=self.q["supplement"][side][case]
        return v["trials"][0] if case=="concurrent" else v


class Tests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.addCleanup(self.folder.cleanup)
        self.root=Path(self.folder.name);self.a=Archive(self.root/"archive");self.db=g.history(self.root/"history.db")
        self.addCleanup(lambda:self.a.close());self.addCleanup(lambda:self.db.close())
        self.g=g.Gate(self.db,self.a,lambda:NOW);self.q,self.seed=fixture()
        self.meta={"suite":"a"*64,"forge":worker.FORGE,"base_version":11,"unchanged_inputs":11,"seed":worker.SEED}
        self.pr=g.origin(self.a,self.q,self.meta["suite"])
    def restart(self):
        self.db.close();self.a.close(); self.a=Archive(self.root/"archive");self.db=g.history(self.root/"history.db")
        self.g=g.Gate(self.db,self.a,lambda:NOW)
    def assess(self,s=None,current=True,exe=None):
        return self.g.assess(self.q,self.meta,self.pr,exe,lambda:current,s)
    def events(self):
        return [json.loads(line) for p in self.a.results.glob("*.jsonl") for line in p.read_bytes().splitlines()]
    def test_exact_historical_hold_journals_all_trials_once_across_restart(self):
        rid,k,result=self.assess(self.seed)
        self.assertEqual(result,{"outcome":"hold","reasons":["recovery","qty","grade"],"basic":5,"extra":1})
        self.assertEqual(self.g.project(rid,k,result,11,True)[2],[])
        e=self.events();trials=[x for x in e if "trial" in x["data"]]
        self.assertEqual(len(trials),6);self.assertEqual(len(e),len({x["id"] for x in e}))
        self.assertEqual([x["data"]["observed"]["overlap_ms"] for x in trials if x["data"]["side"]=="candidate"],
                         [t["overlap_ms"] for t in self.seed["supplement"]["candidate"]["concurrent"]["trials"]])
        self.restart();self.assertEqual(self.assess(self.seed),(rid,k,result));self.assertEqual(self.events(),e)
        self.assertEqual(self.db.execute("SELECT count(*) FROM requests").fetchone()[0],0)
    def test_fresh_positive_candidate_uses_executor_and_single_transactional_outbox(self):
        fake=Fake(positive(self.seed));rid,k,res=self.assess(exe=fake)
        self.assertEqual(fake.count,18);self.assertEqual((res["basic"],res["extra"],res["outcome"]),(5,4,"request"))
        items=self.g.project(rid,k,res,11,True)[2];self.assertEqual(len(items),1)
        self.assertIsNone(self.db.execute("SELECT published FROM requests").fetchone()[0])
        self.restart();rr=self.assess(exe=None);self.assertEqual(rr,(rid,k,res))
        self.assertEqual(self.g.project(*rr,11,True)[2],items);self.g.delivered(items);self.g.delivered(items)
        self.assertEqual(self.db.execute("SELECT count(*) FROM requests WHERE published IS NOT NULL").fetchone()[0],1)
        self.assertEqual(sum(x["data"]["step"]=="queue" for x in self.events()),1)
        self.assertEqual(self.g.project(*rr,11,False)[2],[])
    def test_block_on_missing_trial_or_nonoverlap_or_failed_calibration(self):
        z=positive(self.seed);bad=deepcopy(z); bad["supplement"]["candidate"]["concurrent"]["trials"].pop()
        with self.assertRaises(ValueError):r.judge(z["prior"],z["rerun"],z["calibration"],bad["supplement"],True)
        bad=deepcopy(z);v=bad["supplement"]["candidate"]["concurrent"];v["trials"][1]={"status":"unverified","overlap":False}
        v["status"]="unverified"
        self.assertIn("concurrent",r.judge(z["prior"],z["rerun"],z["calibration"],bad["supplement"],True)["reasons"])
        self.assertIn("unverified_controls",r.judge(z["prior"],z["rerun"],{**z["calibration"],"grade":"fail"},z["supplement"],True)["reasons"])
        self.assertEqual(self.assess(z,current=False)[2]["outcome"],"hold")
    def test_unknown_free_text_and_conflicting_pass_cannot_enter_approval(self):
        z=positive(self.seed);fake=Fake(z)
        z["supplement"]["candidate"]["recovery"]["unapproved"]="private-data-fixture"
        z["supplement"]["candidate"]["grade"]["old_B_active"]=True
        rid,k,res=self.assess(exe=fake);self.assertEqual(res["outcome"],"hold")
        self.assertEqual(self.g.project(rid,k,res,11,True)[2],[])
        self.assertNotIn("private-data-fixture",json.dumps(self.events()))
        with self.assertRaises(ValueError):worker.checked({**self.q,"novel":"unused"},NOW)
    def test_capacity_wait_and_crash_reserved_stage_never_fabricate_pass(self):
        f=Fake(positive(self.seed));f.enabled=False
        with self.assertRaises(g.Deferred):self.assess(exe=f)
        self.assertEqual(f.count,0);rid=g.runid(self.q,self.meta,self.pr)
        with self.db:self.db.execute("INSERT INTO work(run,label,stamp) VALUES(?,?,?)",(rid,"extra:candidate:recovery",NOW))
        self.restart();f.enabled=True
        _,_,result=self.assess(exe=f);self.assertIn("recovery",result["reasons"])
        record=next(x["data"] for x in self.events() if x["data"]["step"]=="extra:candidate:recovery")
        self.assertEqual((record["observed"]["status"],record["reason"]),("unverified","interrupted_before_verdict"))
    def test_late_backfill_retains_observation_time_and_replays_once(self):
        self.a.rotate(NOW)
        j=worker.Journal(self.a,self.db);eid=g.identity("late")
        with patch.object(worker.time,"time",return_value=NOW):
            self.assertTrue(j.event(eid,NOW-40*86400,{"status":"fail"}))
        self.restart()
        self.assertFalse(worker.Journal(self.a,self.db).event(eid,NOW-40*86400,{"status":"fail"}))
        self.assertEqual(next(x["data"]["observed_at"] for x in self.events() if x["id"]==eid),NOW-40*86400)
    def test_immutable_terminal_handoff_not_reemitted_on_poll_or_restart(self):
        s={**lab.empty(),"phase":"done","completed_at":NOW,"verdict":"compared_pass","before":self.q["before"],
           "after":self.q["after"],"called":True}
        state=self.root/"producer";state.mkdir()
        for key in ("baseline","candidate"):
            d=(key+"-fixture").encode();s[key]=r.sha(d);(state/(key+".py")).write_bytes(d)
        pub={**self.q,"baseline":s["baseline"],"candidate":s["candidate"]}
        with patch.object(ep,"STATE",state):
            lab.handoff(s,pub);lab.handoff(s,pub)
            folder=state/"acceptance-outbox";files=list(folder.glob("*.json"));self.assertEqual(len(files),1)
            self.assertEqual(len(list(folder.glob("*.src"))),2)
            self.assertEqual(sha_from_file(files[0]),files[0].stem)
            files[0].unlink()  # synthetic consumer acknowledgement
            lab.handoff(s,pub);self.assertEqual(list(folder.glob("*.json")),[])

    def test_supersession_flushes_observation_committed_before_monthly_append(self):
        f=Fake(positive(self.seed));f.enabled=False
        with self.assertRaises(g.Deferred):self.assess(exe=f)
        rid=g.runid(self.q,self.meta,self.pr)
        trial=positive(self.seed)["supplement"]["candidate"]["concurrent"]["trials"][0]
        with self.db:
            for label,data in (("control:concurrent",{"status":"pass"}),("extra:candidate:concurrent:1",trial),
                               ("extra:candidate:concurrent:2",None)):
                self.db.execute("INSERT INTO work VALUES(?,?,?,?,?)",
                                (rid,label,NOW,r.canonical(data).decode() if data is not None else None,
                                 "observed" if data is not None else None))
        self.restart();self.g.retire()
        preserved={x["data"]["step"]:x["data"] for x in self.events()}
        self.assertEqual(preserved["extra:candidate:concurrent:1"]["observed"],trial)
        self.assertEqual(preserved["extra:candidate:concurrent:2"]["reason"],"interrupted_before_verdict")
        self.assertEqual(self.db.execute("SELECT outcome FROM decisions WHERE run=?",(rid,)).fetchone()[0],"hold")
        self.assertEqual(self.db.execute("SELECT count(*) FROM work").fetchone()[0],0)
        self.assertIsNone(self.db.execute("SELECT id FROM requests").fetchone())

    def test_independently_nominated_candidate_pipeline_and_read_time_attestation(self):
        import acceptance_attest as att
        source=b"synthetic sealed candidate";base=b"synthetic frozen baseline"
        rec={"id":r.sha(b"case-receipt"),"source":r.sha(base),"candidate":r.sha(source),"version":11,"registered":NOW}
        q=positive(self.seed);exe=Fake(q);stage=self.root
        mod=SimpleNamespace(INTAKE=stage,active=lambda:rec,source_bytes=lambda receipt:source)
        used=[]
        def publish(state,reasons,items):
            used.append(state);ep.save(stage/"queue.json",{"schema":1,"checked_at":NOW,"items":items})
        # Use the real acceptance gate, outbox, history, and serving-time verifier, not the shop's files or queue.
        with patch.dict(sys.modules,{"acceptance_nomination":mod}),patch.object(worker,"fixed_base",return_value=base),\
            patch.object(worker,"SRC",r.sha(base)),patch.object(worker,"Executor",return_value=exe),\
            patch.object(worker,"snapshot",side_effect=publish),patch.object(worker,"STATE",stage),\
            patch.object(worker,"FEED",stage/"queue.json"),patch.object(worker,"load_suite",return_value=self.meta["suite"]),\
            patch.object(att.time,"time",return_value=NOW):
            self.g.db.close(); self.db=g.history(stage/"history.sqlite3"); self.g=g.Gate(self.db,self.a,lambda:NOW)
            self.assertEqual(worker.nominated(self.a,self.db,self.a,self.g,self.meta["suite"],None,rec),"reported")
            self.assertEqual(exe.count,20)
            accepted=json.loads((stage/"queue.json").read_bytes())["items"]
            self.assertEqual(att.verified(),accepted[0]["id"])
            self.assertEqual(worker.nominated(self.a,self.db,self.a,self.g,self.meta["suite"],None,rec),"reported")
            self.assertEqual(exe.count,20)
            with patch.object(mod,"source_bytes",return_value=b"changed"):
                with self.assertRaises(ValueError):att.verified()
            with patch.object(mod,"active",return_value={**rec,"id":r.sha(b"different authorized attempt")}):
                with self.assertRaises(ValueError):att.verified()

    def test_independent_nomination_route_does_not_need_previous_lab_directory(self):
        rec={"id":r.sha(b"different authorized attempt"),"source":worker.SRC,"candidate":r.sha(b"local"),"version":11,
             "registered":NOW}
        orphan=g.identity("superseded")
        with self.db:
            self.db.execute("INSERT INTO decisions(run,candidate_key,candidate,base_version,started,suite,origin) "
                            "VALUES(?,?,?,?,?,?,?)",(orphan,"x","y",11,NOW,"x","z"))
        with patch.object(worker.qa,"BASE",self.root/"absent"),patch.object(worker,"load_suite",return_value="a"*64),\
             patch.object(worker,"candidate_slot",return_value=rec),patch.object(worker.qa,"module",return_value=None),\
             patch.object(worker,"nominated",return_value="independent_lane") as nominated:
            self.assertEqual(worker.cycle(self.a,self.db),"independent_lane")
            self.assertEqual(nominated.call_args.args[-1],rec)
        self.assertEqual(self.db.execute("SELECT outcome FROM decisions WHERE run=?",(orphan,)).fetchone()[0],"hold")

    def test_nonce_is_bound_to_this_reads_markers_not_another_tab(self):
        from acceptance_attest import Lane
        l=Lane();a=list(range(16));b=list(range(64,80))
        def send(names):
            ans=None
            for n in names:
                v=l.receive(n,1)
                if v is not None:ans=v
            return ans
        def marks(xs):return [f"k{x:02x}.json" for x in xs]
        self.assertEqual(send(["begin.json",*marks(reversed(a)),"end.json"]),bytes(a).hex())
        self.assertNotEqual(send(["begin.json",*marks(a[:8]),"begin.json",*marks(b),"end.json"]),bytes(a).hex())
        self.assertFalse(send(["begin.json",*marks(a),*marks(b),"end.json"]))


def sha_from_file(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


if __name__=="__main__":
    unittest.main()
