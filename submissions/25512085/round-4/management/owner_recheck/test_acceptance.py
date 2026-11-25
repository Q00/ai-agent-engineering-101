import unittest

from oracle import one, pair, three


def seq(**values):
    return {"initial_ok":True,"same_ticket":True,"same_state":True,"signed":1,"mask":1,"held":1,
            "delivered":1,"confirm":False,**values}


def row(**values):
    return {"start":100,"end":300,"reads":1,"signed":1,"delivered":1,"mask":1,"handled":True,**values}


class AcceptanceTests(unittest.TestCase):
    def test_recovery_needs_the_original_artifact_not_just_an_ack_or_a_replacement(self):
        self.assertEqual(one("recovery",seq())["status"],"pass")
        for v in (seq(delivered=0,mask=0,same_ticket=False),seq(signed=2,same_ticket=False),seq(same_state=False)):
            self.assertEqual(one("recovery",v)["status"],"fail")
        self.assertEqual(one("recovery",seq(initial_ok=False))["status"],"unverified")

    def test_absolute_quantity_not_two_extra(self):
        q=seq(delivered=2,mask=6,held=6,signed=3,same_ticket=False,same_state=False)
        self.assertEqual(one("qty",q)["status"],"pass")
        self.assertEqual(one("qty",{**q,"held":7})["status"],"fail")
        self.assertEqual(one("qty",seq(confirm=True,delivered=0,mask=0))["status"],"needs_confirmation")

    def test_grade_replacement_does_not_leave_superseded_unit(self):
        q=seq(mask=2,held=2,signed=2,same_ticket=False,same_state=False)
        self.assertEqual(one("grade",q)["status"],"pass")
        self.assertEqual(one("grade",{**q,"held":3})["status"],"fail")
        self.assertEqual(one("grade",seq())["status"],"fail")

    def test_cannot_count_sequential_or_partial_work_as_a_concurrency_pass(self):
        ack=row(start=200,end=400,signed=0,delivered=0,mask=0)
        self.assertEqual(pair([row(),ack],1)["status"],"pass")
        self.assertEqual(pair([row(),{**ack,"start":301}],1)["status"],"unverified")
        self.assertEqual(pair([row(),{**ack,"reads":0}],1)["status"],"unverified")
        self.assertEqual(pair([row(),row()],1)["status"],"fail")
        self.assertEqual(pair([row(),ack],3)["status"],"fail")

    def test_missing_or_mixed_trials_are_not_three_successes(self):
        def r(*v):
            return three([{"status":k} for k in v])
        self.assertEqual(r("pass","pass","pass"),"pass")
        self.assertEqual(r("pass","pass","unverified"),"unverified")
        self.assertEqual(r("fail","pass","unverified"),"fail")
        self.assertEqual(r("pass","pass"),"unverified")


if __name__=="__main__":
    unittest.main()
