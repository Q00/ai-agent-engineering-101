"""Offline checks for the two independent verdicts and release-specific state."""
import unittest

import sales_qa_contract as qa
import manager_flow


def good():
    return dict(passed=True, cases=753, matched_issuances=36, expected_issuances=36,
                wrong_issuances=0, missing_expected_issuances=0, banned_reply_count=0,
                obsolete_pack_label_count=0, failed_case_ids=[], failed_reasons={})


class Contract(unittest.TestCase):
    def test_only_the_reviewed_permission_release_is_recognized(self):
        self.assertTrue(qa.known_manager_release(dict(version=90)))
        self.assertTrue(qa.known_manager_release(dict(version=91,bundle=qa.SNAPSHOT_RELEASE)))
        self.assertFalse(qa.known_manager_release(dict(version=91,bundle="changed")))
        self.assertFalse(qa.known_manager_release(dict(version=91)))
        self.assertFalse(qa.known_manager_release(dict(version=92,bundle=qa.SNAPSHOT_RELEASE)))

    def test_authoritative_ids(self):
        self.assertEqual(len(qa.IDS),753)
        self.assertEqual(qa.sha("\n".join(sorted(qa.IDS)).encode()),
                         "596cda0124e5cf110f8b097c39e25501bedf5a052eb8ec11f1bf9ab376237ad6")
        for ids,ok in [(["pack-guidance-1","pack-guidance-2"],True),
                       (["original-1","original-1"],False),(["unknown-1"],False),
                       (["pack-guidance-3"],False),(["evidence-0"],False)]:
            row=dict(good(), passed=False, failed_case_ids=ids,failed_reasons={i:["offer_invariant"] for i in ids})
            self.assertEqual(qa.valid_counts(row,qa.MANIFEST),ok)

    def test_balance_and_failure_metadata(self):
        self.assertTrue(qa.valid_counts(good(),qa.MANIFEST))
        for change in (dict(matched_issuances=0),dict(wrong_issuances=True),dict(cases=752),
                       dict(expected_issuances=35, matched_issuances=35),dict(failed_case_ids=["original-1"]),
                       dict(banned_reply_count=1),dict(failed_reasons={"original-1":["issuance"]})):
            self.assertFalse(qa.valid_counts(dict(good(),**change),qa.MANIFEST))
        self.assertFalse(qa.valid_counts(good(),"new fixture"))
        row=dict(good(),passed=False,matched_issuances=35,missing_expected_issuances=1,
                 failed_case_ids=["original-1"],failed_reasons={"original-1":["issuance"]})
        self.assertTrue(qa.valid_counts(row,qa.MANIFEST))
        self.assertFalse(qa.valid_counts(dict(row,matched_issuances=36),qa.MANIFEST))

    def test_manager_receipt_is_bound_to_code_and_isolation(self):
        self.assertEqual(qa.SCENARIOS,manager_flow.SCENARIOS)
        self.assertEqual(qa.ISSUE,manager_flow.POSITIVE)
        sources={k:str(i) for i,k in enumerate((*qa.KIT,"manager_flow.py"))}
        report=dict(schema=1,handler="logic",suite=sources["manager_flow.py"],passed=True,
                    cases=10,failed=[],attached=3,kit={k:sources[k] for k in qa.KIT})
        result=dict(report=report,exit=0,appcontainer=True,capabilities=0,job_active_process_limit=1)
        read=lambda r:qa.manager_report(r,{"logic":"logic"},sources)["status"]
        self.assertEqual(read(result),"passed")
        for change in (dict(exit=1),dict(capabilities=1),dict(appcontainer=False),
                       dict(report=dict(report,attached=2)),dict(report=dict(report,handler="stale")),
                       dict(report=dict(report,failed=["purchase"]))):
            self.assertEqual(read(dict(result,**change)),"unverified")
        failed=dict(report,failed=["purchase"],attached=2,passed=False)
        self.assertEqual(read(dict(result,report=failed,exit=1)),"failed")

    def test_no_inferred_pass_or_repeat_job(self):
        revision={"logic":"v90"}
        sources={"agent":"x"}
        pending=dict(job="test",sources=sources,revision=revision)
        state=dict(qa_pending=pending)
        summary=dict(legacy={"status":"mismatch","passed":False},manager={"status":"passed"})
        def tick():
            return qa.verify(state,42,lambda:(revision,None),lambda *_:self.fail("resubmitted"),
                             lambda _:dict(reason="full_qa_failed",summary=summary),lambda:sources)
        self.assertIsNone(tick())
        self.assertEqual(state["sales_qa"]["status"],"mismatch")
        self.assertNotIn("revision",state)
        self.assertIsNone(tick())
        state.update(qa_pending=dict(pending,sources={"agent":"old"}))
        self.assertEqual(tick(),"qa_revision_superseded")
        self.assertEqual(state["sales_qa"]["status"],"superseded")
        state.update(qa_pending=pending)
        summary["manager"]["status"]="failed"
        tick()
        self.assertEqual(state["sales_qa"]["status"],"failed")
