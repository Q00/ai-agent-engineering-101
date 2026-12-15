"""Regression checks for recorded evidence, one-tool admission and post-release scoring."""
import json
from pathlib import Path
import tempfile
import unittest

import limits
import tool_management as tm
import toolsource


def call(t, name="forum", body="OK", args=None):
    return dict(ts=t, action=name, args=args or {}, observation=json.dumps({"ok":True,"result":body}))


class Management(unittest.TestCase):
    def test_exact_window_and_sleep(self):
        rows = [call(1),call(2,body="FAIL: wrong format\nextra"),call(3,"sleep"),
                call(4,body="x"*800),call(5,"write_note",args={"text":"도구가 없다"}),
                dict(call(5.5,"missing_one"),observation="error: no tool X"),
                dict(call(6,"absent"),observation='{"ok":false,"error":"unknown tool"}')]
        report = tm.scan(rows,[dict(ts=3,q={"A":0},text="x"),dict(ts=4,q={},text="y"),
                               dict(ts=5,skus_offered=["X"])],2,400)
        self.assertEqual(report["stats"]["forum"],dict(calls=2,repeat=1,FAIL=1,last=1,cut=1))
        self.assertEqual(report["stats"]["shop_desk"],dict(inquiries=3,miss=2))
        self.assertEqual(report["stats"]["absent"]["ok_false"],1)
        self.assertEqual(report["stats"]["absent"]["missing"],1)
        self.assertEqual(report["stats"]["missing_one"]["missing"],1)
        self.assertEqual(report["stats"]["write_note"]["missing"],1)
        self.assertIn("forum/FAIL/:FAIL: wrong format",[p["key"] for p in report["problems"]])

    def test_repeated_reads_across_runs(self):
        rows = [x for i in range(46) for x in (call(i*2,args={"mode":"read","id":196285}),call(i*2+1,"sleep"))]
        result = tm.scan(rows,[],0,100)
        self.assertEqual(result["stats"]["forum"]["repeat"],0)
        self.assertEqual(result["stats"]["forum"]["reread"],45)
        self.assertEqual(len(result["problems"][0]["examples"]),2)

    def test_metric(self):
        q = {"entries":[dict(version="v1.10",draft_by="meta",problem="forum/FAIL/reply",meta_replay={"status":"passed"})]}
        deps = [dict(version="v1.10",ts=10000)]
        rows = [call(9000),call(10001,body="FAIL: bad")]
        self.assertFalse(tm.evaluate(rows,[],11000,q,deps))
        result, = tm.evaluate(rows,[],13600,q,deps)
        self.assertEqual((result["decision"],result["before"],result["after"]),("rollback",[0,1],[1,1]))
        rows[0],rows[1]=call(9000,body="FAIL: bad"),call(10001)
        self.assertEqual(tm.evaluate(rows,[],13600,q,deps)[0]["decision"],"keep")

    def test_protected(self):
        for name in tm.HELD:
            self.assertTrue(tm.protection(name,"",""))
        for text in ("kit.pay(a)","reopen_limits()","cost*1.03+300","standing_buy.py"):
            self.assertTrue(tm.protection("forum","",text))
        self.assertFalse(tm.eligible({"fast":True,"error_fix":True,"tools":["forum"]},{},Path("/missing")))

    def test_optional(self):
        goal = toolsource.MARKER+toolsource.CONSOLIDATED+toolsource.CLEAN_LAYOUT
        live = dict(goal=goal)
        code = dict(logic="def run(args,kit): return 1",test="def test(run,kit): assert run({},kit)==1")
        source = toolsource.optional_source("meta_analysis",code)
        sources = {"forum":source}
        patch = {"meta_analysis":source}
        new = dict(goal="[메타 분석] meta_analysis\n"+goal,_toolsrc=patch)
        self.assertFalse(limits.check_content(live,new,True,sources))
        self.assertTrue(limits.check_content(live,dict(new,goal=new["goal"]+"strategy"),True,sources))
        altered = dict(source,permission_yml=source["permission_yml"]+"  wallet: [pay]\n")
        self.assertTrue(limits.check_content(live,dict(new,_toolsrc={"meta_analysis":altered}),True,sources))
        installed = toolsource.candidate_sources(sources,patch,new["goal"])
        self.assertFalse(limits.check_content(dict(goal=new["goal"]),live,True,installed))
        self.assertEqual(toolsource.candidate_sources(installed,{},goal),sources)
        with tempfile.TemporaryDirectory() as tmp:
            agent = Path(tmp)
            toolsource.write(agent/"toolsrc",sources)
            (agent/"agent.json").write_text(json.dumps(live))
            e = dict(fast=True,error_fix=True,tools=["meta_analysis"],
                     incident_base_sources_sha256=limits.sealed_digest(sources),
                     meta_replay=dict(status="passed",cases=[123],sha256=limits.sealed_digest(new)))
            self.assertTrue(tm.eligible(e,new,agent))
            self.assertFalse(tm.eligible(dict(e,tools=["meta_analysis","forum"]),new,agent))
            self.assertFalse(tm.eligible(e,dict(new,goal="forged"),agent))
            self.assertFalse(tm.eligible(dict(e,incident_base_sources_sha256="old"),new,agent))

    def test_registration_reuse_hold_and_retire_in_jail(self):
        import cycle
        from unittest.mock import patch
        from harness.forge_review import archive_candidates

        goal = toolsource.MARKER+toolsource.CONSOLIDATED+toolsource.CLEAN_LAYOUT
        live = dict(goal=goal)
        code = dict(logic="def run(args,kit): return args['count']",
                    test="def test(run,kit): assert run({'count':1},kit)==1")
        tool = "meta_analysis"
        source = toolsource.optional_source(tool,code)
        sources = {"forum":dict(source,permission_yml=source["permission_yml"].replace(tool,"forum"))}
        deps = [dict(version="v1.11",status="kept",ts=1)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(cycle,"STATE",tmp), \
                patch.object(cycle,"AG",tmp+"/agent"),patch.object(cycle,"git_commit",return_value=True):
            state = Path(tmp)
            agent = state/"agent"
            toolsource.write(agent/"toolsrc",sources)
            (agent/"agent.json").write_text(json.dumps(live))
            queue = {"entries":[]}
            cycle.wr(str(state/"queue.json"),queue)

            def check(name, base, retire=False, reject=False, broken=False):
                run = state/name
                toolsource.write(run/"ctx/toolsrc",base)
                (run/"ctx/tools").mkdir()
                (run/"ctx/goal.txt").write_text(live["goal"])
                (run/"out").mkdir()
                event = call(1,tool,"FAIL: unknown tool",{"count":2})
                report = tm.scan([event],[],0,10)
                report.update(recent=tm.scan([],[],0,10),day=tm.scan([event],[],0,10))
                (run/"out/repair.json").write_text(json.dumps(dict(key=report["problems"][0]["key"],
                    why="test",retire=tool if retire else None,reject=reject)))
                if not retire:
                    folder = run/"out/repair"/tool
                    folder.mkdir(parents=True)
                    for k,f in toolsource.CODE_FILES.items():
                        (folder/f).write_text(code[k])
                (run/"out/replay.py").write_text(
                    "def replay(run,kit,args,observation,scope): assert run(args,kit)=="+("3" if broken else "2"))
                return tm.register(cycle,run,live,queue,deps,report,100)

            self.assertEqual(check("bad",sources,broken=True)["status"],"review")
            self.assertEqual(check("good",sources)["status"],"queued")
            self.assertEqual(len(queue["entries"]),1)
            entry = queue["entries"][0]
            self.assertEqual(len(entry["evidence"]),2)
            draft=cycle.rd(state/entry["draft"],{})
            self.assertTrue(tm.eligible(entry,draft,agent))
            entry["status"]="deployed"
            deps.append(dict(version=entry["version"],status="kept",ts=2))
            cycle.wr(str(state/"queue.json"),queue)
            live["goal"]=draft["goal"]
            (agent/"agent.json").write_text(json.dumps(live))
            toolsource.write(agent/"toolsrc",{tool:source})
            installed=toolsource.read(agent/"toolsrc")
            active = agent/"tools"/tool
            active.mkdir(parents=True)
            for f,data in toolsource.payload(source).items():
                (active/f).write_bytes(data)
            (active/"forge.json").write_text(json.dumps(dict(tool=tool,version=source["version"],
                sha256={f:toolsource.sha(data) for f,data in toolsource.payload(source).items()})))
            self.assertEqual(check("retire",installed,retire=True)["status"],"queued")
            retirement=queue["entries"][-1]
            self.assertTrue(tm.eligible(retirement,cycle.rd(state/retirement["draft"],{}),agent))
            self.assertEqual(archive_candidates(state,sources,{}),[active])
            self.assertEqual(check("reject",installed,reject=True)["status"],"superseded")
            self.assertEqual(len(queue["entries"]),2)
