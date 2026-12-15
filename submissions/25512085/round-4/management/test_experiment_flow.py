"""No network/model or real shop. Pins, recommendation, fixed comparisons and single-use budget."""

from contextlib import ExitStack
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import experiment_lab as lab
import experiment_policy as p
import experiment_sol as sol


NOW=1795585000
SOURCE=b"def run(args,kit):\n    def ok(x):\n        return True\n    return None\n"
HELPER="def should_keep(args, reserved, units, now):\n    return False\n"


class FlowTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory();self.addCleanup(tmp.cleanup);root=Path(tmp.name)
        st=ExitStack();self.addCleanup(st.close)
        for k in ("STATE","INBOX","OUTBOX"):
            v=root/k;v.mkdir();st.enter_context(patch.object(p,k,v))
        for k in ("LIVE","REPORT","ADVICE","JOB"):
            st.enter_context(patch.object(p,k,root/k))
        st.enter_context(patch.object(p,"APPROVED",p.sha(SOURCE)))
        st.enter_context(patch.object(sol,"EXCERPT_SHA",p.sha(p.excerpt(SOURCE).encode())))
        p.LIVE.write_bytes(SOURCE)
        options=[p.MANDATE[0],"wait_for_evidence"]
        key=p.sha(json.dumps(options,separators=(",",":")).encode())
        p.save(p.JOB,{"schema":1,"observed":NOW,"ticket":key,"options":options,"ready":True})
        p.save(p.ADVICE,{"schema":1,"updated":NOW,"ticket":key,"decision_at":NOW-300,
                         "state":"model_confirmed","code":p.MANDATE[0],"test":p.MANDATE[1]})
        self.good=dict.fromkeys(lab.CASE_IDS,"pass")
        self.red={**self.good,"late_retry":"fail","replay":"fail"}

    def step(self,result):
        return lab.cycle(NOW,lambda:"ready",lambda src:result)

    def test_baseline_pass_does_not_call_model(self):
        self.assertEqual(self.step(self.good),"not_reproduced")
        self.assertEqual(sol.cycle(NOW,model=self.fail),"no_request")
        self.assertEqual(p.LIVE.read_bytes(),SOURCE)
        self.assertFalse(p.record(p.REPORT)["called"])

    def test_cannot_queue_on_stale_unconfirmed_or_failed_control(self):
        a=p.record(p.ADVICE);p.save(p.ADVICE,{**a,"state":"model_unconfirmed"})
        self.assertEqual(self.step(self.red),"wait_advice")
        p.save(p.ADVICE,{**a,"updated":NOW-301})
        self.assertEqual(self.step(self.red),"wait_advice")
        p.save(p.ADVICE,a)
        self.assertEqual(self.step({**self.red,"independent":"unverified"}),"environment_unverified")
        self.assertFalse((p.INBOX/"request.json").exists())

    def test_synthetic_full_flow_is_idempotent_and_never_applies(self):
        self.assertEqual(self.step(self.red),"awaiting_model")
        calls=[]
        def mock_model(prompt):
            self.assertIn(b"def ok(x)",prompt);self.assertNotIn(b"def run(args",prompt)
            calls.append(1);return HELPER
        self.assertEqual(sol.cycle(NOW,lambda:"sales_busy",self.fail),"sales_busy")
        self.assertEqual(sol.cycle(NOW,lambda:"ready",mock_model),"drafted")
        self.assertEqual(sol.cycle(NOW,self.fail,self.fail),"complete")
        self.assertEqual(self.step(self.good),"compared_pass")
        self.assertEqual(lab.cycle(NOW+120,self.fail,self.fail),"compared_pass")
        q=p.record(p.REPORT)
        self.assertEqual((q["called"],q["applied"],q["before"],q["after"]),(True,False,self.red,self.good))
        self.assertEqual(p.LIVE.read_bytes(),SOURCE);self.assertEqual(len(calls),1)
        self.assertEqual(q["updated"],NOW);self.assertEqual(p.sha((p.STATE/"candidate.py").read_bytes()),q["candidate"])
        p.LIVE.write_bytes(SOURCE+b"\n");self.assertEqual(lab.cycle(NOW+10,self.fail,self.fail),"stale_source")

    def test_no_draft_with_bad_request_or_alien_excerpt(self):
        self.step(self.red);req=p.record(p.INBOX/"request.json")
        for patch_ in ({"source":"unapproved"},{"excerpt":"customer-text"},{"before":self.good},{"raw":"not_sent"}):
            with self.assertRaises(ValueError):
                sol.prepare({**req,**patch_},NOW)
        for role in ("decision_at","updated"):
            a=p.record(p.ADVICE);p.save(p.ADVICE,{**a,role:NOW+1})
            self.assertEqual(sol.cycle(NOW,lambda:"ready",self.fail),"wait_advice");p.save(p.ADVICE,a)

    def test_declared_model_failure_and_restart_never_make_another_call(self):
        self.step(self.red)
        self.assertEqual(sol.cycle(NOW,lambda:"ready",lambda _: (_ for _ in ()).throw(ValueError("client_error"))),"failed")
        self.assertEqual(self.step(self.good),"model_unconfirmed")
        self.assertFalse((p.STATE/"candidate.py").exists())
        (p.OUTBOX/"answer.json").unlink()  # synthetic interruption, not a production recovery path
        self.assertEqual(sol.cycle(NOW,self.fail,self.fail),"interrupted")

    def test_unknown_verdict_does_not_pass(self):
        self.step(self.red);sol.cycle(NOW,lambda:"ready",lambda _:HELPER)
        self.assertEqual(self.step({**self.good,"replay":"unverified"}),"environment_unverified")

    def test_result_can_arrive_between_marker_and_answer_reads(self):
        self.step(self.red);sol.cycle(NOW,lambda:"ready",lambda _:HELPER)
        read_record=p.record
        reads=[]
        def read_with_race(path,*size):
            if path.name=="attempt.json":
                reads.append(1)
                if len(reads)==1:return {}
            return read_record(path,*size)
        with patch.object(p,"record",side_effect=read_with_race):
            self.assertEqual(self.step(self.good),"compared_pass")
        self.assertEqual(len(reads),2)

    def test_candidate_cannot_change_interface_tests_imports_io_or_capabilities(self):
        self.assertIn("if should_keep",p.splice(SOURCE,HELPER))
        for text in (HELPER+"x = 1",HELPER.replace("False","open('file')"),
                     HELPER.replace("return False","args['qty'] = 0\n    return False"),
                     HELPER.replace("False","'fixture-r1'"),HELPER.replace("return False","import sys\n    return True"),
                     HELPER.replace("False","args.clear()")):
            with self.assertRaises(ValueError):p.checked_helper(text)
        with self.assertRaises(ValueError):p.splice(SOURCE+b"\n",HELPER)

    def test_compact_reviewed_tool_indentation_preserved_in_private_candidate(self):
        for width in (1,2,4):
            src=SOURCE.replace(b"    ",b" "*width)
            with patch.object(p,"APPROVED",p.sha(src)):
                result=p.splice(src,HELPER)
                self.assertIn("\n"+" "*width+"if should_keep",result)
                self.assertIn("\n"+" "*width+"def ok(x):",result)

    def test_unapproved_source_resources_and_interrupted_compare_do_not_queue(self):
        self.assertEqual(lab.cycle(NOW,lambda:"capacity_wait",self.fail),"capacity_wait")
        p.LIVE.write_bytes(SOURCE+b"\n")
        self.assertEqual(lab.cycle(NOW,self.fail,self.fail),"unsupported_source")
        p.LIVE.write_bytes(SOURCE)
        p.save(p.STATE/"experiment.json",{**lab.empty(),"phase":"baseline_running"})
        self.assertEqual(lab.cycle(NOW,self.fail,self.fail),"interrupted")


if __name__=="__main__":
    unittest.main()
